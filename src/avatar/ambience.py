"""Nonblocking ambient cues. Active gestures and Codex always take precedence."""
import math
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QFontMetrics

ART = ("battery", "fan", "night")
LABELS = {"battery": "电量偏低，记得充电", "plug": "电源已接通", "fan": "CPU 持续高负载",
          "offline": "网络连接中断", "online": "网络已恢复", "night": "夜深了，早点休息",
          "resume": "欢迎回来", "music": "随声律动"}
MAPPING = {"plug": "wave", "online": "wave", "offline": "think", "resume": "wave"}


class Ambience:
    def __init__(self):
        self.pending = {}
        self.active = None
        self.until = self.started = self.energy = self.beat = 0.
        self.demo = False
        self.caption = ""

    def offer(self, key, now, caption="", demo=False):
        if demo:
            self.start(key, now, "预览 · " + LABELS[key], True)
            return
        opposite = {"plug":"battery", "battery":"plug", "online":"offline", "offline":"online"}.get(key)
        if opposite:
            self.pending.pop(opposite, None)
            if self.active == opposite and not self.demo:
                self.active = None
        self.pending[key] = (now + 22, caption or LABELS[key])

    def start(self, key, now, caption, demo):
        self.active, self.started, self.demo, self.caption = key, now, demo, caption
        self.until = now + (6 if key in ART else 4)

    def step(self, now, free):
        if now >= self.until or (not free and not self.demo):
            self.active = None
            self.demo = False
        if self.active is None and free:
            while self.pending:
                key = next(iter(self.pending))
                expires, caption = self.pending.pop(key)
                if now < expires:
                    self.start(key, now, caption, False)
                    break
        target = self.energy if free and not self.active else 0.
        if self.active == "music" and self.demo:
            target = .55 + .43 * math.sin((now - self.started) * 11.)
        self.beat += (target - self.beat) * (.52 if target > self.beat else .22)
        return MAPPING.get(self.active, self.active if self.active in ART else None)


def paint_cue(p, rect, actor, time, particles):
    env = actor.ambience
    if not env.active and env.beat < .03:
        return
    p.save()
    color = QColor(actor.profile.accent)
    if env.active:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(24, 20, 51, 222))
        font = p.font()
        font.setPixelSize(12)
        p.setFont(font)
        fm = QFontMetrics(font)
        w = min(p.viewport().width() - 6, fm.horizontalAdvance(env.caption) + 24)
        # Use logical coordinates even on monitors with fractional scaling.
        w = min(w, p.window().width() - 6)
        h = p.window().height()
        box = QRectF((p.window().width()-w)/2, h-24, w, 22)
        p.drawRoundedRect(box, 11, 11)
        p.setPen(QColor("#faf7ff"))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, fm.elidedText(env.caption, Qt.TextElideMode.ElideRight, int(w)-10))
    if particles and env.beat > .03:
        for i in range(4):
            progress = (time * .68 + i * .25) % 1
            p.save()
            side = -1 if i % 2 else 1
            p.translate(rect.center().x() + side * min(rect.width() * .35, 85) + math.sin(progress * 6)*8,
                        rect.top() + rect.height() * .42 - progress * 45)
            p.rotate(12 * side)
            p.setOpacity(min(1., env.beat * 2) * math.sin(math.pi * progress))
            p.setBrush(color)
            p.setPen(QPen(color, 1.6))
            p.drawEllipse(QPointF(), 2.6, 1.8)
            p.drawLine(QPointF(2,0), QPointF(2,-10))
            p.drawLine(QPointF(2,-10), QPointF(6,-7))
            p.restore()
    if particles and env.active in ("online", "plug", "offline"):
        p.setPen(QPen(color, 2))
        x = min(p.window().width()-18, rect.center().x()+rect.width()*.26)
        p.translate(x, max(18.,rect.top()+rect.height()*.16+3*math.sin(time*4)))
        if env.active == "plug":
            path = QPainterPath(QPointF(3,-10))
            for pt in ((-6,1),(0,1),(-3,10),(6,-2),(1,-2),(3,-10)):
                path.lineTo(*pt)
            p.fillPath(path, QColor("#ffe8a3"))
        else:
            for r in (5, 10, 15):
                p.drawArc(QRectF(-r,-r,2*r,2*r), 45*16, 90*16)
            if env.active == "offline":
                p.setPen(QPen(QColor("#ff858e"), 2.5))
                p.drawLine(-9,-16,9,1)
    p.restore()
