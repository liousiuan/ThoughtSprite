"""Time-based companion behaviour. All distances are in logical pixels."""
import math
import random

from src.avatar.touch import Touch
from src.avatar.personality import PROFILES, SPECIAL
from src.avatar.ambience import Ambience


class Companion:
    def __init__(self, now, character="chatgpt"):
        self.character = character
        self.profile = PROFILES[character]
        self.slot = 0
        self.next_activity = self.profile.interval
        self.activity_until = 0.
        self.last = now
        self.blink_at = now + random.uniform(2, 4)
        self.gaze = (0., 0.)
        self.head = (0., 0.)
        self.lid = self.joy = self.stroke = self.direction = 0.
        self.point = None
        self.pet_until = self.wake_until = self.demo_until = 0.
        self.key_time = -100.
        self.pulses = 0
        self.next_read = 60.
        self.read_until = 0.
        self.rate = 0.
        self.phase = 0.
        self.pose = self.old = None
        self.changed = now
        self.mix = 1.
        self.resting = False
        self.demo = None
        self.touch = Touch()
        self.ambience = Ambience()

    def pulse(self, now):
        gap = now - self.key_time
        self.key_time = now
        self.pulses = 1 if gap > .65 else min(3, self.pulses + 1)
        if gap > .65:
            self.rate = 0.
        elif gap > .015:
            self.rate = .65 * self.rate + .35 * min(10., 1 / gap)

    def preview(self, name, now):
        self.ambience.active = None
        self.ambience.demo = False
        self.demo, self.demo_until = name, now + 4

    def idle_activity(self, idle, enabled):
        if not enabled or idle < 1:
            self.next_activity = self.profile.interval
            self.activity_until = 0.
            return None
        # Leave a full reading interval at the one-minute milestone. Don't
        # advance the alternating slot until the pose can actually be shown.
        if 60 <= idle < 66:
            return None
        if idle >= self.next_activity:
            self.activity_until = idle + random.uniform(5, 8) / self.profile.pace
            self.next_activity = self.activity_until + self.profile.interval * random.uniform(.82, 1.16)
            if 56 <= self.next_activity < 66:
                self.next_activity = 66.
            self.slot += 1
        if idle < self.activity_until:
            return SPECIAL[(self.slot - 1) % 2]
        return None

    def step(self, now, idle, point, face, thinking=False, typing=True, sleep=True, touch=True, personality=True, focus=None):
        dt = min(.15, max(0., now - self.last))
        self.last = now
        self.touch.update(now)
        x, y, radius = face
        dx, dy = point[0] - x, point[1] - y
        distance = math.hypot(dx, dy)
        reach = max(190, radius * 7)
        head = abs(dx) < radius and -1.5 * radius < dy < -.15 * radius
        if head and touch and self.point:
            delta = point[0] - self.point[0]
            if 1 <= abs(delta) <= radius:
                if delta * self.direction < 0 and self.stroke > radius * .34:
                    self.pet_until = now + 1.35
                    self.stroke = 0.
                self.direction = delta
                self.stroke += abs(delta)
        else:
            self.stroke = self.direction = 0.
        self.point = point if head else None
        self.stroke *= math.exp(-dt * 1.8)
        happy = touch and self.pet_until > now
        writing = typing and now - self.key_time < .85 and self.pulses >= 3
        demo = self.demo if now < self.demo_until else None
        resting = demo == "sleep" or (not focus and not demo and sleep and idle >= 300 and not thinking and not writing)
        if self.resting and not resting and (sleep or self.demo == "sleep") and not thinking:
            self.wake_until = now + 1.65
        if thinking and not demo:
            self.wake_until = 0.
        if not demo:
            self.demo = None
        self.resting = resting
        if idle < 15:
            self.next_read, self.read_until = 60., 0.
        elif idle >= self.next_read:
            self.read_until = idle + random.uniform(18, 32)
            self.next_read = self.read_until + random.uniform(15, 30)
        pose = None
        free = not (focus or resting or thinking or demo or writing or happy or self.touch.action or now < self.wake_until)
        cue = self.ambience.step(now, free)
        activity = self.idle_activity(idle, personality and free and not self.ambience.active)
        if self.touch.action:
            pose = self.touch.pose()
        elif demo:
            pose = demo
        elif self.ambience.demo:
            pose = cue
        elif focus and not happy:
            pose = "typing" if writing and focus == "study" else focus
        elif resting:
            pose = "sleep"
        elif now < self.wake_until:
            pose = "stretch"
        elif happy:
            pass
        elif writing:
            pose = "typing"
        elif thinking:
            pose = "think"
        elif cue:
            pose = cue
        elif self.ambience.beat > .035:
            pose = None
        elif idle >= 180 and idle % 54 < 2.2:
            pose = "stretch"
        elif activity:
            pose = activity
        elif 60 <= idle < self.read_until:
            pose = "read"
        if pose != self.pose:
            self.old, self.pose, self.changed = self.pose, pose, now
        fade = .085 if self.touch.action in ("carry", "landing") else .16 if self.touch.action else .22
        t = min(1., (now - self.changed) / fade)
        self.mix = t * t * (3 - 2 * t)
        self.phase += dt * max(3., min(7., self.rate * .65)) * math.pi
        # Fade at the tracking boundary and ignore tiny movements near the nose.
        edge = min(1., max(0., (reach - distance) / (.25 * reach)))
        dead = max(4., radius * .12)
        travel = min(1., max(0., distance - dead) / max(44., radius * 1.55))
        gain = edge * edge * (3 - 2 * edge) * travel / max(1., distance)
        target = (dx * gain, dy * gain) if idle < 15 else (0., 0.)
        if idle >= 15 and not pose:
            target = (.65 * math.sin(now * .93), .4 * math.cos(now * .72))
        pace = self.profile.pace if personality else 1.
        if self.ambience.beat > .02 and pose is None and not happy:
            target = (.85 * math.sin(now * 4.5), self.ambience.beat)
        self.gaze = tuple(a + (b - a) * (1 - math.exp(-dt * 14 * pace)) for a, b in zip(self.gaze, target))
        # The neck follows the eyes with inertia. Keep idle glances subtle.
        amount = 0. if pose or happy else .28 if idle >= 15 or self.ambience.beat > .02 else 1.
        follow = 1 - math.exp(-dt * 6.5 * pace)
        self.head = tuple(a + (b * amount - a) * follow for a, b in zip(self.head, self.gaze))
        self.joy += (float(happy) - self.joy) * (1 - math.exp(-dt * 12))
        age = now - self.blink_at
        if age > .2:
            self.blink_at = now + random.uniform(2.4, 5.4) / pace
        self.lid = max(self.joy, max(0., 1 - abs(age - .08) / .09))

    def frames(self):
        if self.mix >= 1:
            return ((self.pose, 1.),)
        return ((self.old, 1 - self.mix), (self.pose, self.mix))
