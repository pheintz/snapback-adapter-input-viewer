import ctypes
import ctypes.wintypes as wt
import struct
import threading
import time

VID, PID, PRODUCT = 0x1209, 0x0001, "Snapback Input Viewer"
PROTOCOL_VERSION = 1
REPORT = struct.Struct("<xBBBxHBBhhhh")
PC_PID = 0x0002
COMMAND_SET_PRESET = 1
COMMAND_SET_PC_MODE = 2
PRESETS = ("Off", "Light", "Default", "Strong")

BUTTONS = {"UP": 0x0001, "DOWN": 0x0002, "LEFT": 0x0004, "RIGHT": 0x0008, "PLUS": 0x0010, "MINUS": 0x0020,
           "L3": 0x0040, "R3": 0x0080, "L": 0x0100, "R": 0x0200, "HOME": 0x0400, "CAPTURE": 0x0800,
           "B": 0x1000, "A": 0x2000, "Y": 0x4000, "X": 0x8000, "GL": 0x10000, "GR": 0x20000}


class State:
    __slots__ = ("version", "linked", "pc", "preset", "buttons", "zl", "zr", "lx", "ly", "rx", "ry")

    def __init__(self, data=None):
        self.version, self.linked, self.pc, self.preset = PROTOCOL_VERSION, False, False, None
        self.buttons = self.zl = self.zr = 0
        self.lx = self.ly = self.rx = self.ry = 0.0
        if data is None:
            return
        self.version, flags, preset, buttons, zl, zr, *sticks = REPORT.unpack_from(data)
        if self.version != PROTOCOL_VERSION:
            return
        self.buttons = buttons
        if preset != 0xFF:
            self.buttons |= (preset & 0x30) << 12
            preset &= 0x0F
        self.linked, self.pc = bool(flags & 1), bool(flags & 2)
        self.preset = preset if preset < len(PRESETS) else None
        self.zl, self.zr = zl / 255, zr / 255
        self.lx, self.ly, self.rx, self.ry = (v / 32767 for v in sticks)

    def key(self):
        return tuple(getattr(self, n) for n in self.__slots__)


_setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
_hid = ctypes.WinDLL("hid", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)


class _Guid(ctypes.Structure):
    _fields_ = [("a", wt.DWORD), ("b", wt.WORD), ("c", wt.WORD), ("d", ctypes.c_ubyte * 8)]


class _Interface(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("guid", _Guid), ("flags", wt.DWORD), ("reserved", ctypes.c_void_p)]


_setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
_setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(_Guid), wt.LPCWSTR, wt.HWND, wt.DWORD]
_setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_Guid),
                                                  wt.DWORD, ctypes.POINTER(_Interface)]
_setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Interface), ctypes.c_void_p,
                                                       wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
_k32.CreateFileW.restype = wt.HANDLE
_k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
_k32.CloseHandle.argtypes = [wt.HANDLE]
_k32.ReadFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
_k32.WriteFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
_k32.GetCurrentThread.restype = wt.HANDLE
_k32.SetThreadPriority.argtypes = [wt.HANDLE, ctypes.c_int]
_hid.HidD_GetProductString.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
_INVALID = wt.HANDLE(-1).value


def _open(path, access):
    h = _k32.CreateFileW(path, access, 3, None, 3, 0, None)
    return None if h in (None, _INVALID) else h


def find():
    guid = _Guid()
    _hid.HidD_GetHidGuid(ctypes.byref(guid))
    info = _setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x12)
    try:
        item = _Interface(size=ctypes.sizeof(_Interface))
        i = 0
        while _setupapi.SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(guid), i, ctypes.byref(item)):
            i += 1
            need = wt.DWORD()
            _setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(item), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0] = 8
            if not _setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(item), buf, need, None, None):
                continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            if not any(f"vid_{VID:04x}&pid_{pid:04x}" in path.lower() for pid in (PID, PC_PID)):
                continue
            h = _open(path, 0)
            if h is None:
                continue
            name = ctypes.create_unicode_buffer(127)
            _hid.HidD_GetProductString(h, name, ctypes.sizeof(name))
            _k32.CloseHandle(h)
            if name.value == PRODUCT:
                return path
    finally:
        _setupapi.SetupDiDestroyDeviceInfoList(info)
    return None


class Link(threading.Thread):

    def __init__(self, on_state):
        super().__init__(daemon=True)
        self.on_state = on_state
        self.path = None

    def run(self):
        _k32.SetThreadPriority(_k32.GetCurrentThread(), 2)
        while True:
            self.path = find()
            h = self.path and _open(self.path, 0x80000000)
            if h:
                try:
                    self._read(h)
                finally:
                    _k32.CloseHandle(h)
            self.on_state(None, time.perf_counter())
            time.sleep(0.5)

    def _read(self, h):
        buf = ctypes.create_string_buffer(REPORT.size)
        got = wt.DWORD()
        while _k32.ReadFile(h, buf, len(buf), ctypes.byref(got), None):
            if got.value == REPORT.size:
                self.on_state(State(buf.raw), time.perf_counter())

    def set_preset(self, preset):
        self._command(COMMAND_SET_PRESET, preset)

    def set_pc_mode(self, on):
        self._command(COMMAND_SET_PC_MODE, int(on))

    def _command(self, *data):
        threading.Thread(target=self._write, args=(bytes([0, *data]),), daemon=True).start()

    def _write(self, data):
        h = self.path and _open(self.path, 0x40000000)
        if h:
            data = data.ljust(9, b"\0")
            _k32.WriteFile(h, data, len(data), ctypes.byref(wt.DWORD()), None)
            _k32.CloseHandle(h)
