import re
from collections import deque
from dataclasses import dataclass
from html import escape
from time import monotonic

from PySide6.QtCore import QObject, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QCursor, QDesktopServices
from PySide6.QtWidgets import QApplication

from src.ui.awakening_panel import AwakeningPanel


NOTICE_SECONDS = 7.
NOTICE_GAP = .25
THREAD_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)


@dataclass(frozen=True)
class CodexCardItem:
    title: str
    progress: str = ""
    thread: str = ""
    response: str = ""

    def markup(self):
        title = escape(self.title)
        if self.progress:
            title = f"<b>{title}</b><br/>{escape(self.progress)}"
        if THREAD_ID.fullmatch(self.thread):
            return f'<a href="{self.thread}" style="color:#d9c7ff;">{title}</a>'
        return title


class CodexNoticePanel(AwakeningPanel):
    clicked = Signal()

    def __init__(self, overlay):
        super().__init__(overlay, title="Codex 工作动态", clickable=True)
        self.pressed = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pressed = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pressed, self.pressed = self.pressed, False
            if pressed and self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def hideEvent(self, event):
        self.pressed = False
        super().hideEvent(event)


class CodexWorkPanel(QObject):
    def __init__(self, overlay):
        super().__init__(overlay)
        self.overlay = overlay
        self.dialogue_panel = None
        self.panel = CodexNoticePanel(overlay)
        self.panel.clicked.connect(self.open_notice)
        self.progress_panel = AwakeningPanel(overlay, title="Codex 当前任务", scrollable=True)
        details = self.progress_panel.details
        details.setTextFormat(Qt.TextFormat.RichText)
        details.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse)
        details.setOpenExternalLinks(False)
        details.linkActivated.connect(self.open_progress)
        self.status = None
        self.notices = deque()
        self.notice_shown = None
        self.notice_remaining = NOTICE_SECONDS
        self.next_notice_at = 0.
        self.notice_layout = None
        self.hover_since = None
        self.hover_until = 0.
        self.empty_card_after = 0.
        self.last_card = None
        self.timer = QTimer(self, interval=125)
        self.timer.timeout.connect(self.update)

    def configure(self, status):
        self.status = status
        if status is not None and self.overlay.fullscreen_quiet:
            self.pause()
            return
        if status is None or not self.overlay.isVisible():
            self.reset()
        else:
            if not self.timer.isActive():
                self.timer.start()
            self.update()

    @property
    def notice(self):
        return self.notices[0] if self.notices else None

    def notify(self, heading, item):
        if self.status is None or not (self.overlay.isVisible() or self.overlay.fullscreen_quiet):
            return
        self.notices.append((heading, item))
        self.update()

    def open_thread(self, thread):
        if not THREAD_ID.fullmatch(thread):
            return False
        opened = QDesktopServices.openUrl(QUrl(f"codex://threads/{thread}"))
        if not opened:
            self.overlay.say("无法打开 Codex 对话，请检查桌面端是否支持对话链接")
        return opened

    def open_progress(self, thread):
        if (self.status and self.progress_panel.isVisible()
                and any(item.thread == thread for item in self.status[1]) and self.open_thread(thread)):
            self.hover_since = None
            self.hide_progress()

    def open_notice(self):
        if self.notice and self.panel.isVisible() and self.open_thread(self.notice[1].thread):
            self.advance_notice(monotonic())
            self.update()

    def hide_progress(self):
        self.progress_panel.hide()
        self.last_card = None

    def defer_empty_card(self, until):
        # A touch may keep the pointer on the sprite. Only defer the empty
        # hover placeholder; real tasks and completion notices always win.
        if self.status and not self.status[1]:
            self.empty_card_after = until
            self.hide_progress()

    def hide_notice(self, now):
        if self.notice_shown is not None:
            self.notice_remaining = max(0., self.notice_remaining - (now - self.notice_shown))
            self.notice_shown = None
        self.panel.hide()
        self.notice_layout = None

    def advance_notice(self, now):
        self.notices.popleft()
        self.hide_notice(now)
        self.notice_remaining = NOTICE_SECONDS
        self.next_notice_at = now + NOTICE_GAP

    def pause(self):
        self.timer.stop()
        self.hover_since = None
        self.hide_progress()
        self.hide_notice(monotonic())

    def reset(self):
        self.timer.stop()
        self.notices.clear()
        self.hover_since = None
        self.hide_progress()
        self.hide_notice(monotonic())
        self.notice_remaining = NOTICE_SECONDS
        self.next_notice_at = 0.

    def update(self):
        overlay = self.overlay
        if overlay.fullscreen_quiet:
            self.pause()
            return
        if self.status is None or not overlay.isVisible():
            self.reset()
            return
        now = monotonic()
        if self.notice_shown is not None and now - self.notice_shown >= self.notice_remaining:
            self.advance_notice(now)
        if overlay.awakening.busy or overlay.drag is not None or overlay.actions.isVisible():
            self.hover_since = None
            self.hide_progress()
            self.hide_notice(now)
            return
        anchor = overlay.stage.avatar_rect().toAlignedRect()
        anchor.moveTopLeft(overlay.stage.mapToGlobal(anchor.topLeft()))
        pointer = QCursor.pos()
        hovering = anchor.contains(pointer) and (
            not (overlay.settings["interactive"] or overlay.settings["editing"])
            or QApplication.widgetAt(pointer) is overlay
        )
        if hovering:
            if self.hover_since is None:
                self.hover_since = now
            self.hover_until = now + .45
        elif self.progress_panel.isVisible() and self.progress_panel.geometry().contains(pointer):
            self.hover_until = now + .45
        elif not self.progress_panel.isVisible() or now >= self.hover_until:
            self.hover_since = None
        # Ignore the avatar's small idle motion when positioning an open card.
        screen = overlay.app.screenAt(anchor.center()) or overlay.screen()
        area = screen.availableGeometry()
        anchor = anchor.adjusted(-4, -8, 4, 8)
        layout = overlay.geometry(), area, overlay.stage.registry, overlay.stage.level
        avoid = []
        if self.dialogue_panel and self.dialogue_panel.isVisible():
            avoid.append(self.dialogue_panel.geometry().adjusted(-6, -6, 6, 6))
        if overlay.bubble.isVisible():
            avoid.append(overlay.bubble.geometry().translated(overlay.mapToGlobal(overlay.rect().topLeft())))
        layout = (*layout, avoid)
        if self.notice:
            self.hide_progress()
            if now >= self.next_notice_at and layout != self.notice_layout:
                heading, item = self.notice
                linked = bool(THREAD_ID.fullmatch(item.thread))
                lines = (item.title,)
                if item.response and overlay.settings["dialogue"]:
                    lines += (item.response,)
                if linked:
                    lines += ("点击查看对话 ↗",)
                cursor = Qt.CursorShape.PointingHandCursor if linked else Qt.CursorShape.ArrowCursor
                self.panel.setCursor(cursor)
                if not self.panel.present(anchor, area, heading, lines, below=True, avoid=avoid):
                    self.hide_notice(now)
                elif self.notice_shown is None:
                    self.notice_shown = now
                self.notice_layout = layout
            return
        if (self.hover_since is None or now - self.hover_since < .35
                or (not self.status[1] and now < self.empty_card_after)):
            self.hide_progress()
            return
        display = self.status, layout
        if display != self.last_card:
            fresh = not self.progress_panel.isVisible()
            heading, items = self.status
            shown = self.progress_panel.present(anchor, area, heading, tuple(item.markup() for item in items),
                                                below=True, avoid=avoid)
            if fresh and shown:
                self.progress_panel.scroll.verticalScrollBar().setValue(0)
            self.last_card = display
