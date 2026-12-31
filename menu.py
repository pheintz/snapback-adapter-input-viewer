import ctypes
import ctypes.wintypes as wt

_u32 = ctypes.WinDLL("user32", use_last_error=True)
_g32 = ctypes.WinDLL("gdi32")


class _Item(ctypes.Structure):
    _fields_ = [("size", wt.UINT), ("mask", wt.UINT), ("type", wt.UINT), ("state", wt.UINT), ("id", wt.UINT),
                ("submenu", wt.HMENU), ("checked", wt.HBITMAP), ("unchecked", wt.HBITMAP), ("data", ctypes.c_void_p),
                ("text", wt.LPWSTR), ("length", wt.UINT), ("picture", wt.HBITMAP)]


class _Bitmap(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("width", wt.LONG), ("height", wt.LONG), ("planes", wt.WORD), ("bits", wt.WORD),
                ("compression", wt.DWORD), ("bytes", wt.DWORD), ("x", wt.LONG), ("y", wt.LONG), ("used", wt.DWORD),
                ("important", wt.DWORD)]


_TIMER = ctypes.WINFUNCTYPE(None, wt.HWND, wt.UINT, ctypes.c_size_t, wt.DWORD)
_u32.CreatePopupMenu.restype = wt.HMENU
_u32.DestroyMenu.argtypes = [wt.HMENU]
_u32.InsertMenuItemW.argtypes = [wt.HMENU, wt.UINT, wt.BOOL, ctypes.POINTER(_Item)]
_u32.TrackPopupMenuEx.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, wt.HWND, ctypes.c_void_p]
_u32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, _TIMER]
_u32.SetTimer.restype = ctypes.c_size_t
_u32.KillTimer.argtypes = [wt.HWND, ctypes.c_size_t]
_g32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
_g32.CreateDIBSection.restype = wt.HBITMAP
_g32.DeleteObject.argtypes = [wt.HANDLE]

SEPARATOR, RADIO, BREAK = 0x800, 0x200, 0x40
GRAYED, CHECKED = 0x3, 0x8
STATE, ID, SUBMENU, TEXT, PICTURE, TYPE = 0x1, 0x2, 0x4, 0x40, 0x80, 0x100
RETURN_CHOICE, NO_NOTIFY, RIGHT_BUTTON, RIGHT_ALIGN = 0x100, 0x80, 0x2, 0x8
REFRESH_MS = 10


def _swatch(color, side, chosen):
    header = _Bitmap(size=ctypes.sizeof(_Bitmap), width=side, height=-side, planes=1, bits=32)
    pixels = ctypes.c_void_p()
    bitmap = _g32.CreateDIBSection(None, ctypes.byref(header), 0, ctypes.byref(pixels), None, 0)
    if bitmap:
        red, green, blue = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        plain, dot = bytes((blue, green, red, 255)), b"\0\0\0\xff" if red + 2 * green + blue > 420 else b"\xff" * 4
        middle, reach = (side - 1) / 2, (side / 4.5) ** 2
        data = b"".join(dot if chosen and (x - middle) ** 2 + (y - middle) ** 2 <= reach else plain
                        for y in range(side) for x in range(side))
        ctypes.memmove(pixels, data, len(data))
    return bitmap


def close_menu():
    _u32.EndMenu()


class Menu:
    def __init__(self):
        self.items = []

    def clear(self):
        self.items = []

    def add_command(self, label, command, enabled=True, keys=""):
        self.items.append({"label": label, "command": command, "enabled": enabled, "keys": keys})

    def add_check(self, label, variable, command, enabled=True, keys=""):
        self.items.append({"label": label, "command": lambda: (variable.set(not variable.get()), command()),
                           "enabled": enabled, "keys": keys, "checked": bool(variable.get())})

    def add_radio(self, label, chosen, command, color=None, side=16, column=False):
        self.items.append({"label": label, "command": command, "checked": chosen, "radio": True,
                           "color": color, "side": side, "column": column})

    def add_menu(self, label, menu, enabled=True):
        self.items.append({"label": label, "menu": menu, "enabled": enabled})

    def add_separator(self):
        self.items.append(None)

    def _build(self, commands, bitmaps):
        handle = _u32.CreatePopupMenu()
        for position, entry in enumerate(self.items):
            item = _Item(size=ctypes.sizeof(_Item), mask=TYPE)
            if entry is None:
                item.type = SEPARATOR
            else:
                item.mask |= STATE | TEXT | ID
                keys = entry.get("keys")
                item.text = entry["label"].replace("&", "&&") + (f"\t{keys}" if keys else "")
                item.type = (RADIO if entry.get("radio") else 0) | (BREAK if entry.get("column") else 0)
                item.state = (0 if entry.get("enabled", True) else GRAYED) | (CHECKED if entry.get("checked") else 0)
                if entry.get("menu"):
                    item.mask |= SUBMENU
                    item.submenu = entry["menu"]._build(commands, bitmaps)
                else:
                    commands.append(entry["command"])
                    item.id = len(commands)
                if entry.get("color"):
                    item.picture = _swatch(entry["color"], entry["side"], entry["checked"])
                    if item.picture:
                        item.mask |= PICTURE
                        bitmaps.append(item.picture)
            _u32.InsertMenuItemW(handle, position, True, ctypes.byref(item))
        return handle

    def choose(self, window, x, y, meanwhile, right=False):
        commands, bitmaps = [], []
        handle = self._build(commands, bitmaps)
        tick = _TIMER(lambda *_: meanwhile())
        timer = _u32.SetTimer(None, 0, REFRESH_MS, tick)
        try:
            flags = RETURN_CHOICE | NO_NOTIFY | RIGHT_BUTTON | (RIGHT_ALIGN if right else 0)
            chosen = _u32.TrackPopupMenuEx(handle, flags, x, y, window, None)
        finally:
            _u32.KillTimer(None, timer)
            _u32.DestroyMenu(handle)
            for bitmap in bitmaps:
                _g32.DeleteObject(bitmap)
        return commands[chosen - 1] if chosen else None
