import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import subprocess
import sys
import time
import tkinter as tk
import webbrowser
from tkinter import colorchooser, filedialog, font, messagebox, ttk

try:
    from PIL import ImageWin
except ImportError:
    messagebox.showerror("Snapback adapter input viewer", "This needs Pillow. In a terminal, run:\n\npython -m pip install pillow")
    raise SystemExit(1)

import bindings
import look
import material
import obs
from link import PRESETS, PROTOCOL_VERSION, Link, State
from menu import Menu, close_menu
from skin import Renderer, Skin, SkinError

HERE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
PREFS = os.path.join(HERE, "viewer_prefs.json")
OBS_PAGE = os.path.join(HERE, "obs.html")
ICON = sys.executable if getattr(sys, "frozen", False) else os.path.join(HERE, "icon.ico")
OWN_PREFS = os.path.join(os.environ.get("LOCALAPPDATA", HERE), "SnapbackInputViewer", "viewer_prefs.json")
TITLE = "Snapback adapter input viewer"
DEFAULT_BG = "#202020"
MORE_SKINS = "https://electromodder.co.uk/skinedit/skinedit"
CONFIRM_MS = 2500
SIZES = (50, 75, 100, 125, 150, 200, 300, 400)

_u32 = ctypes.WinDLL("user32")
_g32 = ctypes.WinDLL("gdi32")


class _Monitor(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("whole", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]


_u32.MonitorFromPoint.restype = _u32.MonitorFromWindow.restype = wt.HANDLE
_u32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
_u32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
_u32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.POINTER(_Monitor)]
_u32.GetDpiForWindow.argtypes = [wt.HWND]
_u32.GetWindowRect.argtypes = _u32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
_u32.SetWindowPos.argtypes = [wt.HWND, wt.HWND] + [ctypes.c_int] * 4 + [wt.UINT]
_u32.GetAsyncKeyState.restype = ctypes.c_short
_u32.PrivateExtractIconsW.argtypes = [wt.LPCWSTR] + [ctypes.c_int] * 3 + [ctypes.POINTER(wt.HICON), ctypes.c_void_p,
                                                                         wt.UINT, wt.UINT]
_u32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
_u32.DestroyIcon.argtypes = [wt.HICON]
_u32.GetDC.restype = wt.HDC
_u32.GetDC.argtypes = [wt.HWND]
_u32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
_g32.SaveDC.argtypes = [wt.HDC]
_g32.RestoreDC.argtypes = [wt.HDC, ctypes.c_int]
_g32.IntersectClipRect.argtypes = [wt.HDC] + [ctypes.c_int] * 4


def use_real_pixels():
    if not _u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
        _u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-3))


def keep_responsive():
    sys.setswitchinterval(0.0005)
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = wt.HANDLE
    k32.SetPriorityClass.argtypes = [wt.HANDLE, wt.DWORD]
    k32.SetProcessInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
    process = k32.GetCurrentProcess()
    k32.SetPriorityClass(process, 0x8000)
    throttling = (wt.ULONG * 3)(1, 0x1 | 0x4, 0)
    k32.SetProcessInformation(process, 4, throttling, ctypes.sizeof(throttling))
    ctypes.WinDLL("winmm").timeBeginPeriod(1)


def show_dialog(dialog, master):
    dialog.update_idletasks()
    px, work = master.px, master.work_area()
    x = min(max(master.winfo_rootx() + px(24), work.left), max(work.left, work.right - dialog.winfo_reqwidth() - px(16)))
    y = min(max(master.winfo_rooty() + px(24), work.top), max(work.top, work.bottom - dialog.winfo_reqheight() - px(48)))
    dialog.geometry(f"+{x}+{y}")
    dialog.attributes("-topmost", master.attributes("-topmost"))
    look.paint(dialog, master.dark)
    dialog.deiconify()
    look.dark_title(dialog, master.dark)
    dialog.focus_set()


class ObsDialog(tk.Toplevel):

    def __init__(self, master):
        super().__init__(master)
        self.withdraw()
        self.title("OBS Browser Source")
        self.transient(master)
        self.resizable(False, False)
        px = master.px
        body = ttk.Frame(self, padding=px(12))
        body.pack()

        def text(words):
            ttk.Label(body, text=words, wraplength=px(440), justify="left").pack(anchor="w", pady=(0, px(8)))
        text("1.  In OBS, add a Browser source.")
        text("2.  Tick \"Local file\" and choose this file:")
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(0, px(8)))
        path = ttk.Entry(row)
        path.insert(0, os.path.normpath(OBS_PAGE))
        path.configure(state="readonly")
        path.xview_moveto(1)
        path.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Copy", command=self.copy).pack(side="left", padx=(px(6), 0))
        ttk.Button(row, text="Show file", command=self.show_file).pack(side="left", padx=(px(6), 0))
        text("3.  Make sure to set browser source width/height, resizing in OBS can cause blurred lines.")
        self.status = ttk.Label(body, wraplength=px(440))
        self.status.pack(anchor="w", pady=(px(4), px(12)))
        ttk.Button(body, text="Close", command=self.destroy).pack(anchor="w")
        self.bind("<Escape>", lambda _: self.destroy())
        master.serve_obs()
        self.watch()
        show_dialog(self, master)

    def copy(self):
        self.clipboard_clear()
        self.clipboard_append(os.path.normpath(OBS_PAGE))

    @staticmethod
    def show_file():
        subprocess.Popen(f'explorer /select,"{os.path.normpath(OBS_PAGE)}"')

    def watch(self):
        server = self.master.obs
        self.status.configure(text="This can't start: another program, or another viewer, is using its connection."
                              if not server else "OBS is connected." if server.pages else "Waiting for OBS.")
        self.watching = self.after(500, self.watch)

    def destroy(self):
        self.after_cancel(self.watching)
        super().destroy()


class OpacityDialog(tk.Toplevel):

    def __init__(self, master):
        super().__init__(master)
        self.withdraw()
        self.title("Background opacity")
        self.transient(master)
        self.resizable(False, False)
        px = master.px
        body = ttk.Frame(self, padding=px(12))
        body.pack()
        row = ttk.Frame(body)
        row.pack(anchor="w")
        self.slider = ttk.Scale(row, from_=0, to=100, length=px(260), value=master.prefs.get("opacity", 0), command=self.moved)
        self.slider.pack(side="left")
        self.label = ttk.Label(row, width=5, anchor="e")
        self.label.pack(side="left", padx=(px(8), 0))
        ttk.Label(body, text="For the OBS browser source").pack(anchor="w", pady=px(8))
        ttk.Button(body, text="Close", command=self.destroy).pack(anchor="w")
        self.bind("<Escape>", lambda _: self.destroy())
        self.moved(self.slider.get())
        show_dialog(self, master)

    def moved(self, value):
        percent = round(float(value))
        self.label.configure(text=f"{percent}%")
        if percent != self.master.prefs.get("opacity", 0):
            self.master.prefs["opacity"] = percent
            self.master.tell_obs()

    def destroy(self):
        self.master.save()
        super().destroy()


class MappingDialog(tk.Toplevel):
    def __init__(self, master, skin, mapping, on_save):
        super().__init__(master)
        self.withdraw()
        self.title(f"Configuration - {skin.name}")
        self.transient(master)
        self.resizable(False, False)
        px = master.px
        self.sources = {label: source for source, label in bindings.LABELS.items()}
        self.vars = {}
        ttk.Label(self, text="Which input lights each part of the skin.", padding=px(8)).pack(anchor="w")
        body = ttk.Frame(self, padding=(px(8), 0))
        body.pack(fill="both", expand=True)
        for i, name in enumerate(skin.source_names()):
            column = i // 14 * 2
            ttk.Label(body, text=name).grid(row=i % 14, column=column, sticky="w", padx=(px(8), px(4)))
            source = mapping.get(name, "")
            var = self.vars[name] = tk.StringVar(value=bindings.LABELS.get(source, source))
            self.sources.setdefault(var.get(), source)
            box = ttk.Combobox(body, textvariable=var, values=list(bindings.LABELS.values()), width=22, height=20,
                               state="readonly")
            box.grid(row=i % 14, column=column + 1, pady=px(1))
            box.bind("<MouseWheel>", lambda _: "break")
            var.trace_add("write", lambda *_: self.check())
        self.warning = ttk.Label(self, foreground=look.WARNING[master.dark], padding=(px(8), px(4)), wraplength=px(460))
        self.warning.pack(anchor="w")
        row = ttk.Frame(self, padding=px(8))
        row.pack(fill="x")
        apply = lambda *_: (on_save(self.values()), self.destroy())
        ttk.Button(row, text="Apply", command=apply, default="active").pack(side="left")
        ttk.Button(row, text="Reset to defaults", command=lambda: [
            self.vars[n].set(bindings.LABELS[s]) for n, s in bindings.defaults_for(skin).items()]
                   ).pack(side="left", padx=px(6))
        ttk.Button(row, text="Cancel", command=self.destroy).pack(side="left")
        self.bind("<Return>", apply)
        self.bind("<Escape>", lambda _: self.destroy())
        self.check()
        show_dialog(self, master)

    def values(self):
        return {name: self.sources[var.get()] for name, var in self.vars.items()}

    def check(self):
        self.warning.configure(text="; ".join(f"{bindings.LABELS.get(source, source)} lights {', '.join(names)}"
                                              for source, names in bindings.shared_sources(self.values()).items()))


class Viewer(tk.Tk):
    def __init__(self, link_class=Link, stats=False, prefs_path=PREFS):
        super().__init__()
        self.withdraw()
        try:
            self.iconbitmap(default=ICON)
        except tk.TclError:
            pass
        self.prefs_path = prefs_path
        self.prefs = self.load_prefs()
        self.check_prefs()
        self.background = self.prefs.get("background", DEFAULT_BG)
        self.skin = self.renderer = self.dib = None
        self.mapping = {}
        self.paddles = dict(self.prefs.get("paddles", {}))
        self.latest = (None, 0.0)
        self.waiting = False
        self.shown = None
        self.resting = self.redrawing = None
        self.state_now = None
        self.drawn = None
        self.offset = (0, 0)
        self.obs = None
        self.asked = None
        self.times = [] if stats else None
        self.size = None
        self.restoring = None

        at_start = float(self.tk.call("tk", "scaling")) * 72
        self.fonts = {}
        for name in font.names(self):
            size = font.nametofont(name, self).cget("size")
            self.fonts[name] = size * 96 / 72 if size > 0 else -size * 96 / at_start
        self.dpi, self.icons = 0, []
        self.look, self.dark, self.in_menu = None, False, False

        self.preset = tk.IntVar(value=-1)
        self.pc = tk.BooleanVar(value=False)
        self.on_top = tk.BooleanVar(value=self.prefs.get("on_top", False))
        self.bar_shown = tk.BooleanVar(value=self.prefs.get("bar", True))
        self.full = tk.BooleanVar(value=False)

        self.bar = ttk.Frame(self)
        self.bar.pack_propagate(False)
        self.filter_tab = self.add_tab(self.preset_menu, "Filter: Default")
        self.tabs = (self.add_tab(self.appearance_menu, "Appearance"), self.add_tab(self.window_menu, "Window"),
                     self.add_tab(self.options_menu, "Options"))
        self.more = self.add_tab(self.main_menu)
        self.status = ttk.Label(self.bar)
        self.open_tab, self.next_tab, self.closed_at = None, None, 0
        self.bar.bind("<Configure>", lambda _: self.arrange_bar())
        self.arranged = None

        self.view = tk.Frame(self, bg=self.background)
        self.view.pack(fill="both", expand=True)
        self.view.bind("<Configure>", self.view_changed)
        self.view.bind("<Expose>", self.redraw_soon)
        for widget in (self.view, self.bar, self.status):
            widget.bind("<Button-3>", lambda event: self.open_menu(event.x_root, event.y_root))
        self.bind("<F11>", lambda _: self.set_full(not self.full.get()))
        self.bind("<Escape>", lambda _: self.set_full(False))
        self.bind("<Configure>", self.moved)

        if self.bar_shown.get():
            self.bar.pack(fill="x", before=self.view)
        self.attributes("-topmost", self.on_top.get())
        self.follow_look()
        self.set_dpi(self.window_dpi())
        chosen = self.prefs.get("skin", material.ROOT)
        if not self.load_skin(chosen, quiet=True):
            self.prefs.setdefault("skins", chosen)
            self.load_skin(material.ROOT)
        self.serve_obs()
        self.place_at_start()
        self.bind("<<Input>>", self.on_input)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.show_status()
        size = self.size
        self.deiconify()
        self.update_idletasks()
        self.set_icons()
        look.dark_title(self, self.dark)
        self.set_size(*size)
        self.link = link_class(self.arrived)
        self.after_idle(self.link.start)

    def load_prefs(self):
        paths = [self.prefs_path] + ([OWN_PREFS] if self.prefs_path == PREFS else [])
        found = [p for p in paths if os.path.exists(p)]
        for path in sorted(found, key=os.path.getmtime, reverse=True):
            try:
                with open(path, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                pass
        return {}

    def check_prefs(self):
        if not isinstance(self.prefs, dict):
            self.prefs = {}
        prefs = self.prefs
        try:
            self.winfo_rgb(prefs.get("background", DEFAULT_BG))
            usable = isinstance(prefs.get("background", DEFAULT_BG), str)
        except tk.TclError:
            usable = False
        if not usable:
            del prefs["background"]
        for name, kind in (("skin", str), ("skins", str), ("material", str), ("sticks", str), ("mappings", dict),
                           ("variants", dict), ("paddles", dict), ("on_top", bool), ("bar", bool), ("size", list), ("position", list)):
            if name in prefs and not isinstance(prefs[name], kind):
                del prefs[name]
        if not re.fullmatch("#[0-9a-f]{6}", prefs.get("material", material.SEED)):
            del prefs["material"]
        if prefs.get("sticks", material.STYLE) not in dict(map(reversed, material.STYLES)):
            del prefs["sticks"]
        if type(prefs.get("opacity", 0)) is not int or not 0 <= prefs.get("opacity", 0) <= 100:
            del prefs["opacity"]
        for name in ("size", "position"):
            if name in prefs and not (len(prefs[name]) == 2 and all(type(n) is int and abs(n) < 32000
                                                                    for n in prefs[name])):
                del prefs[name]
        for skin, variant in list(prefs.get("variants", {}).items()):
            if type(variant) is not int:
                del prefs["variants"][skin]
        for paddle, source in list(prefs.get("paddles", {}).items()):
            if paddle not in bindings.PADDLES or source not in bindings.PADDLE_CHOICES:
                del prefs["paddles"][paddle]
        for skin, mapping in list(prefs.get("mappings", {}).items()):
            if not isinstance(mapping, dict) or not all(isinstance(source, str) for source in mapping.values()):
                del prefs["mappings"][skin]

    def arrived(self, state, at):
        if state and self.paddles:
            bindings.press_paddles(state, self.paddles)
        self.latest = (state, at)
        if not self.waiting and not self.in_menu:
            self.waiting = True
            try:
                self.event_generate("<<Input>>", when="tail")
            except (tk.TclError, RuntimeError):
                pass
        if self.obs:
            self.obs.news()

    def on_input(self, _event=None):
        self.shown = self.latest
        try:
            self.show(*self.shown)
        finally:
            if not self.resting:
                self.resting = self.after_idle(self.ready)

    def ready(self):
        self.resting = None
        self.waiting = False
        if self.latest is not self.shown:
            self.waiting = True
            self.event_generate("<<Input>>", when="tail")

    def show(self, state, at):
        before, self.state_now = self.state_now, state
        if self.draw() and self.times is not None:
            self.times.append(time.perf_counter() - at)
            if len(self.times) >= 200:
                ms = sorted(t * 1000 for t in self.times)
                print(f"arrival to drawn: median {ms[100]:.2f}ms, 99% {ms[198]:.2f}ms, worst {ms[-1]:.2f}ms", flush=True)
                self.times.clear()
        if (state and (state.linked, state.preset)) != (before and (before.linked, before.preset)) or self.asked:
            self.show_status()

    def draw(self):
        if not self.renderer:
            return False
        state = self.state_now or State()
        values = {name: bindings.resolve(source, state) for name, source in self.mapping.items()}
        w, h = self.view.winfo_width(), self.view.winfo_height()
        size = self.renderer.fit(w, h)
        layout = self.renderer.layout(values, size)
        if (w, h, layout) == self.drawn:
            return False
        before, self.drawn = self.drawn, None
        if before and before[:2] == (w, h):
            areas = self.renderer.changes(before[2], layout)
            for area in areas:
                self.dib.paste(self.renderer.render_area(layout, area).convert("RGB"), area)
            self.blit(areas)
            self.drawn = (w, h, layout)
            return True
        image = self.renderer.render(layout, size, self.background).convert("RGB")
        if self.dib is None or self.dib.size != image.size:
            self.dib = ImageWin.Dib("RGB", image.size)
        self.dib.paste(image)
        self.offset = ((w - image.width) // 2, (h - image.height) // 2)
        self.blit()
        self.drawn = (w, h, layout)
        return True

    def blit(self, areas=None):
        if not self.dib:
            return
        x, y = self.offset
        whole = (x, y, x + self.dib.size[0], y + self.dib.size[1])
        window = self.view.winfo_id()
        dc = _u32.GetDC(window)
        try:
            for left, top, right, bottom in [(0, 0, *self.dib.size)] if areas is None else areas:
                saved = _g32.SaveDC(dc)
                _g32.IntersectClipRect(dc, x + left, y + top, x + right, y + bottom)
                self.dib.draw(ImageWin.HDC(dc), whole)
                _g32.RestoreDC(dc, saved)
        finally:
            _u32.ReleaseDC(window, dc)

    def redraw_soon(self, _event=None):
        if self.redrawing:
            self.after_cancel(self.redrawing)
        self.redrawing = self.after_idle(self.redraw)

    def redraw(self):
        self.redrawing = None
        if not self.draw():
            self.blit()

    def changed(self):
        self.drawn = None
        self.redraw_soon()
        self.tell_obs()

    def serve_obs(self):
        if self.obs:
            return
        try:
            server = obs.Server(lambda: self.latest[0])
        except OSError:
            return
        self.obs = server
        self.tell_obs()
        server.start()

    def tell_obs(self):
        if self.obs and self.renderer:
            look = (self.skin, self.renderer.background, self.mapping)
            if look != self.obs.look:
                self.obs.look = look
            red, green, blue = (v // 257 for v in self.winfo_rgb(self.background))
            self.obs.fill = f"rgba({red}, {green}, {blue}, {self.prefs.get('opacity', 0) / 100})"
            self.obs.news()


    def px(self, n):
        return round(n * self.dpi / 96)

    @property
    def hwnd(self):
        return int(self.wm_frame(), 16)

    def window_dpi(self):
        return _u32.GetDpiForWindow(self.hwnd) or 96

    def follow_look(self):
        now = look.current()
        if now != self.look:
            self.look = now
            dark = self.dark = now[0]
            look.use(self, dark)
            for window in self.winfo_children():
                if isinstance(window, MappingDialog):
                    window.warning.configure(foreground=look.WARNING[dark])
            if self.dpi:
                self.set_dpi(self.dpi)
                self.redraw_soon()
        self.after(1000, self.follow_look)

    def set_icons(self):
        before, self.icons = self.icons, []
        for kind, metric in ((1, 11), (0, 49)):
            side, icon = _u32.GetSystemMetricsForDpi(metric, self.dpi), wt.HICON()
            if _u32.PrivateExtractIconsW(ICON, 0, side, side, ctypes.byref(icon), None, 1, 0) == 1 and icon:
                _u32.SendMessageW(self.hwnd, 0x80, kind, icon.value)
                self.icons.append(icon)
        if self.icons:
            for icon in before:
                _u32.DestroyIcon(icon)
        else:
            self.icons = before

    def set_dpi(self, dpi):
        self.dpi = dpi
        self.set_icons()
        self.tk.call("tk", "scaling", dpi / 72)
        for name, size in self.fonts.items():
            font.nametofont(name, self).configure(size=-round(size * dpi / 96))
        px = self.px
        look.flat(self, px)
        self.more.configure(style="Icon.Flat.TButton" if look.ICONS in font.families(self) else "Flat.TButton",
                            text="\ue712" if look.ICONS in font.families(self) else "\u00b7\u00b7\u00b7")
        self.status.configure(padding=(px(9), 0))
        self.bar.configure(padding=(px(4), px(3)))
        self.arranged = None
        self.update_idletasks()
        self.arrange_bar()

    def add_tab(self, make, text=""):
        tab = ttk.Button(self.bar, text=text, takefocus=False, style="Flat.TButton")
        tab.make = make
        tab.bind("<ButtonPress-1>", lambda _: self.press_tab(tab))
        return tab

    def arrange_bar(self):
        known = self.preset.get() >= 0
        first = self.filter_tab if known else self.status
        said = (self.status,) if known and self.status.cget("text") else ()
        room = self.bar.winfo_width() - 2 * self.px(4)
        for parts in ((first, *self.tabs, *said), (first, *self.tabs), (first, *said, self.more), (first, self.more)):
            if sum(w.winfo_reqwidth() for w in parts) <= room:
                break
        if parts != self.arranged:
            self.arranged = parts
            for widget in self.bar.pack_slaves():
                widget.pack_forget()
            if self.more in parts:
                self.more.pack(side="right", fill="y")
            for widget in parts:
                if widget is not self.more:
                    widget.pack(side="left", fill="y")
        self.bar.configure(height=self.bar_height())
        if self.bar_shown.get() and not self.full.get():
            self.minsize(self.filter_tab.winfo_reqwidth() + self.more.winfo_reqwidth() + self.px(20),
                         self.bar_height() + self.px(40))
        else:
            self.minsize(self.px(60), self.px(30))

    def bar_height(self):
        return self.filter_tab.winfo_reqheight() + 2 * self.px(3)

    def bar_space(self):
        return self.bar_height() if self.bar_shown.get() and not self.full.get() else 0

    def ordinary(self):
        return self.state() == "normal" and not self.full.get()

    def work_area(self, point=None):
        monitor = (_u32.MonitorFromWindow(self.hwnd, 2) if point is None else
                   _u32.MonitorFromPoint(wt.POINT(*point), 0))
        info = _Monitor(size=ctypes.sizeof(_Monitor))
        return info.work if monitor and _u32.GetMonitorInfoW(monitor, ctypes.byref(info)) else None

    def set_size(self, width, height, position=None):
        work = self.work_area(position and (position[0] + self.px(60), position[1] + self.px(10))) or self.work_area()
        outer, inner = wt.RECT(), wt.RECT()
        _u32.GetWindowRect(self.hwnd, ctypes.byref(outer))
        _u32.GetClientRect(self.hwnd, ctypes.byref(inner))
        frame_w, frame_h = outer.right - outer.left - inner.right, outer.bottom - outer.top - inner.bottom
        bar = self.bar_space()
        most_w, most_h = work.right - work.left - frame_w, work.bottom - work.top - frame_h - bar
        fit = min(1, most_w / width, most_h / height)
        width, height = max(1, int(width * fit)), max(1, int(height * fit))
        x, y = position or (outer.left, outer.top)
        x = max(work.left - frame_w // 2, min(x, work.right - width - frame_w // 2))
        y = max(work.top, min(y, work.bottom - height - bar - frame_h + frame_w // 2))
        self.size = (width, height)
        if self.winfo_ismapped():
            _u32.SetWindowPos(self.hwnd, None, x, y, width + frame_w, height + bar + frame_h, 0x14)
        else:
            self.geometry(f"{width}x{height + bar}+{x}+{y}")

    def place_at_start(self):
        self.update_idletasks()
        size, position = self.prefs.get("size"), self.prefs.get("position")
        if not size and self.skin and (old := re.fullmatch(r"(\d{2,5})x(\d{2,5})(\+.*)?", str(self.prefs.get("geometry")))):
            size = self.renderer.fit(int(old[1]), int(old[2]))
        self.prefs.pop("geometry", None)
        if position and not self.work_area((position[0] + self.px(60), position[1] + self.px(10))):
            position = None
        width, height = size if size and min(size) >= 16 else self.first_size()
        if not position:
            work = self.work_area()
            position = (work.left + max(0, work.right - work.left - width) // 2,
                        work.top + max(0, work.bottom - work.top - height) // 3)
        self.set_size(width, height, position)

    def first_size(self):
        if not self.renderer:
            return self.px(480), self.px(270)
        times = max(1, self.dpi // 96)
        return self.renderer.native[0] * times, self.renderer.native[1] * times

    def set_percent(self, percent):
        if self.renderer:
            self.leave_large()
            self.set_size(*(round(n * percent / 100) for n in self.renderer.native))

    def fit_window(self):
        if self.renderer:
            self.leave_large()
            self.set_size(*self.renderer.fit(*self.size))

    def leave_large(self):
        self.set_full(False)
        if self.state() == "zoomed":
            self.state("normal")
        self.update_idletasks()

    def set_full(self, on):
        if bool(on) == bool(self.attributes("-fullscreen")):
            self.full.set(bool(on))
            return
        size = self.size
        self.full.set(bool(on))
        self.show_bar()
        self.attributes("-fullscreen", bool(on))
        self.arrange_bar()
        if self.ordinary() and size:
            self.set_size(*size)

    def set_on_top(self):
        self.attributes("-topmost", self.on_top.get())
        self.prefs["on_top"] = self.on_top.get()
        self.save()

    def show_bar(self):
        shown = self.bar_shown.get() and not self.full.get()
        if shown and not self.bar.winfo_manager():
            self.bar.pack(fill="x", before=self.view)
        elif not shown:
            self.bar.pack_forget()

    def set_bar(self, shown):
        self.bar_shown.set(shown)
        self.prefs["bar"] = shown
        size, was = self.size, self.bar.winfo_manager()
        self.show_bar()
        self.arrange_bar()
        if self.ordinary() and size and bool(was) != shown:
            outer = wt.RECT()
            _u32.GetWindowRect(self.hwnd, ctypes.byref(outer))
            self.set_size(*size, (outer.left, outer.top + (-1 if shown else 1) * self.bar_height()))
        self.save()

    def moved(self, event):
        if event.widget is self and self.window_dpi() != self.dpi:
            self.other_dpi()

    def view_changed(self, _event):
        if self.window_dpi() != self.dpi:
            self.other_dpi()
        elif not self.restoring and self.ordinary():
            self.size = (self.view.winfo_width(), self.view.winfo_height())
        self.redraw_soon()

    def other_dpi(self):
        if not self.restoring:
            self.restoring = self.after(50, self.restore_size)
        self.set_dpi(self.window_dpi())

    def restore_size(self):
        if _u32.GetAsyncKeyState(1) < 0 or _u32.GetAsyncKeyState(2) < 0:
            self.restoring = self.after(50, self.restore_size)
            return
        self.restoring = None
        self.arrange_bar()
        if self.size and self.ordinary():
            self.set_size(*self.size)

    def preset_menu(self):
        menu = Menu()
        for i, name in enumerate(PRESETS):
            menu.add_radio(name, self.preset.get() == i, lambda i=i: self.ask_preset(i))
        return menu

    def skin_menu(self):
        menu, now = Menu(), self.prefs.get("skin", "")
        menu.add_radio("Material", now == material.ROOT, lambda: self.pick_skin(material.ROOT))
        menu.add_separator()
        beside = self.skins_beside(self.prefs.get("skins", ""))
        for i, folder in enumerate(beside):
            menu.add_radio(os.path.basename(folder), folder == now, lambda folder=folder: self.pick_skin(folder),
                           column=i > 0 and i % 25 == 0)
        if beside:
            menu.add_separator()
        menu.add_command("Other folder", self.choose_skin)
        menu.add_command("Get skins (website)", lambda: webbrowser.open(MORE_SKINS))
        return menu

    def colour_menu(self):
        menu, now = Menu(), self.prefs.get("material", material.SEED)
        dark = self.renderer.background % 2 == 0
        for name, seed in material.SEEDS:
            menu.add_radio("Black" if seed == material.SEED and not dark else name, seed == now,
                           lambda seed=seed: self.pick_colour(seed),
                           color=material.scheme(seed, dark)[0], side=self.px(16))
        menu.add_separator()
        other = now not in dict(map(reversed, material.SEEDS))
        menu.add_radio(f"Custom color ({now})" if other else "Custom color", other, self.choose_colour)
        return menu

    def sticks_menu(self):
        menu, now = Menu(), self.prefs.get("sticks", material.STYLE)
        for name, style in material.STYLES:
            menu.add_radio(name, style == now, lambda style=style: self.pick_sticks(style))
        return menu

    def variant_menu(self):
        menu = Menu()
        for i, (name, _, _) in enumerate(self.skin.backgrounds):
            menu.add_radio(name, i == self.renderer.background, lambda i=i: self.pick_variant(i),
                           column=i > 0 and i % 25 == 0)
        return menu

    def size_menu(self):
        menu = Menu()
        if self.renderer:
            drawn = self.renderer.fit(self.view.winfo_width(), self.view.winfo_height())
            now = round(100 * drawn[0] / self.renderer.native[0])
            for percent in SIZES:
                menu.add_radio(f"{percent}%" + (" (sharpest)" if percent == 100 else ""), percent == now,
                               lambda percent=percent: self.set_percent(percent))
            menu.add_separator()
            menu.add_command("Take off empty borders", self.fit_window)
        return menu

    def look_menu(self):
        menu = Menu()
        groups = [self.sticks_menu()] if self.prefs.get("skin", "") == material.ROOT else []
        if self.skin and len(self.skin.backgrounds) > 1:
            groups.insert(0, self.variant_menu())
        for group in groups:
            if menu.items:
                menu.add_separator()
            menu.items += group.items
        return menu

    def add_appearance(self, menu):
        menu.add_menu("Skin", self.skin_menu())
        if self.prefs.get("skin", "") == material.ROOT:
            menu.add_menu("Color", self.colour_menu())
        style = self.look_menu()
        if style.items:
            menu.add_menu("Style", style)
        menu.add_menu("Background", self.background_menu())

    def add_pc_mode(self, menu):
        board = self.state_now is not None and self.state_now.version == PROTOCOL_VERSION
        self.pc.set(board and self.state_now.pc)
        menu.add_check("Use as PC controller", self.pc, lambda: self.link.set_pc_mode(self.pc.get()), board)
        menu.add_separator()

    def paddle_menu(self, paddle):
        menu, now = Menu(), self.paddles.get(paddle)
        menu.add_radio("Nothing", now is None, lambda: self.set_paddle(paddle, None))
        menu.add_separator()
        for source in bindings.PADDLE_CHOICES:
            menu.add_radio(bindings.LABELS[source], source == now, lambda source=source: self.set_paddle(paddle, source))
        return menu

    def set_paddle(self, paddle, source):
        paddles = {name: now for name, now in self.paddles.items() if name != paddle}
        if source:
            paddles[paddle] = source
        self.paddles = self.prefs["paddles"] = paddles
        self.save()

    def add_tools(self, menu):
        for paddle in bindings.PADDLES:
            menu.add_menu(f"{paddle} paddle shows as", self.paddle_menu(paddle))
        menu.add_separator()
        menu.add_command("Configuration", self.edit_mapping, bool(self.skin))
        menu.add_command("OBS Browser Source", lambda: ObsDialog(self), bool(self.skin))

    def appearance_menu(self):
        menu = Menu()
        self.add_appearance(menu)
        return menu

    def options_menu(self):
        menu = Menu()
        self.add_pc_mode(menu)
        self.add_tools(menu)
        return menu

    def background_menu(self):
        menu = Menu()
        menu.add_command("Color", self.choose_background)
        menu.add_command("Opacity in OBS", lambda: OpacityDialog(self))
        return menu

    def window_menu(self):
        menu = Menu()
        menu.add_menu("Size", self.size_menu(), bool(self.skin))
        menu.add_separator()
        menu.add_check("Full screen", self.full, lambda: self.set_full(self.full.get()), keys="F11")
        menu.add_check("Always on top", self.on_top, self.set_on_top)
        menu.add_check("Show the bar", self.bar_shown, lambda: self.set_bar(self.bar_shown.get()))
        return menu

    def main_menu(self):
        menu = Menu()
        known = self.preset.get() >= 0
        if not self.bar_space():
            menu.add_menu(f"Filter: {PRESETS[self.preset.get()]}" if known else "Filter", self.preset_menu(), known)
        self.add_pc_mode(menu)
        self.add_appearance(menu)
        menu.add_separator()
        menu.add_menu("Window", self.window_menu())
        self.add_tools(menu)
        return menu

    def pop_up(self, make, x, y, right=False):
        if not self.in_menu:
            self.in_menu = True
            self.after(20, self.run_menu, make, x, y, right)

    def run_menu(self, make, x, y, right):
        command = None
        try:
            command = make().choose(self.hwnd, x, y, self.draw_newest, right)
        finally:
            self.in_menu = False
            self.closed_at = time.monotonic()
            self.waiting = True
            self.event_generate("<<Input>>", when="tail")
            tab, self.next_tab = self.next_tab, None
            if self.open_tab:
                self.open_tab.state(["!selected", "!active"])
            if tab:
                self.show_tab(tab)
        if command:
            command()

    def draw_newest(self):
        if self.latest is not self.shown:
            self.shown = self.latest
            self.show(*self.shown)
        if self.open_tab and self.in_menu and not self.next_tab:
            self.next_tab = self.tab_under(*self.winfo_pointerxy())
            if self.next_tab:
                close_menu()

    def tab_under(self, x, y):
        for tab in self.arranged or ():
            if tab not in (self.open_tab, self.status) and 0 <= x - tab.winfo_rootx() < tab.winfo_width() \
                    and 0 <= y - tab.winfo_rooty() < tab.winfo_height():
                return tab
        return None

    def press_tab(self, tab):
        if tab is not self.open_tab or time.monotonic() - self.closed_at > 0.1:
            self.show_tab(tab)
        return "break"

    def show_tab(self, tab):
        if self.in_menu:
            return
        self.open_tab = tab
        tab.state(["selected"])
        right = tab is self.more
        self.pop_up(tab.make, tab.winfo_rootx() + (tab.winfo_width() if right else 0),
                    tab.winfo_rooty() + tab.winfo_height(), right)

    def open_menu(self, x, y):
        if not self.in_menu:
            self.open_tab = None
        self.pop_up(self.main_menu, x, y)

    def ask_preset(self, preset):
        self.link.set_preset(preset)
        self.asked = (preset, time.monotonic() + CONFIRM_MS / 1000)
        self.after(CONFIRM_MS + 50, self.show_status)
        self.show_status()

    def show_status(self):
        state = self.state_now
        text = ""
        if state is None:
            text = "Adapter not connected"
        elif state.version != PROTOCOL_VERSION:
            text = "wrong viewer firmware"
        elif not state.linked:
            text = "no signal from adapter"
        elif self.asked:
            if state.preset == self.asked[0]:
                self.asked = None
            elif time.monotonic() < self.asked[1]:
                text = f"changing to {PRESETS[self.asked[0]]}..."
            else:
                self.asked = None
                text = "the adapter didn't change it"
        known = state is not None and state.linked and state.preset is not None
        self.preset.set(state.preset if known else -1)
        self.status.configure(text="" if known and self.asked else text)
        if known:
            now = f"{PRESETS[self.asked[0]]}..." if self.asked else PRESETS[state.preset]
            self.filter_tab.configure(text=f"Filter: {now}")
        self.arrange_bar()
        self.title(f"{TITLE} - {text}" if text and not (known and self.asked) else TITLE)

    @staticmethod
    def name_of(folder):
        return os.path.basename(os.path.normpath(folder))

    @staticmethod
    def skins_beside(folder):
        parent = os.path.dirname(os.path.normpath(folder)) if folder else ""
        try:
            with os.scandir(parent or None) as entries:
                return sorted((os.path.join(parent, e.name).replace("\\", "/") for e in entries if parent and
                               os.path.isfile(os.path.join(e.path, "skin.xml"))), key=str.lower)
        except OSError:
            return []

    def load_skin(self, folder, quiet=False):
        name = self.name_of(folder)
        try:
            own = folder == material.ROOT
            skin = (material.make(self.prefs.get("material", material.SEED), self.prefs.get("sticks", material.STYLE))
                    if own else Skin.load(folder))
            renderer = Renderer(skin, self.prefs.get("variants", {}).get(name, 0))
        except (SkinError, OSError) as e:
            if not quiet:
                messagebox.showerror("Skin not loaded", str(e), parent=self)
            return False
        self.skin, self.renderer, self.drawn = skin, renderer, None
        self.mapping = {**bindings.defaults_for(skin), **self.prefs.get("mappings", {}).get(name, {})}
        self.prefs["skin"] = folder
        if not own:
            self.prefs["skins"] = folder
        self.view.update_idletasks()
        self.changed()
        return True

    def choose_skin(self):
        now = self.prefs.get("skins", "")
        folder = filedialog.askdirectory(parent=self, title="Folder with a skin.xml",
                                         initialdir=os.path.dirname(now) or None)
        if folder:
            self.pick_skin(folder)

    def pick_skin(self, folder):
        if self.load_skin(folder):
            if self.ordinary():
                self.set_size(*self.first_size())
            self.redraw_soon()
            self.save()

    def pick_colour(self, seed):
        self.prefs["material"] = seed
        self.load_skin(material.ROOT)
        self.save()

    def pick_sticks(self, style):
        self.prefs["sticks"] = style
        self.load_skin(material.ROOT)
        self.save()

    def choose_colour(self):
        _, colour = colorchooser.askcolor(self.prefs.get("material", material.SEED), parent=self)
        if colour:
            self.pick_colour(colour)

    def pick_variant(self, index):
        before = self.renderer.native
        self.renderer, self.drawn = Renderer(self.skin, index), None
        self.prefs.setdefault("variants", {})[self.name_of(self.skin.root)] = index
        try:
            self.set_background(self.skin.backgrounds[index][2] or self.background)
        except tk.TclError:
            self.set_background(self.background)
        if self.renderer.native != before and self.ordinary():
            self.set_size(*self.first_size())
        self.save()

    def set_background(self, colour):
        self.view.configure(bg=colour)
        self.background = self.prefs["background"] = colour
        if self.renderer:
            self.renderer._base = self.drawn = None
        self.changed()

    def edit_mapping(self):
        if self.skin:
            skin = self.skin
            MappingDialog(self, skin, self.mapping, lambda mapping: self.set_mapping(skin, mapping))

    def set_mapping(self, skin, mapping):
        defaults = bindings.defaults_for(skin)
        name = self.name_of(skin.root)
        self.prefs.setdefault("mappings", {})[name] = {n: s for n, s in mapping.items() if s != defaults[n]}
        if skin is self.skin:
            self.mapping = mapping
            self.changed()
        self.save()

    def choose_background(self):
        _, colour = colorchooser.askcolor(self.background, parent=self)
        if colour:
            self.set_background(colour)
            self.save()

    def save(self):
        paths = [self.prefs_path] + ([OWN_PREFS] if self.prefs_path == PREFS else [])
        for path in paths:
            try:
                os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(self.prefs, f, indent=2)
                return
            except OSError:
                pass

    def close(self):
        if self.obs:
            self.obs.close()
        if self.size:
            self.prefs["size"] = list(self.size)
        if self.ordinary():
            outer = wt.RECT()
            _u32.GetWindowRect(self.hwnd, ctypes.byref(outer))
            self.prefs["position"] = [outer.left, outer.top]
        try:
            self.save()
        finally:
            self.destroy()


if __name__ == "__main__":
    use_real_pixels()
    keep_responsive()
    look.allow_dark_menus()
    Viewer(stats="--stats" in sys.argv).mainloop()
