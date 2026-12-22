"""Windows activity timing only. Never request a keyboard packet's payload."""
import ctypes as ct
from ctypes import wintypes as wt

from src.adapters.window_detector import USER, KERNEL, api


class LastInput(ct.Structure):
    _fields_ = [("size", wt.UINT), ("time", wt.DWORD)]


class Device(ct.Structure):
    _fields_ = [("page", wt.USHORT), ("usage", wt.USHORT), ("flags", wt.DWORD), ("target", wt.HWND)]


last_input = api(USER, "GetLastInputInfo", wt.BOOL, ct.POINTER(LastInput))
ticks = api(KERNEL, "GetTickCount", wt.DWORD)
register = api(USER, "RegisterRawInputDevices", wt.BOOL, ct.POINTER(Device), wt.UINT, wt.UINT)


def idle_seconds():
    data = LastInput(ct.sizeof(LastInput))
    if not last_input(ct.byref(data)):
        return 0.
    delta = (ticks() - data.time) & 0xffffffff
    return delta / 1000 if delta < 0x80000000 else 0.


def keyboard_notifications(hwnd):
    # Generic desktop, keyboard. INPUTSINK or REMOVE. Normal input stays enabled.
    device = Device(1, 6, 0x100 if hwnd else 1, hwnd)
    return bool(register(ct.byref(device), 1, ct.sizeof(device)))
