import ctypes as ct
from ctypes import wintypes as wt
from time import monotonic

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, Signal

from src.adapters.window_detector import (
    CODEX_PACKAGE, EVENT_PROC, ChatGPTWindowDetector, api, find_codex_process, foreground_window, get_ancestor,
    is_codex_process, set_win_event, unhook_win_event,
)


class SessionFilter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def nativeEventFilter(self, event_type, message):
        msg = wt.MSG.from_address(int(message))
        if msg.message == 0x02B1 and msg.wParam in (7, 8):
            self.callback(msg.wParam == 7)
        return False, 0


class WindowTracker(QObject):
    changed = Signal(object)
    navigation = Signal(bool)

    def __init__(self, app, notification_hwnd):
        super().__init__()
        self.app = app
        self.notification_hwnd = notification_hwnd
        self.detector = ChatGPTWindowDetector()
        self.target = None
        self.codex_pid = None
        self.next_codex_scan = 0.
        self.foreground = None
        self.pinned = None
        self.auto_connect = True
        self.locked = False
        self.pending = QTimer(self, singleShot=True, interval=40)
        self.pending.timeout.connect(self.refresh_pending)
        self.navigation_hint = None
        self.fallback = QTimer(self, interval=1800)
        self.fallback.timeout.connect(self.refresh)
        self.callback = EVENT_PROC(self.win_event)
        self.hooks = [hook for start, end in ((3, 3), (0x16, 0x17), (0x8000, 0x8003),
                                              (0x8005, 0x8006), (0x800B, 0x800C))
                      if (hook := set_win_event(start, end, None, self.callback, 0, 0, 2))]
        self.session_filter = SessionFilter(self.set_locked)
        self.app.installNativeEventFilter(self.session_filter)
        wts = ct.WinDLL("wtsapi32")
        register = api(wts, "WTSRegisterSessionNotification", wt.BOOL, wt.HWND, wt.DWORD)
        self.unregister = api(wts, "WTSUnRegisterSessionNotification", wt.BOOL, wt.HWND)
        self.registered = register(notification_hwnd, 0)
        self.fallback.start()

    def win_event(self, _hook, event, hwnd, obj, child, *_):
        if not hwnd:
            return
        if event in (0x8005, 0x8006, 0x800C):
            title_changed = event == 0x800C
            if not self.target or (title_changed and (obj or child or self.target.hwnd != hwnd)):
                return
            hwnd = hwnd if title_changed else get_ancestor(hwnd, 2)
            if hwnd != self.target.hwnd:
                return
            previous = self.navigation_hint
            if previous is None or previous[0] != hwnd or title_changed:
                self.navigation_hint = hwnd, title_changed
        elif event >= 0x8000 and (obj or child):
            return
        if event == 0x800B and (not self.target or self.target.hwnd != hwnd):
            return
        if not self.pending.isActive():
            self.pending.start()

    def refresh_pending(self):
        hint, self.navigation_hint = self.navigation_hint, None
        self.refresh()
        if hint and self.target and self.target.visible and hint[0] == self.target.hwnd:
            self.navigation.emit(hint[1])

    def set_locked(self, locked):
        if self.locked == locked:
            return
        before = self.target, self.foreground, self.codex_pid
        self.locked = locked
        self.refresh()
        if before == (self.target, self.foreground, self.codex_pid):
            self.changed.emit(self.target)

    def codex_process(self, target):
        if self.locked:
            return None
        if target and target.package.casefold() == CODEX_PACKAGE and target.kind in {"main", "companion"}:
            return target.pid
        if self.pinned and self.pinned[1] != self.codex_pid:
            return None
        if self.codex_pid and (self.auto_connect or self.pinned) and is_codex_process(self.codex_pid):
            return self.codex_pid
        if not self.auto_connect or self.pinned:
            return None
        now = monotonic()
        if now < self.next_codex_scan and not self.codex_pid:
            return None
        self.next_codex_scan = now + self.fallback.interval() / 1000
        return find_codex_process()

    def refresh(self):
        target = self.detector.choose(self.pinned, allow_discovery=self.auto_connect) if not self.locked else None
        foreground = foreground_window()
        codex_pid = self.codex_process(target)
        if (target, foreground, codex_pid) != (self.target, self.foreground, self.codex_pid):
            self.target = target
            self.foreground = foreground
            self.codex_pid = codex_pid
            self.changed.emit(target)

    def close(self):
        self.pending.stop()
        self.fallback.stop()
        for handle in self.hooks:
            unhook_win_event(handle)
        if self.registered:
            self.unregister(self.notification_hwnd)
        self.app.removeNativeEventFilter(self.session_filter)
