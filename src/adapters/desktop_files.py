"""Resolve one clicked Windows desktop icon to a stable filesystem file."""

import ctypes as ct
import os
import stat
from ctypes import wintypes as wt
from dataclasses import dataclass
from pathlib import Path

from src.adapters.window_detector import class_name_of, get_ancestor, shell_window, window_from_point, window_pid


def desktop_view_at(point):
    hwnd = window_from_point(wt.POINT(*point))
    if class_name_of(hwnd) != "SysListView32" or class_name_of(get_ancestor(hwnd, 1)) != "SHELLDLL_DefView":
        return None
    root = get_ancestor(hwnd, 2)
    if class_name_of(root) not in {"Progman", "WorkerW"}:
        return None
    desktop = shell_window()
    if not desktop:
        return None
    pid, shell_pid = wt.DWORD(), wt.DWORD()
    window_pid(hwnd, ct.byref(pid))
    window_pid(desktop, ct.byref(shell_pid))
    return hwnd if pid.value and pid.value == shell_pid.value else None


def _file_identity(path):
    details = path.lstat()
    if not stat.S_ISREG(details.st_mode) or details.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return None
    return details.st_dev, details.st_ino, details.st_size, details.st_mtime_ns, details.st_ctime_ns


@dataclass(frozen=True)
class DesktopFile:
    path: Path
    identity: tuple[int, ...]

    @classmethod
    def capture(cls, path, roots):
        path = Path(path)
        if not path.is_absolute() or not path.name:
            return None
        try:
            parent = path.parent.resolve(strict=True)
            if parent not in roots:
                return None
            resolved = parent / path.name
            identity = _file_identity(resolved)
            return cls(resolved, identity) if identity else None
        except (OSError, ValueError):
            return None

    def still_exists(self):
        try:
            # Check the directory as well as the file in case either was replaced.
            return self.path.parent.resolve(strict=True) == self.path.parent and _file_identity(self.path) == self.identity
        except (OSError, ValueError):
            return False


def resolve_desktop_file(point, hwnd):
    """Corroborate the clicked accessibility element with Explorer's single selected item."""
    from comtypes import COMError
    from comtypes.automation import VARIANT
    from comtypes.client import CreateObject, GetModule

    if desktop_view_at(point) != hwnd:
        return None
    try:
        lib = GetModule("UIAutomationCore.dll")
        uia = CreateObject(lib.CUIAutomation8, interface=lib.IUIAutomation6)
        uia.ConnectionTimeout = 500
        uia.TransactionTimeout = 750
        item = uia.ElementFromPoint(lib.tagPOINT(*point))
        walker = uia.RawViewWalker
        for _ in range(3):
            if not item or item.CurrentControlType in (50007, 50029):
                break
            item = walker.GetParentElement(item)
        if not item or item.CurrentControlType not in (50007, 50029) or item.CurrentIsOffscreen:
            return None
        bounds = item.CurrentBoundingRectangle
        if not (bounds.left <= point[0] < bounds.right and bounds.top <= point[1] < bounds.bottom):
            return None
        shell = CreateObject("Shell.Application", dynamic=True)
        desk = shell.Windows().Item(VARIANT(ct.c_ulong(8)))  # SWC_DESKTOP as VT_UI4
        selected = desk.Document.SelectedItems()
        if selected.Count != 1:
            return None
        entry = selected.Item(0)
        if not entry or not entry.IsFileSystem or entry.IsFolder:
            return None
        path = Path(entry.Path)
        if os.path.normcase(item.CurrentName) not in {os.path.normcase(entry.Name), os.path.normcase(path.name)}:
            return None

        roots = set()
        for folder_id in (16, 25):  # Physical personal and shared desktop folders.
            folder = shell.NameSpace(folder_id)
            if folder:
                try:
                    roots.add(Path(folder.Self.Path).resolve(strict=True))
                except OSError:
                    pass
        return DesktopFile.capture(path, roots)
    except (COMError, OSError, TypeError, ValueError, AttributeError):
        return None
