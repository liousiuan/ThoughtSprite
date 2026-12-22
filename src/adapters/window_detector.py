"""Read-only Win32 discovery of packaged desktop clients and their windows."""

import ctypes as ct
import os
import re
from ctypes import wintypes as wt
from dataclasses import dataclass

USER = ct.WinDLL("user32", use_last_error=True)
KERNEL = ct.WinDLL("kernel32", use_last_error=True)
DWM = ct.WinDLL("dwmapi", use_last_error=True)
ENUM_PROC = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
EVENT_PROC = ct.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG, wt.LONG, wt.DWORD, wt.DWORD)
PACKAGE = re.compile(r"OpenAI\.(?:Codex|ChatGPT(?:[-.]Desktop)?)_2p2nqsd0c76g0", re.I)
CODEX_PACKAGE = "openai.codex_2p2nqsd0c76g0"
CODEX_EXECUTABLES = {"chatgpt.exe", "codex.exe"}
CHROME_CLASSES = {"Chrome_WidgetWin_0", "Chrome_WidgetWin_1"}


def api(dll, name, result, *arguments):
    function = getattr(dll, name)
    function.argtypes = arguments
    function.restype = result
    return function


class MonitorInfo(ct.Structure):
    _fields_ = [("size", wt.DWORD), ("screen", wt.RECT), ("work", wt.RECT),
                ("flags", wt.DWORD), ("device", wt.WCHAR * 32)]


monitor_for_window = api(USER, "MonitorFromWindow", wt.HANDLE, wt.HWND, wt.DWORD)
_monitor_info = api(USER, "GetMonitorInfoW", wt.BOOL, wt.HANDLE, ct.POINTER(MonitorInfo))


def monitor_info(handle):
    info = MonitorInfo(size=ct.sizeof(MonitorInfo))
    if handle and _monitor_info(handle, ct.byref(info)):
        return info


foreground_window = api(USER, "GetForegroundWindow", wt.HWND)
shell_window = api(USER, "GetShellWindow", wt.HWND)
enum_windows = api(USER, "EnumWindows", wt.BOOL, ENUM_PROC, wt.LPARAM)
window_pid = api(USER, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, ct.POINTER(wt.DWORD))
window_class = api(USER, "GetClassNameW", ct.c_int, wt.HWND, wt.LPWSTR, ct.c_int)
window_rect = api(USER, "GetWindowRect", wt.BOOL, wt.HWND, ct.POINTER(wt.RECT))
client_rect = api(USER, "GetClientRect", wt.BOOL, wt.HWND, ct.POINTER(wt.RECT))
client_to_screen = api(USER, "ClientToScreen", wt.BOOL, wt.HWND, ct.POINTER(wt.POINT))
get_window = api(USER, "GetWindow", wt.HWND, wt.HWND, wt.UINT)
get_ancestor = api(USER, "GetAncestor", wt.HWND, wt.HWND, wt.UINT)
window_from_point = api(USER, "WindowFromPoint", wt.HWND, wt.POINT)
window_dpi = api(USER, "GetDpiForWindow", wt.UINT, wt.HWND)
visible_window = api(USER, "IsWindowVisible", wt.BOOL, wt.HWND)
valid_window = api(USER, "IsWindow", wt.BOOL, wt.HWND)
is_minimized = api(USER, "IsIconic", wt.BOOL, wt.HWND)
is_maximized = api(USER, "IsZoomed", wt.BOOL, wt.HWND)
set_win_event = api(USER, "SetWinEventHook", wt.HANDLE, wt.DWORD, wt.DWORD, wt.HMODULE, EVENT_PROC, wt.DWORD, wt.DWORD, wt.DWORD)
unhook_win_event = api(USER, "UnhookWinEvent", wt.BOOL, wt.HANDLE)
_get_long_name = "GetWindowLongPtrW" if ct.sizeof(ct.c_void_p) == 8 else "GetWindowLongW"
get_long = api(USER, _get_long_name, ct.c_ssize_t, wt.HWND, ct.c_int)
open_process = api(KERNEL, "OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
close_handle = api(KERNEL, "CloseHandle", wt.BOOL, wt.HANDLE)
exit_code = api(KERNEL, "GetExitCodeProcess", wt.BOOL, wt.HANDLE, ct.POINTER(wt.DWORD))
process_session = api(KERNEL, "ProcessIdToSessionId", wt.BOOL, wt.DWORD, ct.POINTER(wt.DWORD))
process_snapshot = api(KERNEL, "CreateToolhelp32Snapshot", wt.HANDLE, wt.DWORD, wt.DWORD)
package_family = api(KERNEL, "GetPackageFamilyName", wt.LONG, wt.HANDLE, ct.POINTER(wt.UINT), wt.LPWSTR)
process_path = api(KERNEL, "QueryFullProcessImageNameW", wt.BOOL, wt.HANDLE, wt.DWORD, wt.LPWSTR, ct.POINTER(wt.DWORD))
dwm_attribute = api(DWM, "DwmGetWindowAttribute", wt.LONG, wt.HWND, wt.DWORD, wt.LPVOID, wt.DWORD)


class ProcessEntry(ct.Structure):
    _fields_ = [
        ("size", wt.DWORD), ("usage", wt.DWORD), ("pid", wt.DWORD), ("heap", ct.c_size_t),
        ("module", wt.DWORD), ("threads", wt.DWORD), ("parent", wt.DWORD),
        ("priority", wt.LONG), ("flags", wt.DWORD), ("executable", wt.WCHAR * 260),
    ]


process_first = api(KERNEL, "Process32FirstW", wt.BOOL, wt.HANDLE, ct.POINTER(ProcessEntry))
process_next = api(KERNEL, "Process32NextW", wt.BOOL, wt.HANDLE, ct.POINTER(ProcessEntry))


@dataclass(frozen=True)
class TargetWindow:
    hwnd: int
    pid: int
    package: str
    executable: str
    class_name: str
    kind: str
    rect: tuple[int, int, int, int]
    client: tuple[int, int, int, int]
    dpi: int
    visible: bool
    active: bool
    maximized: bool


def identify_process(pid):
    process = open_process(0x1000, False, pid)
    if not process:
        return "", ""
    try:
        status_code = wt.DWORD()
        if not exit_code(process, ct.byref(status_code)) or status_code.value != 259:  # STILL_ACTIVE
            return "", ""
        length = wt.UINT(256)
        family = ct.create_unicode_buffer(length.value)
        status = package_family(process, ct.byref(length), family)
        length = wt.DWORD(32768)
        path = ct.create_unicode_buffer(length.value)
        process_path(process, 0, path, ct.byref(length))
        return family.value if status == 0 else "", path.value.rsplit("\\", 1)[-1]
    finally:
        close_handle(process)


def is_codex_process(pid):
    family, executable = identify_process(pid)
    return family.casefold() == CODEX_PACKAGE and executable.casefold() in CODEX_EXECUTABLES


def find_codex_process():
    """Find a packaged Codex desktop process in this Windows session without a window."""
    current_session, session = wt.DWORD(), wt.DWORD()
    if not process_session(os.getpid(), ct.byref(current_session)):
        return None
    snapshot = process_snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == ct.c_void_p(-1).value:
        return None
    try:
        entry = ProcessEntry(size=ct.sizeof(ProcessEntry))
        more = process_first(snapshot, ct.byref(entry))
        while more:
            if (entry.executable.casefold() in CODEX_EXECUTABLES
                    and process_session(entry.pid, ct.byref(session)) and session.value == current_session.value
                    and is_codex_process(entry.pid)):
                return entry.pid
            more = process_next(snapshot, ct.byref(entry))
    finally:
        close_handle(snapshot)
    return None


def _tuple(rect):
    return rect.left, rect.top, rect.right, rect.bottom


def class_name_of(hwnd):
    name = ct.create_unicode_buffer(256)
    if hwnd:
        window_class(hwnd, name, len(name))
    return name.value


def _kind(class_name, style, ex_style, owned, rect, dpi):
    if class_name == "#32770" or (owned and style & 0x00C00000 and not style & 0x00040000):
        return "settings/dialog"
    if ex_style & 0x80 or (owned and class_name not in CHROME_CLASSES):
        return "auxiliary"
    if (rect[2] - rect[0]) * 96 / dpi < 700 and (owned or not style & 0x00010000):
        return "companion"
    return "main"


class ChatGPTWindowDetector:
    def __init__(self):
        self.last_error = ""

    def read(self, hwnd, identity=None):
        if not hwnd or not valid_window(hwnd):
            return None
        pid = wt.DWORD()
        window_pid(hwnd, ct.byref(pid))
        family, executable = identity if identity is not None else identify_process(pid.value)
        name = class_name_of(hwnd)
        rect = wt.RECT()
        if dwm_attribute(hwnd, 9, ct.byref(rect), ct.sizeof(rect)) != 0 and not window_rect(hwnd, ct.byref(rect)):
            return None
        client = wt.RECT()
        point = wt.POINT()
        if client_rect(hwnd, ct.byref(client)) and client_to_screen(hwnd, ct.byref(point)):
            client_area = point.x, point.y, point.x + client.right, point.y + client.bottom
        else:
            client_area = _tuple(rect)
        dpi = window_dpi(hwnd) or 96
        cloaked = wt.DWORD()
        dwm_attribute(hwnd, 14, ct.byref(cloaked), ct.sizeof(cloaked))
        visible = bool(visible_window(hwnd) and not is_minimized(hwnd) and not cloaked.value)
        kind = _kind(name, get_long(hwnd, -16), get_long(hwnd, -20), bool(get_window(hwnd, 4)), _tuple(rect), dpi)
        active = foreground_window() == hwnd
        return TargetWindow(hwnd, pid.value, family, executable, name, kind, _tuple(rect), client_area,
                            dpi, visible, active, bool(is_maximized(hwnd)))

    def candidates(self, include_unverified=False):
        candidates = []
        identities = {}

        @ENUM_PROC
        def visit(hwnd, _):
            minimized = bool(is_minimized(hwnd))
            if not visible_window(hwnd) and not minimized:
                return True
            pid = wt.DWORD()
            window_pid(hwnd, ct.byref(pid))
            if pid.value not in identities:
                identities[pid.value] = identify_process(pid.value)
            identity = identities[pid.value]
            if PACKAGE.fullmatch(identity[0]) or (include_unverified and identity[1]):
                window = self.read(hwnd, identity)
                if window and (window.client[2] - window.client[0] >= 150 or minimized and window.class_name in CHROME_CLASSES):
                    candidates.append(window)
            return True

        ct.set_last_error(0)
        ok = enum_windows(visit, 0)
        self.last_error = f"EnumWindows Win32 {ct.get_last_error()}" if not ok else ""
        return sorted(candidates, key=lambda item: (not item.active, not item.visible, item.kind != "main"))

    def choose(self, pinned=None, allow_discovery=True):
        if pinned:
            hwnd, pid = pinned
            window = self.read(hwnd)
            if window and window.pid == pid and (visible_window(hwnd) or is_minimized(hwnd)):
                return window
        if not allow_discovery:
            return None
        return next((item for item in self.candidates() if item.kind in {"main", "companion"}), None)


def uncovered(hwnd, region):
    """Require all sample points to belong to the foreground target's HWND."""
    x1, y1, x2, y2 = region
    xs = (x1 + 1, (x1 + x2) // 2, x2 - 2)
    ys = (y1 + 1, (y1 + y2) // 2, y2 - 2)
    return foreground_window() == hwnd and all(
        get_ancestor(window_from_point(wt.POINT(x, y)), 2) == hwnd for x in xs for y in ys
    )
