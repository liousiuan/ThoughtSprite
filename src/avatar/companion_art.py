"""Sprite atlas positioning and local animation in each character's art coordinates."""
import json
import math
from functools import lru_cache

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

from src.avatar.characters import Frame
from src.avatar.touch import WINGS
from src.avatar.personality import FACES, SPECIAL
from src.avatar.ambience import ART
from src.services.focus import ART as FOCUS

# Left and right eye centres, half width, half height, hair radius.
EYES = {
    1: (98, 134, 150, 132, 12, 11, 69),
    2: (118, 123, 165, 121, 11, 10, 62),
    3: (126, 109, 167, 107, 11, 6, 51),
    4: (164, 87, 196, 84, 8.5, 4.7, 40),
    5: (215, 151, 243, 149, 7, 4, 36),
    6: (265, 161, 293, 159, 7.5, 4, 37),
}
SILVER_ROWS = {
    1: ((195, 194, 193, 191), 345, 336),
    2: ((186, 184, 184, 182), 340, 332),
}
# Atlas split, standing baseline, sleep top/base and stretch base.
LAYOUT = {
    3: (598, 573, 682, 1180, 1235),
    4: (570, 556, 643, 1131, 1188),
    5: (607, 577, 663, 1184, 1221),
    6: (622, 594, 671, 1205, 1239),
}
TOUCH = ("pout", "carry", "heart")
POSES = ("typing", "read", "sleep", "stretch") + TOUCH
# Sheet, row bounds, horizontal anchors and hem baselines per atlas column.
TOUCH_ROWS = {
    3: (3, 0, 443, (292, 770, 1246), (433, 427, 433)),
    4: (3, 443, 1024, (292, 770, 1246), (999, 975, 999)),
    5: (5, 0, 485, (263, 769, 1274), (471, 473, 471)),
    6: (5, 485, 1024, (263, 769, 1274), (1001, 994, 1001)),
}
# Sheet, column, horizontal anchor within column, standing height.
STAR_COLUMNS = {
    3: (1, 2, 221, 478), 4: (4, 0, 267, 445),
    5: (4, 1, 246, 465), 6: (4, 2, 249, 478),
}


@lru_cache(maxsize=3)
def atlas(path):
    return QPixmap(str(path))


@lru_cache(maxsize=8)
def layout(directory, filename="layout.json"):
    return json.loads((directory / filename).read_text(encoding="utf-8"))


def eyes(character, level):
    return FACES[character][level-1] if character in FACES else EYES[level]


TRAVEL = ("travel", "sit", "peek", "lift")
DAILY = POSES + SPECIAL + ART
ACTIVITIES = TRAVEL + FOCUS
ALL_POSES = DAILY + ACTIVITIES
SHEETS = {key: group for group, poses in (("environment", ART), ("travel", TRAVEL), ("focus", FOCUS))
          for key in poses}


def silver_pose(directory, level, key, height):
    """The first two frost dragon forms use dedicated four-column sheets."""
    if key in DAILY:
        row, col = divmod(DAILY.index(key), 4)
        sheet = atlas(directory / f"silver-{level}.png")
        if sheet.size().toTuple() != (1448, 1086):
            return None
        image = sheet.copy(col * 362, row * 362, 362, 362)
        centers, feet, extent = SILVER_ROWS[level]
        center, scale = centers[col], height / extent
    elif key in ACTIVITIES:
        row, col = divmod(ACTIVITIES.index(key), 4)
        row += 2 * (level - 1)
        sheet = atlas(directory / "silver-activities.png")
        if sheet.size().toTuple() != (1254, 1254):
            return None
        y, bottom = (0, 318, 618, 937, 1254)[row:row+2]
        x, right = (0, 343, 628, 936, 1254)[col:col+2]
        image = sheet.copy(x, y, right-x, bottom-y)
        center = (177, 141, 164, 151)[col]
        feet = (303, 609, 927, 1245)[row] - y
        scale = height / 305 * {"sit": .85, "peek": .68, "study": .85, "tea": .85}.get(key, 1.)
    else:
        return None
    return Frame(image, (center, feet)), scale


@lru_cache(maxsize=16)
def pose_frame(directory, level, key, height):
    if level <= 2 and directory.parent.name == "frost_dragon":
        return silver_pose(directory, level, key, height)
    group = SHEETS.get(key)
    if group or directory.parent.name in FACES:
        filename = f"{group}.json" if group else "layout.json"
        try:
            x, y, w, h, cx, feet, extent, width = layout(directory, filename)[str(level)][key]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        source = f"{group}-{1 if level <= 3 else 4}.png" if group else f"life-{level}.png"
        sheet = atlas(directory / source)
        if sheet.isNull() or not sheet.hasAlphaChannel() or x+w > sheet.width() or y+h > sheet.height():
            return None
        image = sheet.copy(x, y, w, h)
        scale = height * {"sleep":.79, "sit":.85, "peek":.68}.get(key, 1.) / extent
        return Frame(image, (cx, feet)), min(scale, 583 / width)
    if key in SPECIAL + TOUCH:
        if key in TOUCH:
            first, top, bottom, centers, feet = TOUCH_ROWS[level]
            sheet = atlas(directory / f"touch-{first}.png")
            col = TOUCH.index(key)
            center = centers[col] - col * 512
            pivot = extent = feet[col] - top
        else:
            first, col, center, extent = STAR_COLUMNS[level]
            sheet = atlas(directory / f"star-{first}.png")
            split = 497 if first == 1 else 486
            top, bottom = (split, 1024) if key == "hobby" else (0, split)
            pivot = (1002 if top else 481) - top
            if top and first == 4:
                extent += 18
        if sheet.size().toTuple() != (1536, 1024) or not sheet.hasAlphaChannel():
            return None
        return Frame(sheet.copy(col * 512, top, 512, bottom-top), (center, pivot)), height / extent
    sheet = atlas(directory / f"level-{level:02}.png")
    if sheet.size().toTuple() != (1254, 1254):
        return None
    cut, base, sleep_top, sleep_feet, stretch_feet = LAYOUT[level]
    x = 627 if key in ("read", "stretch") else 0
    top, end, pivot = 0, cut, base
    scale = height / base
    if key == "sleep":
        top, end, pivot = sleep_top, 1254, sleep_feet - sleep_top
        scale *= .78
    elif key == "stretch":
        top, end, pivot = cut, 1254, stretch_feet - cut
        scale = min(scale, height * 1.045 / pivot)
    return Frame(sheet.copy(x, top, 627, end - top), (313, pivot)), scale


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
    left, right, y = hands or HANDS["chatgpt"][level-1]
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


# Mouth centres and cover radii in hundredths of the hair radius,
# relative to the eye midpoint. Closed smiles already in the art stay intact.
MOUTHS = {
    "deepseek": ((5,36,21,16), (6,37,21,16), (9,39,20,16), (12,40,22,17), (14,43,24,18), (11,47,24,19)),
    "grok": ((5,36,23,19), (7,39,24,20), (11,41,24,20), (10,36,24,20), (15,39,25,21), (11,43,24,20)),
    "gemini": ((6,35,19,16), (6,37,19,17), (11,39,21,17), (15,38,21,17), (10,42,22,18), (6,42,21,18)),
    "chatgpt": (None, None, (4,37,10,7)),
}


def resting_smile(p, character, level, cx, cy, radius, joy):
    mouths = MOUTHS.get(character, ())
    if level > len(mouths) or mouths[level - 1] is None:
        return
    dx, dy, width, height = mouths[level - 1]
    unit = radius / 100
    p.save()
    p.translate(cx + dx * unit, cy + dy * unit)
    p.rotate(-3 if character == "chatgpt" else -14)
    p.scale(width * unit, height * unit)
    skin = QRadialGradient(0, 0, 1.28)
    tone = "#ffe9ea" if character == "chatgpt" else "#fff6f2"
    skin.setColorAt(.76, QColor(tone))
    skin.setColorAt(1, QColor(255, 246, 242, 0))
    p.setOpacity(1 - joy)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(skin)
    p.drawEllipse(QPointF(), 1.28, 1.28)
    smile = QPainterPath(QPointF(-.51, -.12))
    smile.quadTo(0, .37, .51, -.15)
    pen = QPen(QColor("#a45265"), max(.105, .9 / (height * unit)))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.strokePath(smile, pen)
    p.restore()


def expression(image, level, state, time):
    young_silver = state.character == "chatgpt" and level <= 2
    if young_silver and max(map(abs, (*state.head, *state.gaze, state.joy, state.lid))) < .001:
        return image
    lx, ly, rx, ry, w, h, radius = eyes(state.character, level)
    art = image.copy()
    p = QPainter(art)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    gx, gy = state.gaze
    hx, hy = state.head
    strength = .69 if young_silver else (1., .95, .85, .69, .56, .48)[level - 1]
    dx = (.21 * gx - .09 * hx) * strength
    dy = (.14 * gy - .06 * hy) * strength
    resting_smile(p, state.character, level, (lx + rx) / 2, (ly + ry) / 2, radius, state.joy)
    for x, y in ((lx, ly), (rx, ry)):
        p.save()
        p.translate(x, y)
        if (state.character, level) != ("grok", 6) and (abs(dx) + abs(dy) > .005):
            p.save()
            iris = QPainterPath()
            iris.addEllipse(QPointF(), .82 * w, .83 * h)
            p.setClipPath(iris)
            p.drawPixmap(QRectF(-w, -h, 2*w, 2*h), image,
                         QRectF(x-w-dx*w, y-h-dy*h, 2*w, 2*h))
            p.restore()
        if state.lid > .01:
            p.rotate(-12 if state.character != "chatgpt" else -4)
            p.scale(w, h)
            p.setOpacity(state.lid)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffe9e6"))
            p.drawEllipse(QPointF(), 1.16, 1.3)
            lash = QPainterPath(QPointF(-1, 0))
            lash.quadTo(0, .76 - 1.52 * state.joy, 1, 0)
            p.strokePath(lash, QPen(QColor("#512a4a"), .26))
        p.restore()
    if state.joy > .03:
        p.setOpacity(state.joy)
        p.setBrush(QColor(255, 121, 157, 95))
        for x in (lx - .6 * w, rx + .6 * w):
            p.drawEllipse(QPointF(x, ly + 1.5 * h), .62 * w, .49 * h)
    p.end()
    hx, hy = hx * strength * .68, hy * strength * .51
    return turn_head(art, (lx + rx) / 2, (ly + ry) / 2, radius,
                     hx * (1 - state.joy) + .27 * state.joy * math.sin(time * 6),
                     hy * (1 - state.joy) + .27 * strength * state.joy)


def _fade(value):
    t = min(1., max(0., value))
    return t * t * (3 - 2 * t)


@lru_cache(maxsize=32)
def _rig(width, height, cx, cy, radius):
    """Build a local inverse mesh. Shared vertices keep the hair and neck continuous."""
    left = max(0, int(cx - 1.85 * radius))
    top = max(0, int(cy - 2.18 * radius))
    w = min(width, math.ceil(cx + 1.85 * radius)) - left
    h = min(height, math.ceil(cy + 1.07 * radius)) - top
    xs = [round(w * i / 16) for i in range(17)]
    ys = [round(h * i / 16) for i in range(17)]
    vertices, cells = [], []
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            u, v = (left + x - cx) / radius, (top + y - cy) / radius
            # Pin shoulders, surrounding wings, halo and the outer image edges.
            weight = (_fade((1.85 - abs(u)) / 1.02) * _fade((v + 2.18) / 1.2)
                      * _fade((1.07 - v) / .88) * _fade(min(x, w-x, y, h-y) / (.35 * radius)))
            face = math.exp(-1.45 * (u*u + v*v))
            # Lean about the neck, with a little extra yaw across the facial plane.
            k = weight * radius
            vertices.append((x, y, k * (.088 + .105 * (.56 - v) + .08 * face),
                             k * .105 * u, k * (.123 + .061 * face)))
            if i and j:
                cells.append(((xs[i-1], ys[j-1], x, y), len(vertices)-1))
    return (left, top, w, h), vertices, cells


def turn_head(art, cx, cy, radius, yaw, pitch):
    if abs(yaw) + abs(pitch) < .008:
        return art
    (x, y, w, h), vertices, cells = _rig(art.width(), art.height(), cx, cy, radius)
    points = [(u - yaw * dx, v - yaw * roll - pitch * dy)
              for u, v, dx, roll, dy in vertices]
    mesh = [(rect, points[n-18] + points[n-1] + points[n] + points[n-17])
            for rect, n in cells]
    # Resample premultiplied colours so transparent hair edges don't acquire halos.
    fmt = QImage.Format.Format_RGBA8888_Premultiplied
    patch = art.copy(x, y, w, h).toImage().convertToFormat(fmt)
    src = Image.frombytes("RGBa", (w, h), bytes(patch.constBits()))
    data = src.transform((w, h), Image.Transform.MESH, mesh, Image.Resampling.BILINEAR).tobytes()
    painter = QPainter(art)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    painter.drawImage(x, y, QImage(data, w, h, w * 4, fmt))
    painter.end()
    return art


HANDS = {
    "chatgpt": ((161,226,227),(165,208,210),(297,360,292),(295,348,243),(283,343,256),(293,335,280)),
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
    if particles and state.pose in ("study","tea"):
        color = QColor(state.profile.accent)
        for i in range(3):
            t = (time*.65 + i/3)%1
            p.setOpacity(state.mix * .82 * math.sin(math.pi*t))
            p.setPen(QPen(color,1.6))
            if state.pose == "tea":
                x = rect.center().x()+(i-1)*6
                y = rect.center().y()-rect.height()*.06-t*24
                path = QPainterPath(QPointF(x,y))
                path.cubicTo(x+5,y-5,x-5,y-8,x,y-13)
                p.drawPath(path)
            else:
                x = rect.center().x()+rect.width()*(.29+.045*i)
                y = rect.center().y()+rect.height()*(.08-.21*t)
                p.drawLine(QPointF(x-2,y),QPointF(x+2,y))
                p.drawLine(QPointF(x,y-3),QPointF(x,y+3))
        p.setOpacity(1.)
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
