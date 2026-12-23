"""A short-lived desktop selection gesture followed by one explicit confirmation."""

import ctypes as ct
from ctypes import wintypes as wt
from threading import Thread
from time import monotonic

from PySide6.QtCore import QEvent, QFile, QObject, QPoint, QRect, QTimer, Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QTextOption
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout

from src.adapters.desktop_files import desktop_view_at, resolve_desktop_file
from src.adapters.window_detector import USER, api
from src.ui.cleanup_spell import CleanupSpell

cursor_position = api(USER, "GetCursorPos", wt.BOOL, ct.POINTER(wt.POINT))
key_state = api(USER, "GetAsyncKeyState", ct.c_short, ct.c_int)


def adjacent_position(anchor, screen_area, size, *, below=False, avoid=()):
    gap = 12
    area = screen_area.adjusted(6, 6, -6, -6)
    if size.width() > area.width() or size.height() > area.height():
        return None

    width, height = size.width(), size.height()
    center_x = anchor.center().x() - width // 2
    center_y = anchor.center().y() - height // 2
    candidates = ((anchor.right() + gap + 1, center_y),
                  (anchor.left() - gap - width, center_y),
                  (center_x, anchor.bottom() + gap + 1),
                  (center_x, anchor.top() - gap - height))
    protected = anchor.adjusted(-gap, -gap, gap, gap)
    if below:
        candidates = (candidates[2], *candidates[:2], candidates[3])
    for x, y in candidates:
        position = QPoint(max(area.left(), min(x, area.right() - width + 1)),
                          max(area.top(), min(y, area.bottom() - height + 1)))
        rect = QRect(position, size)
        if not rect.intersects(protected) and not any(rect.intersects(other) for other in avoid):
            return position
    return None


class CleanupConfirmation(QDialog):
    def __init__(self, owner, path):
        flags = Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        super().__init__(owner, flags)
        self.setWindowTitle("桌面精灵 · 清理确认")
        self.setObjectName("CleanupConfirmation")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("QDialog#CleanupConfirmation { background: transparent; }")
        card = QFrame(objectName="CleanupCard")
        card.setStyleSheet("""
            QFrame#CleanupCard { background: #191d36; border: 1px solid #69618e; border-radius: 14px; }
            QLabel#CleanupPrompt { color: #faf5ff; font-size: 17px; font-weight: 650; }
            QLabel#CleanupDetail { color: #b6b1d4; font-size: 12px; }
            QPlainTextEdit#CleanupPath { background: #11142b; border: 1px solid #383657; border-radius: 8px;
                padding: 3px; color: #eeeaff; font-size: 12px; }
            QPushButton#CleanupMove { background: #c6afff; color: #241940; font-weight: 650;
                border: 1px solid #c6afff; border-radius: 8px; padding: 7px 10px; }
            QPushButton#CleanupMove:hover { background: #ddcdff; }
        """)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        self.prompt = QLabel("是这个文件吗？", objectName="CleanupPrompt")
        layout.addWidget(self.prompt)
        detail = QLabel("确认后将这个文件移到回收站。", objectName="CleanupDetail")
        detail.setWordWrap(True)
        layout.addWidget(detail)
        self.path_display = QPlainTextEdit(str(path), readOnly=True, objectName="CleanupPath")
        self.path_display.setAccessibleName("待确认文件的完整路径")
        self.path_display.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.path_display.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.path_display.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.path_display.setFixedHeight(51)
        layout.addWidget(self.path_display)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch()
        self.cancel_button = QPushButton("取消", default=True)
        self.move_button = QPushButton("移到回收站", objectName="CleanupMove", autoDefault=False)
        self.cancel_button.clicked.connect(self.reject)
        self.move_button.clicked.connect(self.accept)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.move_button)
        layout.addLayout(buttons)

    def size_for_width(self, width):
        self.setFixedWidth(width)
        self.ensurePolished()
        self.adjustSize()
        return self.size()


class DesktopCleanup(QObject):
    resolved = Signal(int, object, object)

    def __init__(self, overlay):
        super().__init__(overlay)
        self.overlay = overlay
        self.poll = QTimer(self, interval=16)
        self.poll.timeout.connect(self.read_click)
        self.resolved.connect(self.show_confirmation)
        self.overlay.dismissed.connect(self.cancel)
        self.generation = 0
        self.deadline = 0
        self.pressed = False
        self.start_point = None
        self.dialog = None
        self.spell = CleanupSpell(overlay)
        self.overlay.installEventFilter(self)

    def arm(self):
        self.cancel()
        if not self.overlay.isVisible():
            return
        self.pressed = bool(key_state(1) & 0x8000)
        self.deadline = monotonic() + 25
        self.overlay.say("请点击桌面上的一个文件", 25000)
        self.poll.start()

    def cancel(self):
        self.generation += 1
        self.poll.stop()
        self.start_point = None
        self.spell.stop()
        self.overlay.bubble.hide()
        if self.dialog is not None:
            dialog, self.dialog = self.dialog, None
            dialog.reject()

    def eventFilter(self, watched, event):
        if watched is self.overlay and event.type() in (QEvent.Type.Move, QEvent.Type.Resize) and self.dialog:
            if not self.place_dialog(self.dialog):
                self.dialog.reject()
                self.overlay.say("请把精灵挪到屏幕一侧后再试")
        return super().eventFilter(watched, event)

    def place_dialog(self, dialog):
        anchor = self.overlay.frameGeometry()
        current_screen = self.overlay.screen()
        screens = [current_screen, *(screen for screen in QGuiApplication.screens() if screen != current_screen)]
        for area in (screen.availableGeometry() for screen in screens):
            for width in (326, 252):
                position = adjacent_position(anchor, area, dialog.size_for_width(width))
                if position is not None:
                    dialog.move(position)
                    return True
        return False

    def read_click(self):
        if monotonic() >= self.deadline:
            self.cancel()
            self.overlay.say("点选已结束")
            return
        pressed = bool(key_state(1) & 0x8000)
        if pressed == self.pressed:
            return
        self.pressed = pressed
        location = wt.POINT()
        if not cursor_position(ct.byref(location)):
            self.start_point = None
            return
        point = location.x, location.y
        if pressed:
            self.start_point = point
            return
        start, self.start_point = self.start_point, None
        if start is None or abs(point[0] - start[0]) + abs(point[1] - start[1]) > 12:
            return
        hwnd = desktop_view_at(point)
        if hwnd and desktop_view_at(start) == hwnd:
            self.poll.stop()
            generation = self.generation
            # Give Explorer a moment to commit the click's selection.
            target = QCursor.pos()
            QTimer.singleShot(90, lambda: self.lookup(generation, point, hwnd, target))

    def lookup(self, generation, point, hwnd, target):
        if generation != self.generation:
            return

        def resolve():
            ole = ct.OleDLL("ole32")
            candidate = None
            try:
                ole.CoInitializeEx(None, 0)
                try:
                    candidate = resolve_desktop_file(point, hwnd)
                finally:
                    ole.CoUninitialize()
            except OSError:
                pass
            try:
                self.resolved.emit(generation, candidate, target)
            except RuntimeError:
                pass  # The Qt window has already shut down.

        Thread(target=resolve, daemon=True, name="ThoughtSprite desktop file").start()

    def show_confirmation(self, generation, candidate, target=None):
        if (generation != self.generation or not self.overlay.isVisible() or self.dialog is not None
                or self.spell.timer.isActive()):
            return
        if candidate is None:
            if monotonic() < self.deadline:
                self.pressed = bool(key_state(1) & 0x8000)
                self.poll.start()
                self.overlay.say("请点选桌面上的单个文件", 4000)
            return

        self.overlay.bubble.hide()
        dialog = CleanupConfirmation(self.overlay, candidate.path)
        if not self.place_dialog(dialog):
            dialog.deleteLater()
            self.overlay.say("请把精灵挪到屏幕一侧后再试")
            return
        self.dialog = dialog

        def finished(result):
            if self.dialog is dialog:
                self.dialog = None
            dialog.deleteLater()
            if generation != self.generation or result != QDialog.DialogCode.Accepted:
                return
            if not candidate.still_exists():
                self.overlay.say("文件已变化，请重新选择")
                return
            stage = getattr(self.overlay, "stage", None)
            start = self.overlay.geometry().center()
            if stage is not None:
                bounds = stage.avatar_rect()
                hand = bounds.center().toPoint()
                hand.setX(round(bounds.left() + bounds.width() * .69))
                start = stage.mapToGlobal(hand)
            self.spell.play(start, target if target is not None else start,
                            lambda: self.finish_spell(generation, candidate))

        dialog.finished.connect(finished)
        dialog.open()
        dialog.cancel_button.setFocus(Qt.FocusReason.OtherFocusReason)

    def finish_spell(self, generation, candidate):
        if generation != self.generation or not self.overlay.isVisible():
            return False
        if not candidate.still_exists():
            self.overlay.say("文件已变化，请重新选择")
            return False
        success = QFile(str(candidate.path)).moveToTrash()
        self.overlay.say("已移到回收站" if success else "无法移到回收站")
        return success
