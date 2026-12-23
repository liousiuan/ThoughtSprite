"""A compact, non-activating companion to the hovering sprite."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from src.ui.desktop_cleanup import adjacent_position


class AwakeningPanel(QWidget):
    def __init__(self, overlay, *, title="星翼觉醒", scrollable=False, clickable=False):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus)
        if not (scrollable or clickable):
            flags |= Qt.WindowType.WindowTransparentForInput
        super().__init__(overlay, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle(title)
        panel = QFrame(objectName="AwakeningCard")
        panel.setStyleSheet("""
            #AwakeningCard { background: rgba(25, 23, 48, 235); border: 1px solid #9a8abd; border-radius: 13px; }
            QLabel { background: transparent; color: #d9d2ef; font-size: 12px; }
            #AwakeningTitle { color: #f4eeff; font-size: 16px; font-weight: 650; }
        """)
        self.heading = QLabel(objectName="AwakeningTitle", textFormat=Qt.TextFormat.PlainText)
        self.details = QLabel(wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        box = QVBoxLayout(panel)
        box.setContentsMargins(14, 11, 14, 12)
        box.setSpacing(5)
        box.addWidget(self.heading, 0, Qt.AlignmentFlag.AlignTop)
        self.scroll = None
        if scrollable:
            self.heading.setWordWrap(True)
            self.details.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self.scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
            self.scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.scroll.viewport().setStyleSheet("background: transparent;")
            self.scroll.setWidget(self.details)
            box.addWidget(self.scroll, 1)
        else:
            box.addWidget(self.details, 0, Qt.AlignmentFlag.AlignTop)
            box.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(panel)

    def present(self, anchor, area, heading, lines, *, below=False, avoid=()):
        self.heading.setText(heading)
        separator = "\n\n" if self.scroll else "\n"
        if self.details.textFormat() == Qt.TextFormat.RichText:
            separator = "<br/><br/>"
        body = separator.join(lines)
        if body != self.details.text():
            self.details.setText(body)
        work = area.adjusted(6, 6, -6, -6)
        for width in (318, 258, 196) if self.scroll else (258, 196):
            width = min(width, work.width())
            self.ensurePolished()
            text_width = max(1, width - 28)
            text_height = self.details.heightForWidth(text_width)
            if self.scroll:
                heading_height = self.heading.heightForWidth(text_width)
                overhead = 31 + heading_height
                side = max(anchor.left() - work.left(), work.right() - anchor.right()) - 12
                vertical = max(anchor.top() - work.top(), work.bottom() - anchor.bottom()) - 12
                # Shorten the viewport when the full list cannot fit beside the avatar.
                limit = work.height() if width <= side else vertical
                space = work.bottom() - anchor.bottom() - 12
                if below and space >= overhead + min(text_height, 38):
                    limit = space
                if limit < min(overhead + text_height, overhead + 38):
                    continue
                height = min(overhead + text_height, limit)
            else:
                height = 31 + self.heading.sizeHint().height() + text_height
            self.setFixedSize(width, height)
            point = adjacent_position(anchor, area, self.size(), below=below, avoid=avoid)
            if point is not None:
                self.move(point)
                self.show()
                return True
        self.hide()
        return False
