import base64
import ctypes
import ctypes.wintypes as wt
import io
import sys
import tkinter as tk
import winreg
from tkinter import ttk

from PIL import Image, ImageDraw

_u32 = ctypes.WinDLL("user32")
_dwm = ctypes.WinDLL("dwmapi")
_theme = ctypes.WinDLL("uxtheme")
_dwm.DwmSetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
_theme.OpenThemeData.argtypes = [wt.HWND, wt.LPCWSTR]
_theme.OpenThemeData.restype = wt.HANDLE
_theme.CloseThemeData.argtypes = [wt.HANDLE]
_theme.GetThemeColor.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(wt.DWORD)]

PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
NAME = "windowsdark"
BACK, TEXT, FAINT, FIELD, SELECTED = "#202020", "#ffffff", "#9d9d9d", "#2d2d2d", "#0078d4"
WARNING = {False: "#c42b1c", True: "#ff99a4"}
FOLLOW_SYSTEM = 1
ICONS = "Segoe Fluent Icons" if sys.getwindowsversion().build >= 22000 else "Segoe MDL2 Assets"


class _Contrast(ctypes.Structure):
    _fields_ = [("size", wt.UINT), ("flags", wt.DWORD), ("scheme", wt.LPWSTR)]


def _undocumented(number, *arguments):
    if sys.getwindowsversion().build >= 18362:
        try:
            ctypes.WINFUNCTYPE(ctypes.c_int, *[ctypes.c_int] * len(arguments))((number, _theme))(*arguments)
        except (AttributeError, OSError):
            pass


def _is_dark(name):
    handle, color = _theme.OpenThemeData(None, name), wt.DWORD()
    if not handle:
        return False
    failed = _theme.GetThemeColor(handle, 1, 1, 3803, ctypes.byref(color))
    _theme.CloseThemeData(handle)
    return not failed and color.value & 0xff > 128


NEWEST = _is_dark("DarkMode_DarkTheme::Button")
AVAILABLE = NEWEST or _is_dark("DarkMode_Explorer::Button")


def allow_dark_menus():
    _undocumented(135, FOLLOW_SYSTEM)
    _undocumented(136)


def _setting(path, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def current():
    contrast = _Contrast(size=ctypes.sizeof(_Contrast))
    _u32.SystemParametersInfoW(0x42, contrast.size, ctypes.byref(contrast), 0)
    if contrast.flags & 1:
        return False, True
    return AVAILABLE and _setting(PERSONALIZE, "AppsUseLightTheme") == 0, False


def dark_title(window, dark):
    value = ctypes.c_int(dark)
    handle = int(window.wm_frame(), 16)
    if _dwm.DwmSetWindowAttribute(handle, 20, ctypes.byref(value), 4):
        _dwm.DwmSetWindowAttribute(handle, 19, ctypes.byref(value), 4)


def _make_dark(style):
    call = style.tk.call
    common, field = ("DarkMode_DarkTheme",) * 2 if NEWEST else ("DarkMode_Explorer", "DarkMode_CFD")

    def element(name, kind, part, states, *options):
        pairs = [x for state, number in states for x in (tuple(state.split()), number)]
        call("ttk::style", "element", "create", name, "vsapi", kind, part, tuple(pairs), *options)

    def nested(*names):
        inner = [(names[-1], {"sticky": "nswe"})]
        for name in reversed(names[:-1]):
            inner = [(name, {"sticky": "nswe", "children": inner})]
        return inner

    plain = (("disabled", 4), ("pressed", 3), ("active", 2), ("", 1))
    style.theme_create(NAME, parent="vista")
    call("ttk::style", "theme", "settings", NAME, "")
    before = style.theme_use()
    style.theme_use(NAME)
    try:
        element("Dark.button", f"{common}::Button", 1,
                (("disabled", 4), ("pressed", 3), ("active", 2), ("focus", 5), ("alternate", 5), ("", 1)),
                "-padding", (3, 3, 3, 3))
        element("Dark.list", f"{field}::Combobox", 5,
                (("disabled", 4), ("pressed", 3), ("active", 2), ("focus", 2), ("", 1)))
        element("Dark.arrow", f"{field}::Combobox", 6, (("", 1),), "-syssize", ("SM_CXVSCROLL", "SM_CYVSCROLL"))
        element("Dark.field", f"{field}::Edit", 6, (("disabled", 4), ("focus", 3), ("active", 2), ("", 1)))
        scroll = "DarkMode_Explorer::ScrollBar"
        size = ("-syssize", ("SM_CXVSCROLL", "SM_CYVSCROLL"))
        element("Dark.track", scroll, 7, plain)
        element("Dark.up", scroll, 1, (("disabled", 4), ("pressed", 3), ("active", 2), ("", 1)), *size)
        element("Dark.down", scroll, 1, (("disabled", 8), ("pressed", 7), ("active", 6), ("", 5)), *size)
        element("Dark.thumb", scroll, 3, plain, *size)

        style.configure(".", background=BACK, foreground=TEXT, fieldbackground=FIELD, insertcolor=TEXT,
                        selectbackground=SELECTED, selectforeground=TEXT)
        style.map(".", foreground=[("disabled", FAINT)])
        style.layout("TButton", nested("Dark.button", "Button.padding", "Button.label"))
        style.configure("TButton", padding=(1, 1), anchor="center", width=-11)
        arrow = ("Dark.arrow", {"side": "right", "sticky": "ns"})
        style.layout("TCombobox", [("Dark.list", {"sticky": "nswe", "children": [
            arrow, ("Combobox.padding", {"sticky": "nswe", "children": [("Combobox.textarea", {"sticky": "nswe"})]})]})])
        style.configure("TCombobox", padding=3)
        style.map("TCombobox", selectbackground=[("readonly", "")], selectforeground=[("readonly", TEXT)],
                  foreground=[("disabled", FAINT), ("readonly", TEXT)])
        style.layout("TEntry", nested("Dark.field", "Entry.padding", "Entry.textarea"))
        style.configure("TEntry", padding=3)
        style.layout("Vertical.TScrollbar", [("Dark.track", {"sticky": "nswe", "children": [
            ("Dark.up", {"side": "top", "sticky": "we"}), ("Dark.down", {"side": "bottom", "sticky": "we"}),
            ("Dark.thumb", {"sticky": "nswe"})]})])
        if NEWEST:
            element("Dark.Scale.track", "DarkMode_DarkTheme::Trackbar", 1, (("", 1),))
            element("Dark.Scale.slider", "DarkMode_DarkTheme::Trackbar", 3,
                    (("disabled", 5), ("pressed", 3), ("active", 2), ("", 1)))
    finally:
        style.theme_use(before)


def _lists(app, dark):
    colors = (("background", FIELD, "SystemWindow"), ("foreground", TEXT, "SystemWindowText"),
              ("selectBackground", SELECTED, "SystemHighlight"), ("selectForeground", TEXT, "SystemHighlightText"))
    for option, in_dark, in_light in colors:
        app.option_add(f"*TCombobox*Listbox.{option}", in_dark if dark else in_light)


def use(app, dark):
    style = ttk.Style(app)
    if dark and NAME not in style.theme_names():
        _make_dark(style)
    style.theme_use(NAME if dark else "vista")
    _lists(app, dark)
    _undocumented(136)
    paint(app, dark)
    for window in app.winfo_children():
        if isinstance(window, tk.Toplevel):
            paint(window, dark)


def paint(window, dark):
    window.configure(bg=BACK if dark else "SystemButtonFace")
    dark_title(window, dark)


def _rounded(color, strength, radius):
    side, finer = 2 * radius + 2, 8
    mask = Image.new("L", (side * finer,) * 2)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, side * finer - 1, side * finer - 1), radius * finer, fill=strength)
    image, data = Image.new("RGBA", (side, side), color), io.BytesIO()
    image.putalpha(mask.resize((side, side), Image.LANCZOS))
    image.save(data, "PNG")
    return tk.PhotoImage(data=base64.b64encode(data.getvalue()))


def flat(app, px):
    style = ttk.Style(app)
    text = tuple(v // 257 for v in app.winfo_rgb(style.lookup(".", "foreground") or "SystemWindowText"))
    name = "Flat%02x%02x%02x.%d" % (*text, px(100))
    if name not in style.element_names():
        rest, over = (_rounded(text, strength, px(4)) for strength in (0, 22))
        app.pictures = getattr(app, "pictures", []) + [rest, over]
        style.element_create(name, "image", rest, ("selected", over), ("active", over), border=px(4), padding=0,
                             sticky="nswe")
    style.layout("Flat.TButton", [(name, {"sticky": "nswe", "children": [
        ("Button.padding", {"sticky": "nswe", "children": [("Button.label", {"sticky": ""})]})]})])
    style.configure("Flat.TButton", padding=(px(9), px(4)), width=0, anchor="center")
    style.configure("Icon.Flat.TButton", font=(ICONS, -px(14)))
