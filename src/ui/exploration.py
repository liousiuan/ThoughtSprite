"""Temporary trips use screen coordinates. Only direct manipulation changes home."""
import math
from time import monotonic

from PySide6.QtCore import QObject, QPoint, QRect, QTimer, QAbstractAnimation
from src.services.companion_input import idle_seconds


def bound(point, home, area):
    return QPoint(max(area.left(), min(point.x(), area.right()+1-home.width())),
                  max(area.top(), min(point.y(), area.bottom()+1-home.height())))


def glide(start, end, t, lift):
    t = max(0., min(t, 1.))
    f = t*t*(3-2*t)
    return start + (end-start)*f - QPoint(0, round(lift*math.sin(math.pi*t)**2))


def coast(position, velocity, limit, dt):
    speed = velocity * math.exp(-7*dt)
    position += (velocity-speed)/7
    if position < 0 or position > limit:
        return max(0, min(limit, position)), -speed*.33
    return position, speed


class Exploration(QObject):
    def __init__(self, overlay):
        super().__init__(overlay)
        self.o = overlay
        self.home = QRect()
        self.origin = QPoint()
        self.area = QRect()
        self.phase = None
        self.slot = 0
        self.next = monotonic()+25
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.velocity = (0., 0.)
        self.sample = None
        self.menu = overlay.actions.addMenu("自由探索")
        for key, label in (("travel","绕一小圈"), ("sit","去任务栏坐坐"), ("peek","从屏幕边缘探头"),
                           ("lift","预览悬空姿势")):
            self.menu.addAction(label, lambda checked=False, k=key: QTimer.singleShot(0, lambda: self.start(k, True)))
        self.menu.addSeparator()
        self.menu.addAction("回到原位", self.finish)
        self.menu.addAction("自主移动设置见「设置 → 动画」").setEnabled(False)

    def layout(self, geometry, area):
        if self.phase and (area != self.area or geometry.size() != self.home.size()):
            self.finish()
        self.area, self.home = area, geometry
        return QRect(self.o.pos(), geometry.size()) if self.phase else geometry

    def finish(self):
        if not self.phase:
            return
        self.phase = None
        self.timer.setInterval(1000)
        self.o.stage.set_trip(None)
        self.o.stage.update()
        self.o.caption.setVisible(bool(self.o.caption.text()))
        self.o.move(self.home.topLeft())
        self.next = monotonic()+65

    def pin(self):
        if not self.phase:
            return
        delta = self.o.pos()-self.origin
        self.home.moveTopLeft(self.o.pos())
        self.finish()
        for key, diff in (("offset_x",delta.x()), ("offset_y",delta.y())):
            self.o.settings.set(key, diff)

    def safe(self):
        o = self.o
        return (o.isVisible() and not o.stage.focus and o.stage.companion and not o.settings["editing"]
                and not o.awakening.busy and not o.drag and not o.actions.isVisible()
                and not o.codex_panel.notice and not o.codex_panel.progress_panel.isVisible()
                and not o.bubble.isVisible() and self.home.isValid())

    def start(self, key, manual=False):
        self.finish()
        o = self.o
        if not self.safe():
            if manual:
                o.say("请开启灵动陪伴并等待当前互动结束")
            return
        self.manual, self.mode = manual, o.settings["roaming"]
        self.kind = key
        self.phase = "out"
        self.started = monotonic()
        self.start_point = self.home.topLeft()
        area = self.area
        right = self.home.center().x() < area.center().x()
        x = self.home.x() + (1 if right else -1)*min(175, area.width()//4)
        y = self.home.y()
        if key == "peek":
            x = area.left() if right else area.right()-self.home.width()+1
        if key == "sit":
            y = area.bottom()-self.home.height()+1
        if key == "travel" and self.mode == "free":
            x = area.right()-self.home.width()-40 if right else area.left()+40
        self.end = bound(QPoint(x,y), self.home, area)
        if key == "lift":
            self.end = self.start_point
        self.duration = max(1.25, (self.end-self.start_point).manhattanLength()/410)
        self.hold = {"travel":.05, "sit":8., "peek":4., "lift":3.}[key]
        self.timer.setInterval(20)
        o.stage.reaction.stop()
        o.caption.hide()
        self.tick()

    def tick(self):
        o = self.o
        now = monotonic()
        if not self.phase:
            if (o.settings["roaming"] in ("local","free") and now >= self.next and self.safe()
                    and not o.stage.thinking and 15 < idle_seconds() < 270
                    and not o.stage.companion.pose and not o.stage.companion.ambience.active
                    and o.stage.reaction.state() != QAbstractAnimation.State.Running):
                options = ("travel","sit","peek") if o.settings["roaming"] == "free" else ("travel",)
                self.start(options[self.slot % len(options)])
                self.slot += 1
            return
        if self.phase == "coast":
            self.inertia(now)
            return
        if o.drag or o.actions.isVisible():
            return
        actor = o.stage.companion
        if (not self.safe() or self.mode != o.settings["roaming"] or
                (not self.manual and (o.stage.thinking or actor.pose in ("typing","sleep") or actor.ambience.active))):
            self.finish()
            return
        elapsed = now-self.started
        returning = elapsed >= self.duration+self.hold
        t = (elapsed-self.duration-self.hold if returning else elapsed)/self.duration
        if returning and t >= 1:
            self.finish()
            return
        a,b = (self.end,self.start_point) if returning else (self.start_point,self.end)
        pose = self.kind if t >= 1 or self.kind == "lift" else "travel"
        if self.kind == "lift":
            position = a
        else:
            position = glide(a,b,t, min(84, self.home.height()*.22))
        reverse = self.end.x()!=self.area.left() if pose=="peek" else pose=="travel" and b.x()<a.x()
        o.stage.set_trip(pose, reverse)
        o.move(bound(position,self.home,self.area))
        o.stage.update()

    def track(self, position):
        now = monotonic()
        if self.sample:
            prev, last = self.sample
            dt = now-last
            if dt > .14:
                self.velocity = (0.,0.)
            elif position == prev:
                return
            elif dt > .003:
                delta = position-prev
                self.velocity = tuple(max(-1800., min(1800., v*.35+d*.65/dt))
                                      for v,d in zip(self.velocity,(delta.x(),delta.y())))
        else:
            self.velocity = (0.,0.)
        self.sample = position,now

    def release(self):
        sample,self.sample = self.sample,None
        now = monotonic()
        if (not sample or now-sample[1] > .1 or not self.o.settings["physics"]
                or not self.o.touch_enabled() or not self.home.isValid() or math.hypot(*self.velocity)<260):
            return
        self.phase = "coast"
        self.last = now
        self.xy = (self.o.x()-self.area.x(),self.o.y()-self.area.y())
        self.timer.setInterval(16)
        self.o.stage.set_trip("lift")

    def inertia(self, now):
        dt = min(.06,now-self.last)
        self.last = now
        limits = self.area.width()-self.home.width(),self.area.height()-self.home.height()
        self.xy,self.velocity = zip(*(coast(x,v,limit,dt) for x,v,limit in zip(self.xy,self.velocity,limits)))
        self.o.move(self.area.topLeft()+QPoint(*map(round,self.xy)))
        if not self.safe() or math.hypot(*self.velocity)<45:
            self.pin()
            if self.o.stage.companion:
                self.o.stage.companion.touch.play("landing", now, .52)
