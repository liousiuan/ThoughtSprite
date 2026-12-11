"""Measure Windows resources and optionally remove old app-owned scratch files."""

import ctypes as ct
import os
import re
import shutil
import time
from contextlib import contextmanager, suppress
from ctypes import wintypes as wt
from dataclasses import dataclass
from pathlib import Path

from src.adapters.window_detector import KERNEL, api, close_handle

_SCRATCH_FILENAME = re.compile(r"thoughtsprite-[0-9a-f]{32}\.tmp", re.IGNORECASE)
_SCRATCH_HEADER = b"ThoughtSpriteDesktop scratch v1\n"
_MINIMUM_AGE = 7 * 24 * 60 * 60
_MAX_ENTRIES = 240
_MAX_REMOVALS = 24
_FILE_READ_DATA = 0x0001
_FILE_READ_ATTRIBUTES = 0x0080
_DELETE = 0x00010000
_SHARE_READ_WRITE = 0x0003
_OPEN_EXISTING = 3
_DIRECTORY = 0x0010
_REPARSE_POINT = 0x0400
_OPEN_REPARSE_POINT = 0x00200000
_BACKUP_SEMANTICS = 0x02000000
_INVALID_HANDLE = ct.c_void_p(-1).value

_create_file = api(KERNEL, "CreateFileW", wt.HANDLE, wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD,
                   wt.DWORD, wt.HANDLE)
_file_information = api(KERNEL, "GetFileInformationByHandle", wt.BOOL, wt.HANDLE, wt.LPVOID)
_final_path = api(KERNEL, "GetFinalPathNameByHandleW", wt.DWORD, wt.HANDLE, wt.LPWSTR, wt.DWORD, wt.DWORD)
_read_file = api(KERNEL, "ReadFile", wt.BOOL, wt.HANDLE, wt.LPVOID, wt.DWORD, ct.POINTER(wt.DWORD), wt.LPVOID)
_set_file_information = api(KERNEL, "SetFileInformationByHandle", wt.BOOL, wt.HANDLE, ct.c_int, wt.LPVOID, wt.DWORD)
_memory_status = api(KERNEL, "GlobalMemoryStatusEx", wt.BOOL, wt.LPVOID)
_known_folder = api(ct.WinDLL("shell32.dll"), "SHGetFolderPathW", wt.LONG, wt.HWND, ct.c_int, wt.HANDLE,
                    wt.DWORD, wt.LPWSTR)


@dataclass(frozen=True)
class OptimizationResult:
    title: str
    lines: tuple[str, ...]
    success: bool


class _MemoryStatus(ct.Structure):
    _fields_ = [("size", wt.DWORD), ("load", wt.DWORD), ("total_phys", ct.c_ulonglong),
                ("available_phys", ct.c_ulonglong), ("total_page", ct.c_ulonglong), ("available_page", ct.c_ulonglong),
                ("total_virtual", ct.c_ulonglong), ("available_virtual", ct.c_ulonglong),
                ("available_extended", ct.c_ulonglong)]


class _FileInformation(ct.Structure):
    _fields_ = [("attributes", wt.DWORD), ("created", wt.FILETIME), ("accessed", wt.FILETIME),
                ("modified", wt.FILETIME), ("volume", wt.DWORD), ("size_high", wt.DWORD), ("size_low", wt.DWORD),
                ("links", wt.DWORD), ("index_high", wt.DWORD), ("index_low", wt.DWORD)]


def _local_app_data():
    path = ct.create_unicode_buffer(260)
    if _known_folder(None, 0x001C, None, 0, path) != 0 or not path.value:
        raise OSError("Local AppData is unavailable")
    return Path(path.value)


def _physical_memory():
    status = _MemoryStatus()
    status.size = ct.sizeof(status)
    if not _memory_status(ct.byref(status)):
        raise ct.WinError(ct.get_last_error())
    return status.load, status.available_phys, status.total_phys


@contextmanager
def _open_existing(path, access, share, extra_flags=0):
    handle = _create_file(str(path), access, share, None, _OPEN_EXISTING, _OPEN_REPARSE_POINT | extra_flags, None)
    if not handle or handle == _INVALID_HANDLE:
        raise ct.WinError(ct.get_last_error())
    try:
        yield handle
    finally:
        close_handle(handle)


def _information(handle):
    info = _FileInformation()
    if not _file_information(handle, ct.byref(info)):
        raise ct.WinError(ct.get_last_error())
    return info


def _has_expected_path(handle, path):
    expected = "\\\\?\\" + str(path)
    actual = ct.create_unicode_buffer(len(expected.encode("utf-16-le")) // 2 + 1)
    count = _final_path(handle, actual, len(actual), 0)
    return 0 < count < len(actual) and os.path.normcase(actual.value) == os.path.normcase(expected)


def _seconds(file_time):
    ticks = (file_time.dwHighDateTime << 32) | file_time.dwLowDateTime
    return ticks / 10_000_000 - 11_644_473_600


def _remove_marked_file(path, expired_before):
    # No share access while validating and removing the same underlying file.
    with _open_existing(path, _FILE_READ_DATA | _FILE_READ_ATTRIBUTES | _DELETE, 0) as handle:
        info = _information(handle)
        if (info.attributes & (_DIRECTORY | _REPARSE_POINT) or info.links != 1
                or max(_seconds(info.created), _seconds(info.modified)) > expired_before
                or not _has_expected_path(handle, path)):
            return None
        header = ct.create_string_buffer(len(_SCRATCH_HEADER))
        read = wt.DWORD()
        if not _read_file(handle, header, len(header), ct.byref(read), None):
            return None
        if read.value != len(header) or header.raw != _SCRATCH_HEADER:
            return None
        mark_for_deletion = ct.c_ubyte(1)  # FILE_DISPOSITION_INFO.DeleteFile is a BOOLEAN.
        if not _set_file_information(handle, 4, ct.byref(mark_for_deletion), ct.sizeof(mark_for_deletion)):
            return None
        return (info.size_high << 32) | info.size_low


def _clean_scratch(directory):
    if not directory.is_absolute() or len(directory.drive) != 2 or not directory.drive.endswith(":"):
        raise OSError("Scratch directory is outside a local Windows volume")
    try:
        with _open_existing(directory, _FILE_READ_ATTRIBUTES, _SHARE_READ_WRITE, _BACKUP_SEMANTICS) as handle:
            attributes = _information(handle).attributes
            if not attributes & _DIRECTORY or attributes & _REPARSE_POINT or not _has_expected_path(handle, directory):
                raise OSError("Scratch directory path redirected")
            cleaned = total_bytes = 0
            expired_before = time.time() - _MINIMUM_AGE
            with os.scandir(directory) as entries:
                for index, entry in enumerate(entries):
                    if index >= _MAX_ENTRIES or cleaned >= _MAX_REMOVALS:
                        return cleaned, total_bytes, True
                    if not _SCRATCH_FILENAME.fullmatch(entry.name):
                        continue
                    try:
                        removed_bytes = _remove_marked_file(directory / entry.name, expired_before)
                    except OSError:
                        continue
                    if removed_bytes is not None:
                        cleaned += 1
                        total_bytes += removed_bytes
            return cleaned, total_bytes, False
    except FileNotFoundError:
        return 0, 0, False


def _resource_snapshot(data_dir):
    memory = disk = None
    gib = 1024 ** 3
    with suppress(OSError):
        load, available, _ = _physical_memory()
        memory = f"{load}%（可用 {available / gib:.1f} GiB）"
    if data_dir is not None:
        with suppress(OSError):
            disk = f"{shutil.disk_usage(data_dir).free / gib:.1f} GiB"
    return memory, disk


def optimize(clean_temp: bool, measure: bool) -> OptimizationResult:
    if not (clean_temp or measure):
        return OptimizationResult("本次未执行系统检查", ("临时文件整理和资源测量均为关闭状态。",), True)

    lines = []
    errors = 0
    completed = 0
    data_dir = None
    with suppress(OSError):
        data_dir = _local_app_data()
    before = _resource_snapshot(data_dir) if measure else None

    if clean_temp:
        try:
            if data_dir is None:
                raise OSError("Local AppData is unavailable")
            count, byte_count, limited = _clean_scratch(data_dir / "Temp" / "ThoughtSpriteDesktop")
            completed += 1
            lines.append(f"已清理 {count} 个 ThoughtSprite 旧临时文件，文件合计 {byte_count:,} 字节。"
                         if count else "未发现可清理的 ThoughtSprite 旧临时文件。")
            if limited:
                lines.append("本次已达到单次临时文件检查上限。")
        except OSError:
            errors += 1
            lines.append("ThoughtSprite 临时文件目录无法安全检查，清理已跳过。")

    if before is not None:
        after = _resource_snapshot(data_dir)
        lines.append("系统读数（开始时 → 结束时）")
        for label, start, end in zip(("内存", "磁盘可用"), before, after):
            missing = (start is None) + (end is None)
            errors += missing
            completed += 2 - missing
            lines.append(f"{label} {start or '未读到'} → {end or '未读到'}")

    if not errors:
        return OptimizationResult("检查已完成", tuple(lines), True)
    return OptimizationResult("检查部分完成" if completed else "未完成优化检查", tuple(lines), False)
