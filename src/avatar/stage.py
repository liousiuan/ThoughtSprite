"""A shared Qt avatar renderer with one interruptible transition and a cached star field."""

import math
import random
from time import monotonic

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QPointF, Property, QRectF, QPropertyAnimation,
    Qt, QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QCursor
from src.avatar.companion import Companion
from src.avatar.companion_art import (
    ALL_POSES, DAILY, TRAVEL, accents, animate_activity, cushion, eyes, expression, flutter, hands_for,
    pose_frame, swing_skirt, tapping,
)
from src.avatar.touch import region, WINGS
from src.avatar.personality import EDGES, SPECIAL
from src.avatar.ambience import ART, LABELS, paint_cue
from src.services.focus import ART as FOCUS

from src.avatar.awakening_visuals import (
    airborne_art, idle_art, paint_awakening, paint_head_orbit, paint_idle, posed_wings, resting_wings, visual_frame,
)

_REACTIONS = {
    "spin": (850, ((0, None), (.12, "turn-right"), (.34, "turn-back"), (.60, "turn-left"), (.86, None))),
    "jump": (740, ((0, None), (.11, "jump-ready"), (.32, "jump-tuck"), (.76, "jump-ready"), (.92, None))),
    "bow": (850, ((0, None), (.20, "bow"), (.79, None))),
    "wave": (1150, ((0, None), (.19, "wave"), (.86, None))),
    "cheer": (1000, ((0, None), (.19, "cheer"), (.85, None))),
    "think": (1550, ((0, None), (.17, "think"), (.89, None))),
}
REACTION_LABELS = {"jump": "跳跃", "spin": "转圈", "bow": "鞠躬", "wave": "挥手", "cheer": "庆祝", "think": "托腮思考"}
_AIRBORNE_POSES = {"jump-tuck", "wings-fold", "wings-half", "wings-open"}


def frame_weights(timeline, progress, fade):
    current = timeline[0][1]
    for boundary, following in timeline[1:]:
        if progress < boundary:
            if progress <= boundary - fade:
                break
            blend = (progress - (boundary - fade)) / fade
            return ((current, 1 - blend), (following, blend))
        current = following
    return ((current, 1.0),)


class AvatarStage(QWidget):
    activity_changed = Signal()
    petted = Signal()

    def __init__(self, registry, settings, parent=None, sky=False):
        super().__init__(parent)
        self.registry, self.settings, self.sky = registry, settings, sky
        self.level = 1
        self._progress = 1.0
        self.previous = {}
        self.ascending = True
        self.started = monotonic()
        self.companion = None
        self.trip = None
        self.focus = None
        self.reverse = False
        self.trip_start = 0.
        self.last_trip = None
        self.last_reverse = False
        self.transition = QPropertyAnimation(self, b"progress", self)
        self.transition.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.transition.finished.connect(self.previous.clear)
        self.reaction = QVariantAnimation(self, duration=650, startValue=0.0, endValue=1.0)
        self.reaction.valueChanged.connect(lambda _: self.update())
        self.reaction.finished.connect(self.update)
        self.action = "jump"
        self.thinking = False
        self.thought = QVariantAnimation(self, duration=220, startValue=0., endValue=0.)
        self.thought.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.thought.valueChanged.connect(lambda _: self.update())
        self._awakening = None
        self._awakening_return = None
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.tick)
        rng = random.Random(9315)
        self.stars = [(rng.random(), rng.random(), rng.uniform(0.5, 1.8), rng.random() * math.tau) for _ in range(84)]

    @Property(float)
    def progress(self):
        return self._progress

    @progress.setter
    def progress(self, value):
        self._progress = value
        self.update()

    def weights(self):
        weights = {level: weight * (1 - self.progress) for level, weight in self.previous.items()}
        weights[self.level] = weights.get(self.level, 0.0) + self.progress
        return {level: weight for level, weight in weights.items() if weight > 0.015}

    def set_level(self, level, animate=True):
        if self.level == level:
            return
        current = self.weights()
        self.transition.stop()
        self.ascending = level > self.level
        self.level = level
        if animate and self.settings["evolve"] and self.isVisible():
            self.previous = current
            self.progress = 0.0
            self.transition.setDuration(round(720 * 100 / self.settings["speed"]))
            self.transition.setStartValue(0.0)
            self.transition.setEndValue(1.0)
            self.transition.start()
        else:
            self.previous.clear()
            self.progress = 1.0

    def set_registry(self, registry):
        if self.registry is not registry:
            self.transition.stop()
            self.previous.clear()
            self.registry = registry
            self.companion = None
            self.reaction.stop()
            self.progress = 1.0
            self.update_ambient()

    def preview_companion(self, name):
        if self.companion and self._awakening is None:
            self.reaction.stop()
            if name in LABELS:
                self.companion.touch.action = None
                self.companion.demo_until = 0.
                self.companion.ambience.offer(name, monotonic(), demo=True)
            elif name in ("pout", "heart", "carry", "right"):
                self.companion.touch.play(name, monotonic(), 1.8)
            else:
                self.companion.touch.action = None
                self.companion.preview(name, monotonic())

    def touch_zone(self, point):
        form = self.registry[self.level]
        sway = math.sin((monotonic() - self.started) * self.settings["speed"] * .0195)
        scale = self.sprite_scale() * (1 + (.011 if self.level == 1 else .014) * sway)
        hover = (sway + 1) * self.height() * .007 if self.level >= 2 else 0.
        x = (point.x() - self.anchor().x()) / scale + form.pivot[0]
        y = (point.y() - self.anchor().y() + hover) / scale + form.pivot[1]
        character = self.registry.character
        zone = region(self.level, x, y, form.image.width(), eyes(character, self.level), EDGES.get(character, WINGS))
        if zone in ("left", "right") and form.image.toImage().pixelColor(int(x), int(y)).alpha() < 32:
            return "body"
        return zone

    def tick(self):
        if self.companion:
            from src.services.companion_input import idle_seconds
            pos = self.mapFromGlobal(QCursor.pos())
            form = self.registry[self.level]
            lx, ly, rx, ry, _, _, radius = eyes(self.registry.character, self.level)
            s = self.sprite_scale()
            face = (self.anchor().x() + ((lx + rx) / 2 - form.pivot[0]) * s,
                    self.anchor().y() + ((ly + ry) / 2 - form.pivot[1]) * s,
                    max(14., radius * s))
            touch = (not self.trip and self.settings["interactive"] and not self.settings["editing"] and self.settings["touch"]
                     and getattr(self.window(), "drag", None) is None)
            now = monotonic()
            available = (touch and not self.companion.pose and not self.thinking
                         and self.reaction.state() != QAbstractAnimation.State.Running)
            self.companion.touch.hover(self.touch_zone(pos) if available else None, now)
            petting = self.companion.pet_until > now
            self.companion.step(now, idle_seconds(), (pos.x(), pos.y()), face,
                                self.thinking, self.settings["sync_typing"], self.settings["auto_sleep"],
                                touch, self.settings["personality"],
                                self.focus.phase if self.focus and not self.focus.paused else None)
            if not petting and self.companion.pet_until > now:
                self.petted.emit()
        self.update()

    def update_ambient(self):
        active = (not self.sky and self.isVisible() and getattr(self.registry, "companion_dir", None)
                  and self.settings["idle"] and not self.settings["low_power"] and self.settings["companion"]
                  and self._awakening is None)
        if active and not self.companion:
            self.companion = Companion(monotonic(), self.registry.character)
            if self.thinking:
                self.companion.pose = "think"
        elif not active:
            self.companion = None
        if not self.sky:
            self.activity_changed.emit()
        ambient = not self.settings["low_power"] and (
            self.thinking or self.settings["idle"] or (self.sky and self.settings["particles"]))
        if self.isVisible() and ambient and self._awakening is None:
            # Offset changes reconfigure the overlay on each mouse move. Restarting
            # the timer here would postpone every frame during a continuous drag.
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()

    def refresh_animation(self):
        self.update_ambient()
        if not self.settings["evolve"]:
            self.transition.stop()
            self.previous.clear()
            self.progress = 1.0
        self.update()

    def play_reaction(self, action="jump"):
        if action in _REACTIONS and self.isVisible() and self._awakening is None:
            self.action = action
            self.reaction.stop()
            self.reaction.setDuration(_REACTIONS[action][0])
            self.reaction.start()

    def set_thinking(self, working):
        if working == self.thinking:
            return
        self.thinking = working
        start = self.thought.currentValue()
        self.thought.stop()
        self.thought.setStartValue(start)
        self.thought.setEndValue(float(working))
        if self.isVisible():
            self.thought.start()
        else:
            self.thought.setCurrentTime(self.thought.duration())
        self.update_ambient()
        self.update()

    def set_awakening(self, snapshot):
        previous = self._awakening
        self._awakening, self._awakening_return = visual_frame(snapshot, previous, self._awakening_return)
        if previous is None and self._awakening is not None:
            self.reaction.stop()
            self.update_ambient()
        elif previous is not None and self._awakening is None:
            self.update_ambient()
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_animation()

    def hideEvent(self, event):
        self.companion = None
        self.activity_changed.emit()
        self.timer.stop()
        self.reaction.stop()
        self.transition.stop()
        self.previous.clear()
        self.progress = 1.0
        super().hideEvent(event)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        width, height = self.width(), self.height()
        elapsed = (monotonic() - self.started) * self.settings["speed"] / 100
        idle = self.settings["idle"] and not self.settings["low_power"]
        clock = elapsed if idle else 0.0
        particles = self.settings["particles"] and not self.settings["low_power"]
        awakening = self._awakening
        detail = particles if self.settings["particles"] else None
        intensity = self.settings["intensity"] / 100
        if self.sky:
            gradient = QLinearGradient(0, 0, width * 0.75, height)
            gradient.setColorAt(0, QColor("#0d1433"))
            gradient.setColorAt(0.6, QColor("#17163c"))
            gradient.setColorAt(1, QColor("#0a1025"))
            painter.fillRect(self.rect(), gradient)
            if particles:
                self.paint_stars(painter, width, height, elapsed)
        anchor = self.anchor()
        reacting = self.reaction.state() == QAbstractAnimation.State.Running
        burst = math.sin(math.pi * self.progress) if self.previous else 0.0
        if not self.trip and ((self.level >= 4 and idle) or burst or self.sky):
            radius = max(1, min(width, height) * (0.4 + 0.12 * burst * (1 if self.ascending else -1)))
            center = QPointF(anchor.x(), anchor.y() - radius * .72)
            glow = QRadialGradient(center, radius)
            glow.setColorAt(0, QColor(155, 118, 251, min(255, round(((55 if self.sky else 29) + burst * 66) * intensity))))
            glow.setColorAt(1, QColor(117, 101, 250, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(center, radius, radius)
        if awakening is not None:
            paint_awakening(painter, anchor, width, height, awakening, intensity, foreground=False, detail=detail)
        sprites = list(self.sprite_frames(clock))
        if self.trip == "sit" and self.companion:
            bounds = sprites[-1][1]
            y = bounds.bottom() - bounds.height()*.30
            length = min(bounds.width()*.66, width*.41)
            gradient = QLinearGradient(width/2-length, y, width/2+length, y)
            color = QColor(self.companion.profile.accent)
            for stop, alpha in ((0.,0),(.25,180),(.5,240),(.75,180),(1.,0)):
                color.setAlpha(alpha)
                gradient.setColorAt(stop,color)
            painter.fillRect(QRectF(width/2-length,y,length*2,2.5),gradient)
        # Blend evolving forms and adjacent pose frames together on their own layer.
        if len(sprites) > 1:
            layer = QPixmap(self.size() * self.devicePixelRatioF())
            layer.setDevicePixelRatio(self.devicePixelRatioF())
            layer.fill(Qt.GlobalColor.transparent)
            blend = QPainter(layer)
            blend.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            blend.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            self.paint_frames(blend, sprites)
            blend.end()
            painter.drawPixmap(0, 0, layer)
        else:
            self.paint_frames(painter, sprites)

        painter.setOpacity(1.0)
        if self.trip and not awakening:
            painter.end()
            return
        if awakening is not None:
            paint_awakening(painter, anchor, width, height, awakening, intensity, foreground=True, detail=detail)
        elif particles:
            if self.level >= 3 or burst:
                self.paint_energy(painter, anchor, height, clock, burst, intensity)
            if idle and not reacting and not self.sky:
                paint_idle(painter, anchor, width, height, clock, intensity)
        living = self.companion if not reacting and not self.previous else None
        special = living and living.pose in DAILY + FOCUS
        if living:
            accents(painter, self.art_bounds(sprites), living, elapsed, particles)
            paint_cue(painter, self.art_bounds(sprites), living, elapsed, particles)
            if particles and living.touch.action in ("left", "right", "landing"):
                touch = living.touch
                landing = touch.action == "landing"
                t = (touch.age - .13) / .39 if landing else touch.age / .85
                if 0 < t < 1:
                    bounds = self.art_bounds(sprites)
                    painter.save()
                    painter.setPen(QPen(QColor(living.profile.accent), 1.4))
                    for i in range(7):
                        painter.setOpacity(math.sin(math.pi * t) * (.6 + .2 * (i % 3)))
                        dx = (i - 3) * 12 * t if landing else touch.side * (.35 * bounds.width() + t * (i + 2) * 4)
                        _, top, bottom = EDGES.get(living.character, WINGS)[self.level - 1]
                        y = anchor.y() if landing else bounds.top() + self.sprite_scale() * (top + bottom) / 2
                        at = QPointF(anchor.x() + dx, y - (i % 4 + 1) * 8 * math.sin(t * 2.8))
                        painter.drawLine(at - QPointF(2, 0), at + QPointF(2, 0))
                        painter.drawLine(at - QPointF(0, 3), at + QPointF(0, 3))
                    painter.restore()
        if awakening is not None or self.level >= 5 and particles and idle and not reacting and not self.sky and not special:
            bounds = QRectF()
            for _, rect, opacity in sprites:
                if opacity > .015:
                    bounds = bounds.united(rect)
            paint_head_orbit(painter, bounds, anchor, self.level, clock, intensity, awakening)
        gesture = self.action if reacting else "think"
        thinking = living.pose == "think" if living else self.thought.currentValue() > .02
        if awakening is None and (reacting or (thinking and self.thinking)) and gesture in {"think", "wave", "cheer"}:
            bounds = self.art_bounds(sprites)
            value = self.reaction.currentValue() if reacting else elapsed
            opacity = math.sin(math.pi * value) if reacting else self.thought.currentValue()
            self.paint_gesture(painter, bounds, gesture, value if not self.settings["low_power"] or reacting else 0., opacity)
        elif reacting:
            self.paint_reaction(painter, anchor, height, self.reaction.currentValue())
        if self.focus and not awakening and not (living and living.ambience.demo):
            self.paint_focus(painter, anchor, elapsed)

    def paint_focus(self, p, anchor, elapsed):
        c = self.focus
        p.save()
        color = QColor("#94ead7" if c.phase == "tea" else "#ffe2a2" if c.phase == "trophy" else "#cbb5ff")
        if c.paused:
            color = QColor("#c4c9db")
        width = min(178.,self.width()*.78)
        ring = QRectF(anchor.x()-width/2,anchor.y()-8,width,16)
        p.setPen(QPen(QColor(55,40,96,175),3))
        p.drawEllipse(ring)
        p.setPen(QPen(color,2))
        p.drawArc(ring,90*16,-round(5760*c.left/c.total))
        if c.phase == "trophy" and self.settings["particles"] and not self.settings["low_power"]:
            for i in range(12):
                t = (elapsed*.55+i*.21)%1
                p.setOpacity(math.sin(t*math.pi))
                x = anchor.x() + (-1 if i%2 else 1)*width*(.2+.22*t)
                y = anchor.y()-t*self.height()*.55
                p.drawLine(QPointF(x-3,y),QPointF(x+3,y))
                p.drawLine(QPointF(x,y-4),QPointF(x,y+4))
        p.setOpacity(1.)
        font = p.font()
        font.setPixelSize(12)
        font.setBold(True)
        p.setFont(font)
        box = QRectF(anchor.x()-57,self.height()-23,114,22)
        p.setBrush(QColor(25,21,52,244))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(box,11,11)
        p.setPen(color)
        p.drawText(box,Qt.AlignmentFlag.AlignCenter,c.caption)
        p.restore()

    def anchor(self):
        return QPointF(self.width() / 2, self.height() * (0.84 if self.sky else 0.865))

    def sprite_scale(self):
        return min(self.height() * (.81 if self.sky else .83) / self.registry.reference_height,
                   self.width() / self.registry.reference_width)

    def flight_art_top(self):
        # The open pose uses the standing baseline. Estimate its top before
        # lift-off so the whole trajectory ends at the visible art, not the panel.
        tallest_pivot = max(self.registry[level].pivot[1] for level in self.weights())
        return max(0., self.anchor().y() - tallest_pivot * self.sprite_scale())

    def set_trip(self, pose, reverse=False):
        if (pose, reverse) != (self.trip, self.reverse):
            self.last_trip, self.last_reverse = self.trip, self.reverse
            self.trip, self.reverse = pose, reverse
            self.trip_start = monotonic()

    def current_pose(self):
        if self._awakening is not None:
            return self._awakening.poses(), -self._awakening.sink
        if self.trip and self.companion:
            t = (monotonic()-self.trip_start)/.19
            if t < 1 and self.last_trip != self.trip:
                t = t*t*(3-2*t)
                return ((self.last_trip,1-t),(self.trip,t)),0.
            return ((self.trip, 1.),), 0.
        if self.reaction.state() == QAbstractAnimation.State.Running:
            progress = self.reaction.currentValue()
            if self.action == "jump":
                arc = min(1., max(0., (progress - .22) / .56))
                return frame_weights(_REACTIONS[self.action][1], progress, .09), .105 * 4 * arc * (1 - arc)
            lift = .062 * math.sin(math.pi * progress) ** 2 if self.action == "cheer" else 0.
            return frame_weights(_REACTIONS[self.action][1], progress, .10 if self.action in {"think", "wave", "cheer"} else .065), lift
        if self.companion:
            if (self.companion.pose == "think" and self.companion.old != "typing"
                    and self.thinking and self.thought.currentValue() >= .99):
                return (("think", 1.),), 0.
            return self.companion.frames(), self.companion.touch.lift
        thought = self.thought.currentValue()
        if thought >= .99:
            return (("think", 1.),), 0.
        if thought > .01:
            return ((None, 1 - thought), ("think", thought)), 0.
        return ((None, 1.0),), 0.0

    def sprite_frames(self, clock=0.0):
        pose, lift = self.current_pose()
        anchor = self.anchor()
        reacting = self.reaction.state() == QAbstractAnimation.State.Running or self._awakening is not None
        sway = math.sin(clock * 1.95) if not reacting else 0.0
        # A fixed amount of headroom lets the painted character move inside the viewport.
        scale = self.sprite_scale()
        for level, weight in self.weights().items():
            form = self.registry[level]
            factor = scale * (1 + (0.011 if level == 1 else 0.014) * sway)
            hover = (sway + 1) * self.height() * 0.007 if level >= 2 and not reacting else 0
            if self.companion and not reacting and self.companion.pose is None:
                hover += self.companion.ambience.beat * self.height() * .024
            for key, opacity in pose:
                if key in ALL_POSES and self.companion:
                    if key == "carry" and self.companion.touch.action == "carry" and self.settings["physics"]:
                        key = "lift"
                    custom = pose_frame(self.registry.companion_dir, level, key, form.pivot[1])
                    if custom:
                        frame, ratio = custom
                        size = ratio * factor
                        top = anchor.y() - frame.pivot[1] * size - hover - lift * self.height()
                        image = frame.image
                        if key in TRAVEL:
                            size = min(size, (self.width()-6)/image.width())
                            if key == "sit":
                                top = self.height()-frame.pivot[1]*size-2
                                image = swing_skirt(image, .16*math.sin(clock*3))
                            elif key == "lift":
                                image = swing_skirt(image, self.companion.touch.swing if not self.trip else .24*math.sin(clock*4))
                            elif key == "travel":
                                image = swing_skirt(image, .11*math.sin(clock*5))
                            left = anchor.x()-image.width()*size/2
                            if key == "peek":
                                left = -image.width()*size*(.11+.06*math.sin(clock*2.7))
                            if self.trip and (self.reverse if key == self.trip else self.last_reverse):
                                from PySide6.QtGui import QTransform
                                image = image.transformed(QTransform().scale(-1, 1))
                                left = self.width()-left-image.width()*size
                            yield image, QRectF(left,top,image.width()*size,image.height()*size),weight*opacity
                            continue
                        if key == "typing" and clock:
                            image = tapping(image, level, self.companion.phase, hands_for(self.registry.character, level))
                        elif key == "carry" and clock:
                            image = swing_skirt(image, self.companion.touch.swing)
                        elif key == "hobby" and form.motion and clock:
                            image = resting_wings(level, image, clock)
                        elif key in SPECIAL + ART and clock:
                            image = animate_activity(image, self.companion, key, level, clock)
                        rect = QRectF(anchor.x() - frame.pivot[0] * size, top,
                                      image.width() * size, image.height() * size)
                        yield image, rect, weight * opacity
                        continue
                frame = getattr(form, "poses", {}).get(key, form)
                # The boots move within airborne poses. Apply the arc at a
                # consistent standing height so the torso rises with the wings.
                baseline = form.pivot[1] if key in _AIRBORNE_POSES else frame.pivot[1]
                top = anchor.y() - baseline * factor - (lift * self.height()) - hover
                rect = QRectF(anchor.x() - frame.pivot[0] * factor, top, frame.image.width() * factor, frame.image.height() * factor)
                image = frame.image
                if key == "jump-ready" and frame is form and self.companion and self.companion.touch.action == "landing":
                    t = max(0., min(1., (self.companion.touch.age - .09) / .43))
                    image = cushion(image, math.sin(math.pi * t) ** 2)
                if self._awakening is not None and frame is not form and form.motion is not None:
                    image = posed_wings(level, image, key, self._awakening)
                    if key == "wings-open" and self._awakening.phase in ("ascending", "optimizing"):
                        image = airborne_art(level, image, self._awakening)
                elif key is None and not reacting and clock > 0 and getattr(form, "motion", None) is not None:
                    image = idle_art(level, image, clock)
                if key is None and not reacting and self.companion and clock:
                    image = expression(image, level, self.companion, clock)
                    if self.companion.touch.action in ("left", "right"):
                        image = flutter(image, level, self.companion.touch, EDGES.get(self.registry.character, WINGS))
                yield image, rect, weight * opacity

    def avatar_rect(self):
        return self.art_bounds(self.sprite_frames())

    def art_bounds(self, sprites):
        result = QRectF()
        for _, rect, opacity in sprites:
            if opacity > .015:
                result = result.united(rect)
        return result.intersected(QRectF(self.rect()))

    def paint_gesture(self, painter, art, action, time, opacity):
        if art.isEmpty():
            return
        radius = max(1.6, min(4.0, art.width() * .019))
        painter.setPen(Qt.PenStyle.NoPen)
        if action == "think":
            # An ellipsis drifts above the temple while the chin-rest pose holds.
            for index in range(3):
                phase = math.sin(time * 5 - index * .9)
                painter.setBrush(QColor(235, 219, 255, round(220 * opacity * (.68 + .29 * phase))))
                center = QPointF(art.left() + art.width() * .73 + index * radius * 2.6,
                                 max(radius + 2, art.top() + art.height() * .13) - 2. * phase)
                painter.drawEllipse(center, radius, radius)
        elif action == "wave":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(225, 201, 255, round(215 * opacity)), 1.6))
            for index in range(2):
                r = radius * (3 + index * 1.8)
                point = QPointF(art.left() + art.width() * .23, art.top() + art.height() * .30)
                painter.drawArc(QRectF(point.x()-r, point.y()-r, r*2, r*2),
                                round((90 + 25 * math.sin(time * 15)) * 16), 79 * 16)
        else:
            painter.setPen(QPen(QColor(241, 216, 255, round(235 * opacity)), 1.5))
            for index in range(7):
                angle = math.pi * (1 + index / 6)
                point = art.center() + QPointF(math.cos(angle) * art.width(), math.sin(angle) * art.height()) * (.30 + .26*time)
                painter.drawLine(point - QPointF(radius, 0), point + QPointF(radius, 0))
                painter.drawLine(point - QPointF(0, radius*1.4), point + QPointF(0, radius*1.4))

    def paint_reaction(self, painter, anchor, height, progress):
        heart = QPainterPath(QPointF(0, 8))
        heart.cubicTo(-3, 4, -10, 1, -9, -4)
        heart.cubicTo(-8, -10, -2, -10, 0, -5)
        heart.cubicTo(2, -10, 8, -10, 9, -4)
        heart.cubicTo(10, 1, 3, 4, 0, 8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(251, 123, 190, round(245 * (1 - progress))))
        for direction in (-1, 1):
            marker = heart.translated(anchor.x() + direction * (31 + 19 * progress), anchor.y() - height * .46 - 42 * progress)
            painter.drawPath(marker)

    @staticmethod
    def paint_frames(painter, sprites):
        for image, rect, opacity in sprites:
            painter.setOpacity(opacity)
            painter.drawPixmap(rect, image, QRectF(image.rect()))
        painter.setOpacity(1.0)

    def paint_stars(self, painter, width, height, clock):
        painter.setPen(Qt.PenStyle.NoPen)
        for x, y, size, phase in self.stars:
            painter.setBrush(QColor(188, 191, 255, round(43 + 42 * (1 + math.sin(clock * 0.85 + phase)))))
            painter.drawEllipse(QPointF(x * width, y * height), size, size)

    def paint_energy(self, painter, anchor, height, clock, burst, intensity):
        radii = min(self.width(), height) * (0.26 + burst * (0.13 if self.ascending else -0.07))
        rings = max(0, self.level - 4)
        if rings:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for ring in range(rings):
                pen = QPen(QColor(165, 140, 249, min(255, round((36 + burst * 55) * intensity))), 1.15)
                painter.setPen(pen)
                x_radius = radii * (1 + ring * .16)
                y_radius = radii * (.19 + .05 * ring)
                painter.drawArc(QRectF(anchor.x() - x_radius, anchor.y() - y_radius, 2 * x_radius, 2 * y_radius),
                                round((clock * (22 + 7 * ring) + ring * 117) % 360 * 16), 94 * 16)
        count = (5 if self.level < 5 else 9) + round(burst * 12)
        for i in range(count):
            phase = i * 2.39996
            angle = phase + clock * 0.38
            position = QPointF(anchor.x() + math.cos(angle) * radii * (0.74 + i % 3 * 0.14),
                               anchor.y() - height * .32 + math.sin(angle * 1.3 + phase) * height * .25)
            alpha = round(min(255, (35 + 82 * abs(math.sin(clock * 1.2 + phase)) + burst * 120) * intensity))
            painter.setPen(QPen(QColor(214, 197, 255, alpha), 1.1))
            size = 1.5 + i % 3 + 2.0 * burst
            painter.drawLine(position + QPointF(-size, 0), position + QPointF(size, 0))
            painter.drawLine(position + QPointF(0, -size), position + QPointF(0, size))
