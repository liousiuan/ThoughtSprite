"""Read-only Windows environment signals. No audio capture or network requests."""
import ctypes as ct
from ctypes import wintypes as wt
import os
from functools import lru_cache

from src.adapters.window_detector import (
    KERNEL, api, class_name_of, client_rect, client_to_screen, foreground_window,
    is_minimized, monitor_for_window, monitor_info, visible_window, window_pid,
)


class Power(ct.Structure):
    _fields_ = [("ac", ct.c_ubyte), ("flags", ct.c_ubyte), ("percent", ct.c_ubyte),
                ("saver", ct.c_ubyte), ("remaining", wt.DWORD), ("full", wt.DWORD)]


power_status = api(KERNEL, "GetSystemPowerStatus", wt.BOOL, ct.POINTER(Power))
system_times = api(KERNEL, "GetSystemTimes", wt.BOOL, *([ct.POINTER(ct.c_uint64)] * 3))


def battery():
    p = Power()
    if not power_status(ct.byref(p)) or p.flags == 255 or p.flags & 128:
        return None, None
    return (bool(p.ac) if p.ac in (0, 1) else None, p.percent if p.percent <= 100 else None)


def counters():
    values = [ct.c_uint64() for _ in range(3)]
    if system_times(*(ct.byref(v) for v in values)):
        idle, kernel, user = (v.value for v in values)
        return idle, kernel + user


def cpu_load(before, after):
    if not before or not after:
        return None
    idle, elapsed = after[0] - before[0], after[1] - before[1]
    if elapsed > 0 and 0 <= idle <= elapsed:
        return round(100 * (1 - idle / elapsed))


def fullscreen(hwnd):
    front = foreground_window()
    if not front or not visible_window(front) or is_minimized(front):
        return False
    pid = wt.DWORD()
    window_pid(front, ct.byref(pid))
    if pid.value == os.getpid() or class_name_of(front) in {"Progman", "WorkerW", "Shell_TrayWnd"}:
        return False
    monitor = monitor_for_window(front, 2)
    if not monitor or monitor != monitor_for_window(hwnd, 2):
        return False
    info = monitor_info(monitor)
    rect, origin = wt.RECT(), wt.POINT()
    if not (info and client_rect(front, ct.byref(rect))
            and client_to_screen(front, ct.byref(origin))):
        return False
    area = info.screen
    return (origin.x <= area.left + 1 and origin.y <= area.top + 1
            and origin.x + rect.right >= area.right - 1 and origin.y + rect.bottom >= area.bottom - 1)


def connectivity():
    from comtypes.client import CreateObject
    return CreateObject("{DCB00C01-570F-4A9B-8D69-199FDBA5723B}", dynamic=True)


@lru_cache(maxsize=1)
def _interfaces():
    from comtypes import GUID, COMMETHOD, HRESULT, IUnknown

    class Meter(IUnknown):
        _iid_ = GUID("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")
        _methods_ = [COMMETHOD([], HRESULT, "GetPeakValue", (["out"], ct.POINTER(ct.c_float), "peak"))]

    class Device(IUnknown):
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], ct.POINTER(GUID), "iid"),
                      (["in"], wt.DWORD, "ctx"), (["in"], ct.c_void_p, "params"),
                      (["out"], ct.POINTER(ct.POINTER(Meter)), "result"))]

    class Enumerator(IUnknown):
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [
            COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], ct.c_int, "flow"),
                      (["in"], wt.DWORD, "mask"), (["out"], ct.POINTER(ct.c_void_p), "devices")),
            COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], ct.c_int, "flow"),
                      (["in"], ct.c_int, "role"), (["out"], ct.POINTER(ct.POINTER(Device)), "endpoint")),
        ]

    return Enumerator, Meter


def output_meter():
    """Acquire only IAudioMeterInformation on the default render endpoint."""
    from comtypes import GUID, CoCreateInstance, CLSCTX_ALL
    Enumerator, Meter = _interfaces()
    devices = CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), interface=Enumerator)
    return devices.GetDefaultAudioEndpoint(0, 1).Activate(ct.byref(Meter._iid_), CLSCTX_ALL, None)
