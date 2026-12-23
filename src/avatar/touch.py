"""Touch regions in standing-art coordinates and short-lived pointer reactions."""
import math

# Left edge of wing root, vertical extent, in the six original sprite images.
WINGS = ((66, 176, 225), (71, 178, 249), (85, 162, 223),
         (103, 118, 246), (141, 133, 373), (163, 85, 343))


def region(level, x, y, width, eyes, bands=WINGS):
    lx, ly, rx, ry, _, _, r = eyes
    if abs(x - (lx + rx) / 2) < r and -.45 * r < y - (ly + ry) / 2 < .62 * r:
        return "cheek"
    root, top, bottom = bands[level - 1]
    if top <= y <= bottom and min(x, width - x) < root and 0 <= x < width:
        return "left" if x < root else "right"
    return "body"


class Touch:
    def __init__(self):
        self.action = None
        self.start = self.end = self.last_move = 0.
        self.impulse = self.swing = self.lift = self.age = 0.
        self.side = 1
        self.clicks = 0
        self.clicked = -100.
        self.last_x = 0.
        self.hover_zone = None
        self.hover_since = self.hover_after = 0.

    def hover(self, zone, now):
        if zone != self.hover_zone:
            self.hover_zone, self.hover_since = zone, now
        elif (zone in ("left", "right") and not self.action and now >= self.hover_after
              and now - self.hover_since >= .22):
            self.play(zone, now, .85)
            self.hover_since = math.inf
            self.hover_after = now + 1.8

    def play(self, action, now, duration=1.25):
        self.action, self.start, self.end = action, now, now + duration
        self.hover_after = max(self.hover_after, now + 1.5)
        self.age = 0.
        if action in ("left", "right"):
            self.side = -1 if action == "left" else 1

    def tap(self, zone, now, double=False):
        self.clicks = self.clicks + 1 if now - self.clicked <= .58 else 1
        self.clicked = now
        if self.clicks >= 4:
            self.play("pout", now, 2.)
        elif self.clicks == 3:
            self.play("surprise", now, .9)
        elif double:
            self.play("heart", now, 1.7)
        elif zone == "cheek":
            self.play("pout", now)
        elif zone in ("left", "right"):
            self.play(zone, now, .85)
        else:
            return False
        return True

    def carry(self, now, x):
        if self.action != "carry":
            self.play("carry", now, math.inf)
            self.last_x = 0.
            self.last_move = now - .05
            self.clicks = 0
        if x == self.last_x:
            return
        speed = (x - self.last_x) / max(.012, now - self.last_move)
        self.impulse = max(-1., min(1., -speed / 950.))
        self.last_move, self.last_x = now, x

    def drop(self, now):
        if self.action == "carry":
            self.play("landing", now, .52)

    def update(self, now):
        if now >= self.end:
            self.action = None
        self.age = max(0., now - self.start)
        self.lift = self.swing = 0.
        if self.action == "carry":
            lag = self.impulse * math.exp(-6 * (now - self.last_move))
            self.swing = .36 * math.sin(8 * self.age) + .7 * lag
            self.lift = .032 * min(1., self.age / .105)
        elif self.action == "landing":
            t = min(1., self.age / .16)
            self.swing = self.impulse * math.exp(-6 * (now - self.last_move)) * (1 - t)
            self.lift = .032 * (1 - t * t)
            if t == 1:
                self.lift = .009 * math.sin(math.pi * (self.age - .16) / .36)
        elif self.action == "heart":
            self.lift = .012 * math.sin(math.pi * self.age / (self.end - self.start)) ** 2

    def pose(self):
        if self.action == "landing":
            return "carry" if self.age < .09 else "jump-ready"
        if self.action == "surprise":
            return "carry"
        if self.action in ("left", "right"):
            return None
        return self.action
