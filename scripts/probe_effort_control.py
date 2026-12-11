"""Read a ChatGPT model or effort control that the user points to in the foreground window."""

import argparse
import ctypes as ct
import json
import math
import sys
import time
from ctypes import wintypes as wt
from functools import reduce
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.adapters.uia_rules import CAPTION, CONTROL_TYPES, EFFORT_CAPTIONS, MODEL_CAPTIONS, MODEL_PICKER, safe_id, safe_label
from src.adapters.window_detector import (
    PACKAGE, USER, ChatGPTWindowDetector, api, foreground_window, get_ancestor, identify_process, window_from_point,
)


GET_CURSOR_POS = api(USER, "GetCursorPos", wt.BOOL, ct.POINTER(wt.POINT))
SET_DPI_CONTEXT = api(USER, "SetProcessDpiAwarenessContext", wt.BOOL, wt.HANDLE)
GA_ROOT = 2
UIA_SLIDER = 50015
PRIVATE_TYPES = {50004, 50030}  # Edit and Document. Their names and values are never queried.
INTERACTIVE_TYPES = {50000, 50002, 50003, 50007, 50011, 50013, UIA_SLIDER, 50018}
GROUP_TYPES = {50008, 50009, 50025, 50026, 50033}
ALLOWED_TYPES = INTERACTIVE_TYPES | GROUP_TYPES


def content_at_pointer():
    hwnd = foreground_window()
    point = wt.POINT()
    if not hwnd or not GET_CURSOR_POS(ct.byref(point)) or get_ancestor(window_from_point(point), GA_ROOT) != hwnd:
        return None, None
    target = ChatGPTWindowDetector().read(hwnd)
    if not target or not target.active or not target.visible or not PACKAGE.fullmatch(target.package):
        return None, None
    x1, y1, x2, y2 = target.client
    if not (x1 <= point.x < x2 and y1 <= point.y < y2):
        return None, None
    return target, point


def control_geometry(bounds, target, point, kind):
    if not (bounds.left <= point.x < bounds.right and bounds.top <= point.y < bounds.bottom):
        return None
    x1, y1, x2, y2 = target.client
    dip = 96 / target.dpi
    width, height = (bounds.right - bounds.left) * dip, (bounds.bottom - bounds.top) * dip
    if bounds.left < x1 or bounds.right > x2 or bounds.top < y1 or bounds.bottom > y2:
        return None
    if kind in GROUP_TYPES and (width > 900 or height > 540):
        return None
    if kind == UIA_SLIDER:
        # A name-free slider must be a compact toolbar control near the top or composer.
        if not (10 <= width <= 600 and 3 <= height <= 100):
            return None
        if min((point.y - y1) * dip, (y2 - point.y) * dip) > 200:
            return None
    return [round(value * dip) for value in (bounds.left - x1, bounds.top - y1, bounds.right - bounds.left,
                                              bounds.bottom - bounds.top)]


def slider_properties(element, library):
    pattern = element.GetCurrentPattern(10003)
    if not pattern:
        return {}
    values = pattern.QueryInterface(library.IUIAutomationRangeValuePattern)
    result = {"value": values.CurrentValue, "minimum": values.CurrentMinimum, "maximum": values.CurrentMaximum,
              "small_change": values.CurrentSmallChange}
    return result if all(math.isfinite(value) for value in result.values()) else {}


def probe(target, point):
    sys.coinit_flags = 0
    import comtypes
    import comtypes.client
    from comtypes.automation import VARIANT

    library = comtypes.client.GetModule("UIAutomationCore.dll")
    uia = comtypes.client.CreateObject(library.CUIAutomation8, interface=library.IUIAutomation6)
    uia.ConnectionTimeout = 750
    uia.TransactionTimeout = 1000
    element = uia.ElementFromPoint(library.tagPOINT(point.x, point.y))
    walker = uia.RawViewWalker
    approved_processes = {target.pid: True}
    controls = []
    group_condition = None
    for depth in range(6):
        if not element:
            break
        kind = element.CurrentControlType
        if kind in PRIVATE_TYPES or kind == 50032:
            break
        pid = element.CurrentProcessId
        if pid not in approved_processes:
            family, _ = identify_process(pid)
            approved_processes[pid] = family.casefold() == target.package.casefold()
        if not approved_processes[pid]:
            break
        if kind in ALLOWED_TYPES and not element.CurrentIsOffscreen and not element.CurrentIsPassword:
            geometry = control_geometry(element.CurrentBoundingRectangle, target, point, kind)
            if geometry is not None:
                group_match = False
                if kind in GROUP_TYPES:
                    if group_condition is None:
                        conditions = (uia.CreatePropertyConditionEx(30005, VARIANT(term), 3)
                                      for term in (*EFFORT_CAPTIONS, *MODEL_CAPTIONS))
                        group_condition = reduce(uia.CreateOrCondition, conditions)
                    group_match = bool(element.FindFirst(1, group_condition))
                label = safe_label(element.CurrentName) if group_match or kind in INTERACTIVE_TYPES else ""
                semantic_group = bool(CAPTION.fullmatch(label) or MODEL_PICKER.fullmatch(label))
                if (label and kind in INTERACTIVE_TYPES) or semantic_group or kind == UIA_SLIDER:
                    details = {"depth": depth, "type": CONTROL_TYPES[kind], "client_dip_rect": geometry,
                               "name": label, "automation_id": safe_id(element.CurrentAutomationId)}
                    if kind == UIA_SLIDER:
                        try:
                            details.update(slider_properties(element, library))
                        except (comtypes.COMError, ValueError):
                            pass
                    controls.append(details)
        if depth < 5:
            element = walker.GetParentElement(element)
    if foreground_window() != target.hwnd or get_ancestor(window_from_point(point), GA_ROOT) != target.hwnd:
        return []
    return controls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delay", type=int, default=6, metavar="SECONDS", help="countdown before reading (0-30 seconds)")
    args = parser.parse_args()
    if not 0 <= args.delay <= 30:
        parser.error("--delay must be between 0 and 30 seconds")
    SET_DPI_CONTEXT(ct.c_void_p(-4))  # UIA and Win32 hit testing both use physical coordinates.
    print("Bring ChatGPT to the foreground and point to its model button, effort button, or slider.", flush=True)
    try:
        for remaining in range(args.delay, 0, -1):
            print(f"{remaining}...", flush=True)
            time.sleep(1)
    except KeyboardInterrupt:
        return 130
    target, point = content_at_pointer()
    if not target:
        print(json.dumps({"status": "point not on a foreground official ChatGPT window"}))
        return 1
    try:
        controls = probe(target, point)
    except Exception:
        print(json.dumps({"status": "UI Automation point probe unavailable"}))
        return 1
    status = "ok" if controls else "no model or effort control found at the point"
    print(json.dumps({"status": status, "controls": controls}, allow_nan=False))
    return 0 if controls else 1


if __name__ == "__main__":
    raise SystemExit(main())
