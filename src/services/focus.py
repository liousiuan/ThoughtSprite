"""Pomodoro time accounting. Monotonic durations, local calendar boundaries."""
import json
from datetime import date, timedelta
from math import ceil, isfinite

ART = ("study", "tea", "trophy")
LABEL = {"idle":"准备专注", "study":"专注中", "tea":"休息中", "trophy":"专注完成"}


def duration(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes:02}:{seconds:02}"


class FocusClock:
    def __init__(self, store):
        self.store = store
        self.days = {}
        self.phase = "idle"
        self.total = self.left = self.rest = 0.
        self.paused = False
        self.last = 0.
        try:
            data = json.loads(store.value("focus/history", "{}", type=str))
            for key, row in data.get("days", {}).items():
                if (date.fromisoformat(key).isoformat() == key and isinstance(row, list)
                        and len(row) == 3 and all(type(v) in (int, float) and isfinite(v) and v >= 0 for v in row)):
                    self.days[key] = row
            phase, total, left, rest = data.get("session", [None]*4)
            if phase in ("study","tea") and 0 < left <= total <= 10800 and 0 <= rest <= 3600:
                self.phase, self.total, self.left, self.rest = phase,total,left,rest
                self.paused = True
        except (ValueError, TypeError, AttributeError, OverflowError):
            pass

    def save(self):
        phase = self.phase
        session = [phase, self.total, self.left, self.rest]
        if phase == "trophy":
            session = ["tea", self.rest, self.rest, 0]
        self.store.setValue("focus/history",json.dumps({"days":self.days,"session":session}))

    def stats(self, day):
        return self.days.get(day.isoformat(), [0.,0,0])

    def row(self, day):
        return self.days.setdefault(day.isoformat(), [0.,0,0])

    def streak(self, today):
        day = today if self.stats(today)[1] else today-timedelta(days=1)
        count = 0
        while self.stats(day)[1]:
            count += 1
            day -= timedelta(days=1)
        return count

    def start(self, seconds, rest, now):
        if self.phase != "idle" or not 0 < seconds <= 10800 or not 0 <= rest <= 3600:
            return False
        self.phase, self.paused = "study",False
        self.left = self.total = seconds
        self.last, self.rest = now,rest
        return True

    def stop(self):
        self.phase, self.paused = "idle",False
        self.left = self.total = 0.

    def advance(self, now, wall, locked=False):
        dt, self.last = max(0.,now-self.last), now
        if self.phase == "idle" or self.paused:
            return
        if locked or dt > 10:
            if self.phase == "trophy":
                self.next_phase()
            self.paused = self.phase != "idle"
            return
        elapsed = min(self.left, dt)
        end = wall - timedelta(seconds=dt-elapsed)
        if self.phase == "study":
            midnight = end.replace(hour=0,minute=0,second=0,microsecond=0)
            today = min(elapsed,(end-midnight).total_seconds())
            if elapsed > today:
                self.row(end.date()-timedelta(days=1))[0] += elapsed-today
            self.row(end.date())[0] += today
        self.left -= elapsed
        if self.left <= 0:
            if self.phase == "study":
                self.row(end.date())[1] += 1
            self.next_phase()

    def next_phase(self):
        if self.phase == "study":
            self.phase, self.left, self.total = "trophy", 6., 6.
        elif self.phase == "trophy" and self.rest:
            self.phase = "tea"
            self.total = self.left = self.rest
        else:
            self.stop()

    @property
    def caption(self):
        if self.phase == "trophy":
            return "专注完成"
        return f"{'已暂停' if self.paused else LABEL[self.phase]}  {duration(ceil(self.left))}"
