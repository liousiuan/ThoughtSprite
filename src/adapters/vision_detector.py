"""Opt-in, session-only calibration for a compact visible selection control."""

import ctypes as ct
from ctypes import wintypes as wt

from PIL import Image, ImageOps

from src.adapters.window_detector import USER, api, uncovered
from src.core.state import Evidence, Source

GDI = ct.WinDLL("gdi32", use_last_error=True)
get_dc = api(USER, "GetDC", wt.HDC, wt.HWND)
release_dc = api(USER, "ReleaseDC", ct.c_int, wt.HWND, wt.HDC)
create_dc = api(GDI, "CreateCompatibleDC", wt.HDC, wt.HDC)
delete_dc = api(GDI, "DeleteDC", wt.BOOL, wt.HDC)
delete_object = api(GDI, "DeleteObject", wt.BOOL, wt.HANDLE)
select_object = api(GDI, "SelectObject", wt.HANDLE, wt.HDC, wt.HANDLE)
create_bitmap = api(GDI, "CreateDIBSection", wt.HANDLE, wt.HDC, wt.LPVOID, wt.UINT,
                    ct.POINTER(ct.c_void_p), wt.HANDLE, wt.DWORD)
copy_rect = api(GDI, "BitBlt", wt.BOOL, wt.HDC, ct.c_int, ct.c_int, ct.c_int, ct.c_int,
                wt.HDC, ct.c_int, ct.c_int, wt.DWORD)


class BitmapHeader(ct.Structure):
    _fields_ = [("size", wt.DWORD), ("width", wt.LONG), ("height", wt.LONG), ("planes", wt.WORD),
                ("bits", wt.WORD), ("compression", wt.DWORD), ("image_size", wt.DWORD),
                ("xppm", wt.LONG), ("yppm", wt.LONG), ("colors", wt.DWORD), ("important", wt.DWORD)]


def capture_region(area):
    """Copy only the requested pixels into a DIB of the same small dimensions."""
    x, y, right, bottom = area
    width, height = right - x, bottom - y
    desktop = get_dc(None)
    dc = bitmap = previous = None
    try:
        dc = create_dc(desktop) if desktop else None
        if not dc:
            raise OSError("No display context")
        data = ct.c_void_p()
        header = BitmapHeader(ct.sizeof(BitmapHeader), width, -height, 1, 32)
        bitmap = create_bitmap(dc, ct.byref(header), 0, ct.byref(data), None, 0)
        previous = select_object(dc, bitmap) if bitmap else None
        if not previous or not copy_rect(dc, 0, 0, width, height, desktop, x, y, 0x00CC0020):
            raise OSError("Control region is unavailable")
        return Image.frombytes("RGB", (width, height), ct.string_at(data, width * height * 4), "raw", "BGRX")
    finally:
        if previous:
            select_object(dc, previous)
        if bitmap:
            delete_object(bitmap)
        if dc:
            delete_dc(dc)
        if desktop:
            release_dc(None, desktop)


class VisionDetector:
    def __init__(self):
        self.templates = {}
        self.key = None

    @staticmethod
    def region(target, spec):
        edge, x, y, width, height = spec
        if not (36 <= width <= 220 and 14 <= height <= 64 and 0 <= y and y + height <= 180 and x >= 0):
            return None
        l, t, r, b = target.client
        scale = target.dpi / 96
        px, dy, w, h = (round(value * scale) for value in (x, y, width, height))
        top = t + dy if edge == "top" else b - dy - h
        left = l + px
        area = (left, top, left + w, top + h)
        if area[2] <= r and area[3] <= b and left >= l and top >= t:
            return area
        return None

    @classmethod
    def _capture(cls, target, spec):
        if not target.visible or not target.active or target.kind not in {"main", "companion"}:
            return None
        area = cls.region(target, spec)
        if area is None or not uncovered(target.hwnd, area):
            return None
        with capture_region(area) as screenshot:
            # Normalized contrast with inverted dark-theme polarity.
            gray = screenshot.convert("L")
            if gray.resize((1, 1)).getpixel((0, 0)) > 128:
                gray = ImageOps.invert(gray)
            gray = ImageOps.autocontrast(gray, cutoff=1).resize((80, 24), Image.Resampling.LANCZOS)
            pixels = tuple(gray.tobytes())
        if not uncovered(target.hwnd, area) or max(pixels) - min(pixels) < 90:
            return None
        return pixels

    def calibrate(self, target, spec, label):
        try:
            pixels = self._capture(target, spec)
        except OSError:
            pixels = None
        if pixels is None:
            return False
        key = (target.hwnd, target.pid, spec)
        if key != self.key:
            self.key = key
            self.templates.clear()
        self.templates[label] = pixels
        return True

    def reset(self):
        self.key = None
        self.templates.clear()

    def read(self, target, spec):
        if (target.hwnd, target.pid, spec) != self.key or len(self.templates) < 2:
            return Evidence()
        try:
            pixels = self._capture(target, spec)
        except OSError:
            return Evidence()
        if not pixels:
            return Evidence()
        scores = sorted((sum(abs(a - b) for a, b in zip(pixels, template)) / (len(pixels) * 255), label)
                        for label, template in self.templates.items())
        if scores[0][0] <= 0.045 and scores[1][0] - scores[0][0] >= 0.018:
            return Evidence(scores[0][1], source=Source.VISION)
        return Evidence()
