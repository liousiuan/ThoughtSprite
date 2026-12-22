"""Sprite atlas positioning and local animation in each character's art coordinates."""
import json
import math
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from src.avatar.characters import Frame
from src.avatar.touch import WINGS
from src.avatar.personality import FACES, SPECIAL
from src.avatar.ambience import ART

# Left and right eye centres, half width, half height, hair radius.
EYES = {
    1: (89, 138, 150, 135, 17, 8, 73),
    2: (115, 124, 163, 121, 13, 6, 60),
    3: (126, 109, 167, 107, 11, 6, 51),
    4: (164, 87, 196, 84, 8.5, 4.7, 40),
    5: (215, 151, 243, 149, 7, 4, 36),
    6: (265, 161, 293, 159, 7.5, 4, 37),
}
# Atlas split, standing baseline, sleep top/base, stretch base, fingertips.
LAYOUT = {
    1: (593, 569, 624, 1170, 1195, 283, 375, 361),
    2: (604, 580, 685, 1177, 1207, 266, 367, 321),
    3: (598, 573, 682, 1180, 1235, 297, 360, 292),
    4: (570, 556, 643, 1131, 1188, 295, 348, 243),
    5: (607, 577, 663, 1184, 1221, 283, 343, 256),
    6: (622, 594, 671, 1205, 1239, 293, 335, 280),
}
TOUCH = ("pout", "carry", "heart")
POSES = ("typing", "read", "sleep", "stretch") + TOUCH
# Row bounds, horizontal anchors, and hem baselines per atlas column.
TOUCH_ROWS = {
    1: (0, 446, (285, 775, 1253), (435, 434, 435)),
    2: (446, 1024, (285, 775, 1253), (996, 981, 996)),
    3: (0, 443, (292, 770, 1246), (433, 427, 433)),
    4: (443, 1024, (292, 770, 1246), (999, 975, 999)),
    5: (0, 485, (263, 769, 1274), (471, 473, 471)),
    6: (485, 1024, (263, 769, 1274), (1001, 994, 1001)),
}


@lru_cache(maxsize=3)
def atlas(path):
    return QPixmap(str(path))


@lru_cache(maxsize=8)
def layout(directory, filename="layout.json"):
    return json.loads((directory / filename).read_text(encoding="utf-8"))


def eyes(character, level):
    return FACES[character][level-1] if character in FACES else EYES[level]


@lru_cache(maxsize=10)
def pose_frame(path, level, key, height):
    if key in ART or path.parent.parent.name in FACES:
        directory = path.parent
        filename = "environment.json" if key in ART else "layout.json"
        try:
            x, y, w, h, cx, feet, extent, width = layout(directory, filename)[str(level)][key]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        source = f"environment-{1 if level <= 3 else 4}.png" if key in ART else f"life-{level}.png"
        sheet = atlas(directory / source)
        if sheet.isNull() or not sheet.hasAlphaChannel() or x+w > sheet.width() or y+h > sheet.height():
            return None
        image = sheet.copy(x, y, w, h)
        scale = height * (.79 if key == "sleep" else 1.) / extent
        return Frame(image, (cx, feet)), min(scale, 583 / width)
    if key in SPECIAL:
        first = 1 if level <= 3 else 4
        sheet = atlas(path.with_name(f"star-{first}.png"))
        if sheet.width() != 1536 or sheet.height() != 1024 or not sheet.hasAlphaChannel():
            return None
        split = 497 if first == 1 else 486
        top, bottom = (split, 1024) if key == "hobby" else (0, split)
        center = (286, 767, 1245, 267, 758, 1273)[level-1]
        x = 512 * (level - first)
        feet = (1002 if top else 481) - top
        extent = (425, 471, 478, 445, 465, 478)[level-1] + (18 if top and first == 4 else 0)
        return Frame(sheet.copy(x, top, 512, bottom-top), (center-x, feet)), height / extent
    if key in TOUCH:
        sheet = atlas(path.with_name(f"touch-{level if level % 2 else level - 1}.png"))
        if sheet.width() != 1536 or sheet.height() != 1024 or not sheet.hasAlphaChannel():
            return None
        col = TOUCH.index(key)
        y, end, centers, feet = TOUCH_ROWS[level]
        pivot = feet[col] - y
        x = col * 512
        frame = Frame(sheet.copy(x, y, 512, end - y), (centers[col] - x, pivot))
        return frame, height / pivot
    sheet = atlas(path)
    if sheet.size().width() != 1254 or sheet.height() != 1254:
        return None
    cut, base, top, bottom, reach, *_ = LAYOUT[level]
    x = 627 if key in ("read", "stretch") else 0
    y = top if key == "sleep" else cut if key == "stretch" else 0
    end = cut if y == 0 else 1254
    pivot = (bottom if key == "sleep" else reach if key == "stretch" else base) - y
    scale = height / base
    if key == "sleep":
        scale *= .78
    if key == "stretch":
        scale = min(scale, height * 1.045 / pivot)
    return Frame(sheet.copy(x, y, 627, end - y), (313, pivot)), scale


def swing_skirt(image, swing):
    art = image.copy()
    p = QPainter(art)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    hip = round(image.height() * .51)
    for y in range(hip, image.height(), 4):
        offset = 42 * swing * ((y - hip) / (image.height() - hip)) ** 1.6
        p.drawPixmap(QRectF(offset, y, image.width(), 4), image, QRectF(0, y, image.width(), 4))
    p.end()
    return art


def flutter(image, level, touch, bands=WINGS):
    root, top, bottom = bands[level - 1]
    top = max(16, top)
    art = image.copy()
    p = QPainter(art)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    strength = math.sin(touch.age * 22) * math.exp(-3.8 * touch.age)
    center = (top + bottom) / 2
    for i in range(0, root, 3):
        x = i if touch.side < 0 else image.width() - i - 3
        dy = strength * (root - i) * .22
        for a, b, start, end in ((top - 16, center, top - 16, center + dy),
                                 (center, bottom + 16, center + dy, bottom + 16)):
            p.drawPixmap(QRectF(x, start, 3, end - start), image, QRectF(x, a, 3, b - a))
    p.end()
    return art


def tapping(image, level, phase, hands=None):
    # Warp only the two wrist patches. Displacement vanishes at their boundaries.
    left, right, y = hands or LAYOUT[level][-3:]
    art = image.copy()
    p = QPainter(art)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    half = min(32, (right - left) // 2)
    for sign, x in ((1, left), (-1, right)):
        amount = math.sin(phase) * sign
        for offset in range(-half, half, 3):
            shift = amount * 6 * math.cos(math.pi * offset / (2 * half)) ** 2
            for a, b, start, finish in ((-53, -11, -53, -11 + shift), (-11, 11, -11 + shift, 11)):
                p.drawPixmap(QRectF(x + offset, y + start, 3, finish - start),
                             image, QRectF(x + offset, y + a, 3, b - a))
        if amount > 0:
            p.setPen(Qt.PenStyle.NoPen)
            for r, alpha in ((17, 55), (9, 135), (4, 250)):
                p.setBrush(QColor(225, 251, 255, int(alpha * amount)))
                p.drawEllipse(QPointF(x, y + 5), r, r * .65)
    p.end()
    return art


def expression(image, level, state, time):
    lx, ly, rx, ry, w, h, radius = eyes(state.character, level)
    art = image.copy()
    p = QPainter(art)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    gx, gy = state.gaze
    for x, y, color in ((lx, ly, state.profile.iris[0]), (rx, ry, state.profile.iris[1])):
        p.save()
        p.translate(x, y)
        p.rotate(-6 if x == lx else 4)
        p.scale(w, h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffe5e9"))
        p.drawEllipse(QRectF(-1.12, -1.26, 2.24, 2.52))
        up = -.9 + state.lid * (1.36 - state.joy * .96)
        down = 1.1 - state.lid * (.64 + state.joy * .96)
        eye = QPainterPath(QPointF(-1, 0))
        eye.cubicTo(-.78, up * 1.3, .78, up * 1.3, 1, 0)
        rim = QPainterPath(eye)
        eye.cubicTo(.78, down * 1.3, -.78, down * 1.3, -1, 0)
        p.save()
        p.setClipPath(eye)
        p.fillPath(eye, QColor("#fffaff"))
        iris = QLinearGradient(0, -1, 0, 1)
        iris.setColorAt(0, QColor(color).darker(220))
        iris.setColorAt(.52, QColor(color))
        iris.setColorAt(1, QColor(color).lighter(165))
        p.translate(.43 * gx, .39 * gy)
        p.setBrush(iris)
        p.drawEllipse(QRectF(-.57, -1.04, 1.14, 2.08))
        p.setBrush(QColor("#45265f"))
        p.drawEllipse(QRectF(-.23, -.59, .46, 1.12))
        p.setBrush(Qt.GlobalColor.white)
        p.drawEllipse(QRectF(-.4, -.53, .29, .45))
        p.drawEllipse(QRectF(.22, .26, .16, .23))
        p.restore()
        p.strokePath(rim, QPen(QColor("#512a4a"), .22))
        p.restore()
    if state.joy > .03:
        p.setOpacity(state.joy)
        if level > 1 and state.character == "chatgpt":
            mouth = QPointF((lx + rx) / 2, ly + h * 2.87)
            p.setBrush(QColor("#ffe5e9"))
            p.drawEllipse(mouth, .52 * w, .75 * h)
            smile = QPainterPath(mouth + QPointF(-.39 * w, -.2 * h))
            smile.quadTo(mouth + QPointF(0, .58 * h), mouth + QPointF(.39 * w, -.2 * h))
            p.strokePath(smile, QPen(QColor("#a14b69"), .22 * h))
        p.setBrush(QColor(255, 121, 157, 95))
        for x in (lx - .6 * w, rx + .6 * w):
            p.drawEllipse(QPointF(x, ly + 1.5 * h), .62 * w, .49 * h)
    p.end()
    # Shear the fringe and face locally, tapering to zero at the neck and crown.
    # This keeps the gaze legible even at small desktop sizes.
    offset = radius * (.105 * gx * (1 - state.joy) + .05 * state.joy * math.sin(time * 6))
    nod = radius * (.055 * gy + .09 * state.joy)
    if abs(offset) + abs(nod) > .3:
        cx = (lx + rx) / 2
        left, span = max(0, int(cx - radius * 1.47)), int(radius * 2.94)
        top, bottom = max(0, int(ly - 1.49 * radius)), int(ly + .56 * radius)
        patch = art.copy(left, top, span, bottom - top)
        p = QPainter(art)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for row in range(top, bottom, 3):
            rows = min(3, bottom - row)
            t = (row - top) / (bottom - top)
            weight = math.sin(t * math.pi) ** 1.5
            # Hold the side locks in place, move the central features.
            pivot = span / 2 + weight * offset
            sy = row - top - weight * nod
            for x, extent, sx in ((left, pivot, 0), (left + pivot, span - pivot, span / 2)):
                p.drawPixmap(QRectF(x, row, extent, rows), patch, QRectF(sx, sy, span / 2, rows))
        p.end()
    return art


HANDS = {
    "claude": ((170,239,237),(183,258,214),(187,234,178),(192,238,170),(181,234,173),(175,234,181)),
    "grok": ((180,265,264),(197,245,222),(198,260,216),(188,245,186),(193,255,195),(183,243,175)),
    "deepseek": ((182,257,270),(180,243,235),(181,236,213),(185,239,192),(194,248,182),(196,238,186)),
    "gemini": ((184,263,254),(198,254,227),(178,252,205),(197,260,178),(186,245,168),(193,251,171)),
}


def hands_for(character, level):
    return HANDS[character][level-1] if character in HANDS else None


def cushion(image, amount):
    """Bend at the knees, keeping boots stationary as the torso settles."""
    art = QPixmap(image.size())
    art.fill(Qt.GlobalColor.transparent)
    p = QPainter(art)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    h, w = image.height(), image.width()
    hips, feet = h * .59, h * .91
    dy = amount * h * .058
    for start, end, top, bottom in ((0, hips, dy, hips + dy), (hips, feet, hips + dy, feet), (feet,h,feet,h)):
        p.drawPixmap(QRectF(0,top,w,bottom-top), image, QRectF(0,start,w,end-start))
    p.end()
    return art


def animate_activity(image, actor, key, level, clock):
    """Local motion around a prop or wrist. The edges of the patch stay fixed."""
    hobby = key == "hobby"
    t = clock * actor.profile.pace
    if key == "fan":
        cx, cy, radius = .31, .31, .175
        delta = 11 * math.sin(9*t)
    elif key == "battery":
        cx, cy, radius = .46, .47, .16
        delta = 4 * math.sin(2*t)
    elif key == "night":
        cx, cy, radius = .43, .28, .105
        delta = 4 * math.sin(5*t)
    elif actor.character == "claude":
        # Quill strokes and a slower lift of the teacup.
        cx, cy, radius = (.405, .41, .13) if hobby else (.46, .37, .09)
        delta = 4 * math.sin(7*t) if hobby else -6 * (.5 + .5*math.sin(2.1*t))
    elif actor.character == "deepseek":
        cx, cy, radius = (.4, .39, .1) if hobby else (.44, .5, .18)
        delta = 4 * math.sin(3*t) if hobby else 7 * math.sin(2.25*t)
    elif actor.character == "grok":
        cx, cy, radius = (.31, .235, .16) if hobby else (.36, .34, .105)
        delta = 6 * math.sin(3.2*t) if hobby else 4 * math.sin(5*t)
    elif actor.character == "gemini":
        cx, cy, radius = (.5, .47, .14) if hobby else (.74, .225, .17)
        delta = 5 * math.sin(2.7*t) if hobby else 8 * math.sin(3.5*t)
    else:
        cx, cy, radius = .5, (.63, .53, .46, .37, .38, .38)[level-1], .105
        delta = 5 * math.sin(2*t)
    if actor.character != "chatgpt" or key in ART:
        cy += (.13, .095, .055, 0, 0, 0)[level - 1]
    cx, cy = round(cx * image.width()), round(cy * image.height())
    r = int(min(image.width(), image.height()) * radius)
    art = image.copy()
    p = QPainter(art)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    for dx in range(-r, r, 3):
        shift = delta * math.cos(math.pi * dx / (2*r)) ** 2
        x = cx + dx
        p.drawPixmap(QRectF(x,cy-r,3,r+shift), image, QRectF(x,cy-r,3,r))
        p.drawPixmap(QRectF(x,cy+shift,3,r-shift), image, QRectF(x,cy,3,r))
    p.end()
    return art


def activity_fx(p, rect, state, time):
    """Use different motion paths for steam, bubbles, sparks and orbiting stars."""
    if rect.isEmpty():
        return
    hobby = state.pose == "hobby"
    pace = state.profile.pace
    center = QPointF(rect.center().x(), rect.top() + rect.height() * .41)
    width = min(rect.width(), rect.height())
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(6):
        t = (time * .39 * pace + i / 6) % 1
        angle = math.tau * t
        p.setOpacity(state.mix * math.sin(t * math.pi) * .86)
        color = QColor(state.profile.accent)
        p.setPen(QPen(color, 1.3))
        if state.character == "deepseek":
            side = -1 if hobby or i % 2 else 1
            pt = center + QPointF(width * side * (.22 + .14 * t) + math.sin(angle)*6, ( .2 - .6*t)*width)
            p.drawEllipse(pt, 2+t*5, 2+t*5)
            p.setPen(QPen(QColor("#ffffff"), 1.6))
            p.drawPoint(pt - QPointF(1+t, 1+t))
            continue
        if state.character == "claude" and not hobby:
            x = width * (.06 + .018 * math.cos(angle * 2))
            pt = center + QPointF(x, width * (.05 - .2*t))
            p.setPen(QPen(QColor("#ffefde"), 1.7))
            p.drawLine(pt, pt + QPointF(math.cos(angle) * 2, -3))
            continue
        if state.character == "chatgpt":
            radius = (.18 + t * .32) if hobby else (.46 - t * .41)
            pt = center + QPointF(width * radius * math.cos(angle), width * radius * math.sin(angle)*.65)
        elif state.character == "gemini" and hobby:
            pt = center + QPointF(width * .21 * math.cos(angle), width * (.055 + .095 * math.sin(angle)))
        elif state.character == "gemini":
            pt = center + QPointF(width * (.5 - .39*t), -width * (.32 - .14*t))
        else:
            side = -1 if i % 2 else 1
            pt = center + QPointF(width * side * (.16 + t * .18), width * (.15 - t * .43))
        r = 1.6 + 1.4 * math.sin(math.pi*t)
        p.drawLine(pt - QPointF(r,0), pt + QPointF(r,0))
        p.drawLine(pt - QPointF(0,r*1.5), pt + QPointF(0,r*1.5))
    p.restore()


def accents(p, rect, state, time, particles=True):
    p.save()
    if state.pose in SPECIAL and particles:
        activity_fx(p, rect, state, time)
    sleeping = state.pose == "sleep"
    heart = state.touch.action == "heart"
    if sleeping or heart or (state.pose is None and state.joy > .03):
        p.setPen(QPen(QColor("#563980"), 1.5))
        for i in range(3):
            t = (time * (.42 if sleeping else .86) + i / 3) % 1
            p.setOpacity(math.sin(math.pi * t) * (state.mix if sleeping or heart else state.joy))
            x = rect.center().x() + rect.width() * (.16 * (i - 1) if heart else .23) + math.sin(t * 6) * 5
            y = max(14., rect.top() + rect.height() * .23 - 44 * t)
            p.save()
            p.translate(x, y)
            p.scale(.68 + t * .52, .68 + t * .52)
            path = QPainterPath()
            if sleeping:
                path.moveTo(-4, -6)
                path.lineTo(4, -6)
                path.lineTo(-4, 4)
                path.lineTo(4, 4)
                p.strokePath(path, QPen(QColor("#534181"), 4))
                p.strokePath(path, QPen(QColor("#f6efff"), 2))
            else:
                path.moveTo(0, 6)
                path.cubicTo(-15, -3, -5, -10, 0, -5)
                path.cubicTo(5, -10, 15, -3, 0, 6)
                p.setBrush(QColor("#ff9aba"))
                p.setPen(QPen(QColor("#fff0fa"), 1))
                p.drawPath(path)
            p.restore()
    p.restore()
