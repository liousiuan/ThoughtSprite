"""Optional, current-user launch watcher. This module does not initialize Qt."""

import ctypes as ct
import os
import subprocess
import sys
import time
import winreg
from contextlib import contextmanager, suppress
from ctypes import wintypes as wt
from pathlib import Path

from src.adapters.window_detector import KERNEL, ChatGPTWindowDetector, api, close_handle

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "ThoughtSpriteDesktopChatGPT"
MUTEX_NAME = r"Local\ThoughtSpriteDesktop.ChatGPTStartup"
POLL_SECONDS = 2.0
EMPTY_POLLS_TO_REARM = 2
MUTEX_TIMEOUT_MS = 3500

create_mutex = api(KERNEL, "CreateMutexW", wt.HANDLE, wt.LPVOID, wt.BOOL, wt.LPCWSTR)
wait_for_single_object = api(KERNEL, "WaitForSingleObject", wt.DWORD, wt.HANDLE, wt.DWORD)
release_mutex = api(KERNEL, "ReleaseMutex", wt.BOOL, wt.HANDLE)


def _startup_commands():
    executable = Path(sys.executable)
    if getattr(sys, "frozen", False):
        base = [str(executable)]
    else:
        pythonw = executable.with_name("pythonw.exe")
        if pythonw.is_file():
            executable = pythonw
        base = [str(executable), str(Path(__file__).resolve().parents[2] / "main.py")]
    return [*base, "--watch-chatgpt"], [*base, "--from-chatgpt"]


def _spawn(argv):
    # Both launch directions start an independent instance that can outlive its parent.
    environment = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"} if getattr(sys, "frozen", False) else None
    subprocess.Popen(argv, creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment)


def _read_value(key):
    try:
        return winreg.QueryValueEx(key, RUN_VALUE)
    except FileNotFoundError:
        return None


def _registered_command():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as key:
            value = _read_value(key)
    except FileNotFoundError:
        return None
    return value[0] if value and value[1] == winreg.REG_SZ and isinstance(value[0], str) else None


def set_chatgpt_startup(enabled: bool) -> None:
    """Install and start the watcher, or stop it by removing its registration."""
    if not enabled:
        with suppress(FileNotFoundError):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, RUN_VALUE)
        return

    watcher, _ = _startup_commands()
    command = subprocess.list2cmdline(watcher)
    if len(command.encode("utf-16-le")) // 2 > 260:
        raise OSError("Windows 登录启动命令超过 260 个字符。请将 ThoughtSprite 移到较短的路径后再试。")
    access = winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, access) as key:
        previous = _read_value(key)
        winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, command)
        try:
            _spawn(watcher)
        except OSError:
            if _read_value(key) == (command, winreg.REG_SZ):
                if previous is None:
                    winreg.DeleteValue(key, RUN_VALUE)
                else:
                    winreg.SetValueEx(key, RUN_VALUE, 0, previous[1], previous[0])
            raise


@contextmanager
def _session_mutex(name=MUTEX_NAME, timeout_ms=MUTEX_TIMEOUT_MS):
    mutex = create_mutex(None, False, name)
    if not mutex:
        raise ct.WinError(ct.get_last_error())
    owned = False
    try:
        status = wait_for_single_object(mutex, timeout_ms)
        if status not in (0x0, 0x80, 0x102):
            raise ct.WinError(ct.get_last_error())
        owned = status in (0x0, 0x80)  # Acquired normally or after its previous owner exited.
        yield owned
    finally:
        if owned:
            release_mutex(mutex)
        close_handle(mutex)


def _chatgpt_session_pids(detector):
    windows = detector.candidates()
    if detector.last_error:
        return None
    # The detector already validates the package and includes minimized windows.
    return frozenset(window.pid for window in windows if window.kind in {"main", "companion"})


def _watch_loop(is_registered, session_pids, start_companion, wait):
    observed = frozenset()
    empty_polls = 0
    while is_registered():
        pids = session_pids()
        if pids is None:
            empty_polls = 0
        elif not pids:
            empty_polls += 1
            if empty_polls >= EMPTY_POLLS_TO_REARM:
                observed = frozenset()
        else:
            empty_polls = 0
            if observed.isdisjoint(pids):
                # Attempt once per ChatGPT session, even if the companion is already running.
                if not is_registered():
                    break
                with suppress(OSError):
                    start_companion()
                observed = pids
            else:
                observed |= pids
        wait(POLL_SECONDS)


def watch_chatgpt() -> int:
    """Silent login mode that starts the GUI when the official client opens."""
    watcher, companion = _startup_commands()
    command = subprocess.list2cmdline(watcher).casefold()

    def is_registered():
        return (_registered_command() or "").casefold() == command

    try:
        if is_registered():
            with _session_mutex() as owns_watch:
                if owns_watch:
                    detector = ChatGPTWindowDetector()
                    _watch_loop(is_registered, lambda: _chatgpt_session_pids(detector), lambda: _spawn(companion), time.sleep)
    except OSError:
        return 1
    return 0
