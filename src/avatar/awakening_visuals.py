"""Paint the frost dragon's awakening in layers behind and around her artwork."""

from dataclasses import dataclass
from functools import lru_cache
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient, QTransform


_POSES = (None, "wings-fold", "wings-half", "wings-open")
# Inner seams hug the primary wing joints. The masks never cross the character's face or dress.
_WING_BANDS = ((.28, .25, .53), (.32, .10, .44), (.31, .07, .41),
               (.31, .015, .365), (.305, .015, .335), (.295, .006, .375))
# Hand-placed outer hair/cloth bands keep the face, torso, feet, and anchoring art fixed.
_HAIR = ((.25, .50, .75), (.26, .37, .58), (.265, .50, .69),
         (.285, .42, .69), (.280, .41, .69), (.285, .32, .65))
_HEM = ((.31, .77, .971), (.29, .67, .89), (.305, .73, .927),
        (.35, .76, .981), (.325, .72, .885), (.335, .69, .895))
_FLOATING_ORNAMENTS = {
    3: ((.18, .174, .019, .029),),
    5: ((.213, .175, .029, .047), (.79, .185, .027, .042)),
    6: ((.202, .101, .025, .032), (.842, .106, .025, .039)),
}
_SILVER = (242, 237, 255)
_LAVENDER = (178, 153, 246)
_INDIGO = (108, 91, 210)
_MIST = (209, 195, 237)
_random = random.Random(53719)
_MOTES = tuple((_random.random(), _random.random(), _random.uniform(.75, 1.35), _random.random()) for _ in range(34))


def ease(value, start=0., end=1.):
    t = max(0., min(1., (value - start) / (end - start)))
    return t * t * (3. - 2. * t)


def ink(rgb, alpha):
    return QColor(*rgb, round(255 * max(0., min(1., alpha))))


@dataclass(frozen=True)
class AwakeningFrame:
    phase: str
    progress: float
    time: float
    entered_at: float
    spread: float
    sink: float
    light: float
    rise: float
    pulse: float
    turn: float
    success: bool | None

    def poses(self):
        segment = min(2, int(self.spread))
        blend = ease(self.spread - segment, .38, .62)
        if blend == 0:
            return ((_POSES[segment], 1.),)
        if blend == 1:
            return ((_POSES[segment + 1], 1.),)
        return ((_POSES[segment], 1. - blend), (_POSES[segment + 1], blend))


def visual_frame(snapshot, previous=None, return_origin=None):
    if snapshot is None:
        return None, None
    phase = getattr(snapshot.phase, "value", snapshot.phase)
    if phase == "idle":
        return None, None
    if phase != "returning":
        return_origin = None
    p = max(0., min(1., snapshot.progress))
    entered_at = previous.entered_at if previous is not None and previous.phase == phase else snapshot.time
    energy = getattr(snapshot, "energy", None)
    power = max(0., min(1., energy)) if energy is not None else p
    pulse = rise = sink = 0.
    orbital_speed = 72.
    if phase == "charging":
        spread, light = ease(p, .04, .64), ease(p, .025, .94) * .60
        sink = .024 * ease(p, .04, .78)
        orbital_speed = 19. + 213. * p ** 1.7
    elif phase == "awakening":
        # The joints open first. The outer membranes/feathers catch up at the end of this phase.
        spread = 1. + ease(p, .08, .48) + ease(p, .49, .98)
        sink = .024 * (1. - ease(p, .025, .72))
        light = .60 + .32 * ease(p)
        pulse = .28 * math.sin(math.pi * p)
        orbital_speed = 232. - 104. * ease(p)
    elif phase == "ascending":
        spread, light = 3., .92 + .08 * ease(p)
        rise = ease(p, .035, .52)
        orbital_speed = 128. - 48. * ease(p)
    elif phase == "optimizing":
        settling = 1. - ease(snapshot.time - entered_at, 0., .42)
        spread, light, rise = 3., .82 + .18 * settling, .34 + .66 * settling
    elif phase == "completed":
        spread, light, rise = 3., .82 - .16 * ease(p), .34 * (1. - ease(p))
        pulse = math.sin(math.pi * ease(p, 0., .72)) if snapshot.success else .13 * (1. - ease(p))
    elif phase == "returning":
        if return_origin is None:
            return_origin = (previous.spread, previous.sink, previous.light, previous.rise) if previous is not None else (
                3. if snapshot.success is not None else power, .024 * power if snapshot.success is None else 0., power, 0.)
        start_spread, start_sink, start_light, start_rise = return_origin
        spread = start_spread * (1. - ease(p, .04, .88))
        sink = start_sink * (1. - ease(p, 0., .74))
        light = start_light * (1. - ease(p, .04, 1.))
        rise = start_rise * (1. - ease(p, 0., .66))
        orbital_speed = 72. - 53. * ease(p)
    else:
        return None, None
    turn = 0.
    if previous is not None:
        turn = (previous.turn + orbital_speed * max(0., snapshot.time - previous.time)) % 360.
    return AwakeningFrame(phase, p, snapshot.time, entered_at, spread, sink, light, rise, pulse, turn, snapshot.success), return_origin


@lru_cache(maxsize=24)
def _wing_layers(image, level):
    width, height = image.width(), image.height()
    seam, top, bottom = _WING_BANDS[level - 1]
    body = image.copy()
    wings = []
    for side in (-1, 1):
        root = width * (seam if side == -1 else 1. - seam)
        edge = 0 if side == -1 else width
        local = QPixmap(image.size())
        local.fill(Qt.GlobalColor.transparent)
        painter = QPainter(local)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        band = QPainterPath()
        band.moveTo(edge, height * top)
        band.lineTo(root, height * (top + .045))
        band.lineTo(root, height * (bottom - .03))
        band.lineTo(edge, height * bottom)
        band.closeSubpath()
        fade = QLinearGradient(root + side * width * .075, 0., root, 0.)
        fade.setColorAt(0., Qt.GlobalColor.white)
        fade.setColorAt(1., Qt.GlobalColor.transparent)
        painter.fillPath(band, fade)
        painter.end()
        mask = local.copy()
        painter = QPainter(local)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.drawPixmap(0, 0, image)
        painter.end()

        # Subtract exactly the premultiplied wing layer, including its feathered joint.
        painter = QPainter(body)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        painter.drawPixmap(0, 0, mask)
        painter.end()
        wings.append((side, root, abs(root - edge), local))
    return body, wings


@lru_cache(maxsize=32)
def _flex_image(image, level, step, unfolding):
    body, wings = _wing_layers(image, level)
    result = body.copy()
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    flex = step / 20.
    for side, root, span, wing in wings:
        squash = 1. - flex * .24
        dip = side * flex * image.height() * (.16 if unfolding else .09) / span
        painter.setTransform(QTransform(squash, dip, 0., 1., root * (1. - squash), -dip * root))
        painter.drawPixmap(0, 0, wing)
    painter.end()
    return result


def resting_wings(level, image, clock):
    return _flex_image(image, level, round(3 + 3 * math.cos(2.4 * clock)), True)


def posed_wings(level, image, key, frame):
    if key == "wings-half":
        flex = .62 * (1. - ease(frame.spread, 1.22, 2.02))
    elif key == "wings-open":
        flex = .83 * (1. - ease(frame.spread, 2.29, 3.))
    else:
        return image
    step = round(20. * flex)
    return _flex_image(image, level, step, key == "wings-open") if step else image


def _detail_layer(image, body, rectangle, brush, vertical_fade=None):
    rect = rectangle.toAlignedRect().intersected(image.rect())
    if rect.isEmpty():
        return None
    mask = QPixmap(rect.size())
    mask.fill(Qt.GlobalColor.transparent)
    painter = QPainter(mask)
    painter.translate(-rect.left(), -rect.top())
    painter.fillRect(rectangle, brush)
    if vertical_fade is not None:
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        painter.fillRect(rectangle, vertical_fade)
    painter.end()

    detail = mask.copy()
    painter = QPainter(detail)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.drawPixmap(-rect.left(), -rect.top(), image)
    painter.end()
    painter = QPainter(body)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
    painter.drawPixmap(rect.topLeft(), mask)
    painter.end()
    return rect.topLeft(), detail


@lru_cache(maxsize=12)
def _detail_layers(image, level, airborne):
    width, height = image.width(), image.height()
    body = image.copy()
    layers = []
    wing_seam, wing_top, wing_bottom = _WING_BANDS[level - 1]
    hair_seam, hair_top, hair_bottom = _HAIR[level - 1]
    fabric = [("hair", (hair_seam, max(hair_top, wing_bottom + .012) if airborne else hair_top, hair_bottom)),
              ("hem", _HEM[level - 1])]
    if airborne:
        fabric.insert(0, ("wing", (wing_seam - .026, wing_top, wing_bottom)))
    for role, (seam, top, bottom) in fabric:
        for side in (-1, 1):
            root = width * (seam if side == -1 else 1. - seam)
            edge = 0. if side == -1 else float(width)
            upper, lower = height * top, height * bottom
            bounds = QRectF(min(root, edge), upper, abs(root - edge), lower - upper)
            seam_fade = QLinearGradient(root + side * width * .098, 0., root, 0.)
            seam_fade.setColorAt(0., Qt.GlobalColor.white)
            seam_fade.setColorAt(1., Qt.GlobalColor.transparent)
            vertical = QLinearGradient(0., upper, 0., lower)
            for stop, color in ((0., Qt.GlobalColor.transparent), (.20, Qt.GlobalColor.white),
                                (.77, Qt.GlobalColor.white), (1., Qt.GlobalColor.transparent)):
                vertical.setColorAt(stop, color)
            piece = _detail_layer(image, body, bounds, seam_fade, vertical)
            if piece:
                layers.append((role, side, root, *piece))
    if not airborne:
        for x, y, w, h in _FLOATING_ORNAMENTS.get(level, ()):
            center = QPointF(width * x, height * y)
            wide, tall = width * w, height * h
            radial = QRadialGradient(QPointF(), 1.)
            radial.setColorAt(0., Qt.GlobalColor.white)
            radial.setColorAt(.57, Qt.GlobalColor.white)
            radial.setColorAt(1., Qt.GlobalColor.transparent)
            brush = QBrush(radial)
            brush.setTransform(QTransform().translate(center.x(), center.y()).scale(wide, tall))
            bounds = QRectF(center.x() - wide, center.y() - tall, 2. * wide, 2. * tall)
            piece = _detail_layer(image, body, bounds, brush)
            if piece:
                layers.append(("jewel", -1 if x < .5 else 1, center.x(), *piece))
    return body, layers


@lru_cache(maxsize=16)
def _animate_details(image, level, tick, airborne, drift):
    body, layers = _detail_layers(image, level, airborne)
    clock = tick / 23.
    height = image.height()
    art = body.copy()
    painter = QPainter(art)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    for role, side, root, point, fragment in layers:
        if role == "jewel":
            swing = clock * 2.05 + side * .81
            painter.setTransform(QTransform.fromTranslate(math.cos(swing) * .004 * height, math.sin(swing) * .007 * height))
        else:
            if role == "hair":
                wave = math.sin(clock * 2.32 + side * .88)
                lift = (.0085 * wave + .016 * drift) * height
            elif role == "hem":
                wave = math.sin(clock * 1.76 - side * 1.04 + 1.)
                lift = (.0068 * wave + .021 * drift) * height
            else:
                wave = math.sin(clock * 3.15 + side * .75)
                lift = (.0054 * wave + .006 * drift) * height
            squash = 1. - (.004 + .003 * wave)
            shear = side * lift / max(1., min(root, image.width() - root))
            painter.setTransform(QTransform(squash, shear, 0., 1., root * (1. - squash), -shear * root))
        painter.drawPixmap(point, fragment)
    painter.end()
    return art


def idle_art(level, image, clock):
    return _animate_details(image, level, round(clock * 23.), False, 0.)


def airborne_art(level, image, frame):
    return _animate_details(image, level, round(frame.time * 23.), True, round(frame.rise * 12.) / 12.)


def _ellipse(anchor, radius, depth, offset=0.):
    return QRectF(anchor.x() - radius, anchor.y() + offset - depth, 2. * radius, 2. * depth)


def _spark(painter, center, radius, color):
    x, y = center.x(), center.y()
    path = QPainterPath(QPointF(x, y - radius * 1.65))
    path.quadTo(x + radius * .12, y - radius * .12, x + radius, y)
    path.quadTo(x + radius * .12, y + radius * .12, x, y + radius * 1.65)
    path.quadTo(x - radius * .12, y + radius * .12, x - radius, y)
    path.quadTo(x - radius * .12, y - radius * .12, x, y - radius * 1.65)
    painter.fillPath(path, color)


def _arc(painter, ellipse, start, length, rgb, alpha, width):
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(ink(rgb, alpha), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawArc(ellipse, round(start * 16), round(length * 16))


def paint_awakening(painter, anchor, width, height, frame, intensity, *, foreground, detail):
    if frame.light <= 0.002 or intensity <= 0.:
        return
    unit = min(width, height)
    strength = (.52 + .48 * intensity) * frame.light
    tone = _MIST if frame.success is False else _LAVENDER
    radius = unit * (.23 + .090 * frame.light + .038 * frame.pulse)
    depth = radius * .192
    # The conjured circle sits just below the boots, inside the overlay bounds.
    center = QPointF(anchor.x(), min(height - depth - 4., anchor.y() + height * (.019 + .014 * frame.rise)))
    ring = _ellipse(center, radius, depth)
    clock = frame.time
    painter.save()
    if not foreground:
        halo_center = QPointF(center.x(), center.y() - depth * .16)
        halo = QRadialGradient(halo_center, radius * 1.27)
        halo.setColorAt(0., ink(tone, .23 * strength + .095 * frame.pulse))
        halo.setColorAt(.64, ink(_INDIGO, .12 * strength))
        halo.setColorAt(1., ink(_INDIGO, 0.))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(halo_center, radius * 1.27, depth * 3.25)
        if frame.rise > .006:
            _paint_trail(painter, center, width, height, frame, tone, strength, detail)
        distance = ease(frame.light, .22, .94)
        orbit = _ellipse(center, radius * (1.04 + .16 * distance), depth * 1.36, -depth * .42)
        _arc(painter, orbit, clock * 27. + 27., 129., tone, strength * .19, .85)
        _arc(painter, orbit, clock * 27. + 217., 57., _SILVER, strength * .38, 1.05)
        _arc(painter, ring, 180., -180., _INDIGO, strength * .35, 2.6)
        _arc(painter, ring, 180., -180., tone, strength * .25, 4.)
        _arc(painter, ring, 180., -180., _SILVER, strength * .60, 1.05)
    else:
        _arc(painter, ring, 180., 180., tone, strength * .26, 4.)
        _arc(painter, ring, 180., 180., _INDIGO, strength * .53, 2.6)
        _arc(painter, ring, 180., 180., _SILVER, strength * .77, 1.18)
        inner = _ellipse(center, radius * .81, depth * .73, depth * .12)
        _arc(painter, inner, clock * 34., 168., tone, strength * .45, .8)
        for n in range(7):
            theta = math.pi * n / 6.
            point = center + QPointF(math.cos(theta) * radius, math.sin(theta) * depth)
            _spark(painter, point, .75 if n % 2 else 1.5, ink(_SILVER, strength * (.82 if n % 2 == 0 else .48)))
        if frame.pulse > .018:
            halo = _ellipse(center, radius * (1.05 + .34 * frame.progress), depth * (1.13 + .70 * frame.progress))
            _arc(painter, halo, 0., 360., _SILVER, .60 * frame.pulse * strength, .9)
    if detail is not None:
        _paint_motes(painter, center, radius, height, frame, tone, strength, foreground, detail)
    painter.restore()


def _paint_trail(painter, center, width, height, frame, tone, strength, detail):
    bottom = height - 1.
    top = center.y() - height * (.29 + .09 * frame.rise)
    alpha = strength * frame.rise
    breadth = min(width, height) * (.087 + .03 * frame.rise)
    plume = QRadialGradient(QPointF(), 1.)
    plume.setColorAt(0., ink(_SILVER, .36 * alpha))
    plume.setColorAt(.43, ink(tone, .13 * alpha))
    plume.setColorAt(1., ink(_INDIGO, 0.))
    softness = QBrush(plume)
    softness.setTransform(QTransform().translate(center.x(), bottom - height * .14).scale(breadth * 1.24, height * .19))
    path = QPainterPath(QPointF(center.x(), top))
    path.cubicTo(center.x() - breadth * .55, top + height * .115, center.x() - breadth, bottom - 10., center.x(), bottom)
    path.cubicTo(center.x() + breadth, bottom - 10., center.x() + breadth * .55, top + height * .115, center.x(), top)
    painter.fillPath(path, softness)
    if detail:
        for i, (orbit, seed, speed, delay) in enumerate(_MOTES[:12]):
            t = (frame.time * (.90 + speed * .65) + seed) % 1.
            y = top + (bottom - top) * t
            x = center.x() + (orbit - .5) * breadth * (.5 + t)
            glow = QLinearGradient(x, y, x, y + 4. + delay * 14.)
            glow.setColorAt(0., ink(_SILVER, .78 * alpha * math.sin(math.pi * t)))
            glow.setColorAt(1., ink(tone, 0.))
            painter.setPen(QPen(glow, .62 + (i % 4) * .22))
            painter.drawLine(QPointF(x, y), QPointF(x, min(y + 18., bottom)))


def _paint_motes(painter, center, radius, height, frame, tone, strength, foreground, detail):
    count = 28 if detail else 8
    travel = .27 + .31 * frame.light
    for i, (phase, offset, speed, delay) in enumerate(_MOTES[:count]):
        fraction = (frame.time * (.20 + speed * .21) + phase) % 1.
        angle = (offset + frame.time * (.12 + .055 * speed)) * math.tau
        if (math.sin(angle) >= 0) != foreground:
            continue
        span = radius * (1.28 - .26 * fraction + .52 * (delay - .5))
        x = center.x() + math.cos(angle) * span
        y = center.y() - height * travel * fraction + math.sin(angle) * radius * .17
        alpha = math.sin(math.pi * fraction) * strength * (.39 + .41 * delay)
        size = (.95 + 1.26 * delay) * (1. + .28 * frame.pulse)
        color = ink(_SILVER if i % 3 else tone, alpha)
        point = QPointF(x, y)
        if i % 5 == 0:
            _spark(painter, point, size, color)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(point, size * .52, size * .52)


def paint_idle(painter, anchor, width, height, clock, intensity):
    """A few restrained motes gather near the character even at early levels."""
    unit = min(width, height)
    for i in range(3):
        phase = (clock * .19 + .33 * i) % 1.
        side = -1. if i % 2 else 1.
        x = anchor.x() + side * unit * (.10 + .063 * math.sin(phase * math.pi))
        y = anchor.y() - unit * (.105 + .22 * phase)
        color = ink(_SILVER, .42 * intensity * math.sin(phase * math.pi))
        _spark(painter, QPointF(x, y), .66 + i * .19, color)


def paint_head_orbit(painter, bounds, anchor, level, clock, intensity, frame=None):
    if bounds.isEmpty() or intensity <= 0.:
        return
    if frame is None:
        opacity, angle = .45 * intensity, clock * 19.
    else:
        opacity, angle = (.42 + .58 * intensity) * frame.light, frame.turn
    if opacity <= .015:
        return
    baked = level >= 5
    radius = bounds.width() * (.274 if baked else .22)
    depth = max(1.1, radius * .19)
    y = bounds.top() + bounds.height() * (.071 if baked else -.024)
    center = QPointF(anchor.x(), max(depth + 3., y))
    ellipse = _ellipse(center, radius, depth)
    tip = math.radians(angle)
    star = center + QPointF(radius * math.cos(tip), -depth * math.sin(tip))
    painter.save()
    _arc(painter, ellipse, angle - 91., 89., _INDIGO, opacity * .47, 2.)
    _arc(painter, ellipse, angle - 57., 58., _SILVER, opacity * .76, .81)
    _spark(painter, star, .93 + .65 * opacity, ink(_SILVER, opacity))
    painter.restore()
