"""Click-through light left below the rising sprite."""

import math

from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class AscentTrail(QWidget):
    def __init__(self, owner):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowTransparentForInput)
        super().__init__(owner, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.time = self.strength = 0.
        self.detail = True

    def paint_at(self, origin, maximum_y, length, strength, time, detail):
        height = min(round(length), maximum_y - origin.y() + 1)
        if height < 12 or strength < .012:
            self.hide()
            return
        bounds = QRect(origin.x() - 38, origin.y(), 76, height)
        if self.geometry() != bounds:
            self.setGeometry(bounds)
        self.strength, self.time, self.detail = strength, time, detail
        if not self.isVisible():
            self.show()
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center, height = self.width() * .5, self.height()
        for side, color, width in ((-1, (193, 169, 250), 1.8), (1, (239, 231, 255), 1.1), (.3, (140, 126, 220), 2.4)):
            gradient = QLinearGradient(0, 0, 0, height)
            gradient.setColorAt(0, QColor(*color, 0))
            gradient.setColorAt(.16, QColor(*color, round(self.strength * 146)))
            gradient.setColorAt(.56, QColor(*color, round(self.strength * 68)))
            gradient.setColorAt(1, QColor(*color, 0))
            strand = QPainterPath(QPointF(center + side * 8, 0))
            strand.cubicTo(center + side * 21, height * .24, center - side * 14, height * .68, center + side * 2, height)
            painter.setPen(QPen(QBrush(gradient), width))
            painter.drawPath(strand)
        if self.detail:
            painter.setPen(Qt.PenStyle.NoPen)
            for index in range(13):
                t = (self.time * (.62 + (index % 4) * .11) + index * .618) % 1.
                x = center + math.sin(index * 2.4 + t * 2.) * (4 + 23 * t)
                y = t * height
                alpha = round(self.strength * 156 * math.sin(t * math.pi))
                radius = .58 + (index % 3) * .38
                painter.setBrush(QColor(223, 208, 255, alpha))
                painter.drawEllipse(QPointF(x, y), radius, radius)
