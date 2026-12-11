"""A click-through casting sigil and a trail to the confirmed desktop icon."""

import math
from time import monotonic

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class SpellCanvas(QWidget):
    def __init__(self, owner, area):
        super().__init__(owner, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setGeometry(area)
        self.scene = None

    def paintEvent(self, event):
        if self.scene is None:
            return
        start, target, curve, elapsed, outcome = self.scene
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(-self.x(), -self.y())
        painter.setBrush(Qt.BrushStyle.NoBrush)

        def ring(center, radius, alpha, angle, span, color=(198, 173, 255)):
            painter.setPen(QPen(QColor(*color, int(alpha)), 1.35))
            bounds = QRectF(center.x() - radius, center.y() - radius, 2*radius, 2*radius)
            painter.drawArc(bounds, int(angle*16), int(span*16))

        charge = min(1., elapsed / .23)
        if elapsed < .57:
            opacity = 195 * charge * min(1., (.57-elapsed)/.23)
            for index in range(3):
                ring(start, 11 + 6*index + 5*charge, opacity, elapsed*200 + 120*index, 84)
            painter.setPen(QPen(QColor(248, 240, 255, int(opacity)), 1.5))
            for direction in (-1, 1):
                painter.drawLine(start, start + QPointF(direction*9, 0))
                painter.drawLine(start, start + QPointF(0, direction*12))

        if .21 <= elapsed < .77:
            progress = min(1., (elapsed-.21)/.46)
            for index in range(14, -1, -1):
                fraction = max(0., progress - .023*index)
                point = curve.pointAtPercent(fraction)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(233, 218, 255, 244-14*index))
                radius = 4.4/(1+.20*index)
                painter.drawEllipse(point, radius, radius)
            painter.setBrush(Qt.BrushStyle.NoBrush)

        if elapsed >= .62:
            burst = min(1., (elapsed-.62)/.46)
            color = (237, 218, 255) if outcome is not False else (238, 181, 170)
            fade = 203*(1-burst)
            ring(target, 10 + 31*burst, fade, elapsed*160, 274, color)
            ring(target, 7 + 24*burst, fade*.55, -elapsed*190, 306, color)
            if outcome is not False:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(*color, int(fade)))
                for index in range(8):
                    angle = index*math.tau/8
                    offset = QPointF(math.cos(angle), math.sin(angle))*(13+31*burst)
                    painter.drawEllipse(target + offset, 1.7, 1.7)


class CleanupSpell(QObject):
    def __init__(self, overlay):
        super().__init__(overlay)
        self.overlay = overlay
        self.surfaces = []
        self.timer = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.pending = None

    def play(self, start, target, impact):
        self.stop()
        self.start, self.target = QPointF(start), QPointF(target)
        self.curve = QPainterPath(self.start)
        midpoint = (self.start + self.target)*.5
        midpoint.setY(midpoint.y() - 57)
        self.curve.quadTo(midpoint, self.target)
        bounds = self.curve.boundingRect().adjusted(-52, -52, 52, 52).toAlignedRect()
        for screen in QGuiApplication.screens():
            area = bounds.intersected(screen.geometry())
            if not area.isEmpty():
                self.surfaces.append(SpellCanvas(self.overlay, area))
        self.started, self.pending, self.outcome = monotonic(), impact, None
        self.timer.start()
        self.tick()

    def tick(self):
        elapsed = monotonic() - self.started
        if elapsed >= .67 and self.pending is not None:
            impact, self.pending = self.pending, None
            self.outcome = impact()
        if elapsed >= 1.10:
            self.stop()
            return
        for surface in self.surfaces:
            surface.scene = self.start, self.target, self.curve, elapsed, self.outcome
            surface.show()
            surface.update()

    def stop(self):
        self.timer.stop()
        self.pending = None
        for surface in self.surfaces:
            surface.hide()
            surface.deleteLater()
        self.surfaces.clear()
