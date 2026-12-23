"""Local aggregate counters, one record per avatar, independent of effort levels."""
import json
from dataclasses import asdict, dataclass
from datetime import date

from src.avatar.lines import LINES


@dataclass
class Record:
    nickname: str = ""
    first: str = ""
    last: str = ""
    greeting: str = ""
    days: int = 0
    seconds: float = 0.
    pets: int = 0
    tasks: int = 0
    chats: int = 0

    def visit(self, day):
        if not self.first:
            self.first = day
        if day > self.last:
            self.days += 1
            self.last = day


def greeting(hour, returning):
    if returning:
        return "return"
    if hour < 6 or hour >= 23:
        return "late"
    if hour < 11:
        return "morning"
    return "evening" if hour >= 18 else "hello"


class Journal:
    def __init__(self, store):
        self.store = store
        self.records = {}
        self.dirty = set()

    def get(self, name):
        if name not in self.records:
            record = Record()
            try:
                values = json.loads(self.store.value("journal/" + name, "{}", type=str))
                if isinstance(values, dict):
                    for key, default in asdict(record).items():
                        value = values.get(key)
                        if isinstance(default, str) and isinstance(value, str):
                            if key == "nickname":
                                record.nickname = value[:12]
                            elif value and date.fromisoformat(value).isoformat() == value:
                                setattr(record, key, value)
                        elif type(value) in (int, float) and 0 <= value < 1e12:
                            setattr(record, key, type(default)(value))
            except (TypeError, ValueError):
                pass
            self.records[name] = record
        return self.records[name]

    def edit(self, name):
        self.dirty.add(name)
        return self.get(name)

    def save(self):
        for name in self.dirty:
            self.store.setValue("journal/" + name, json.dumps(asdict(self.get(name)), ensure_ascii=False))
        self.dirty.clear()

    def clear(self, name):
        self.dirty.discard(name)
        self.records.pop(name, None)
        self.store.remove("journal/" + name)

    def line(self, name, event, index):
        choices = LINES[name][event]
        if isinstance(choices, str):
            return choices
        return choices[index % len(choices)]


class Presence:
    """Only count short contiguous samples. Ignore lock, sleep and hidden intervals."""
    def __init__(self):
        self.previous = None
        self.previous_name = None
        self.continuous = 0.
        self.absent = False

    def sample(self, name, now, idle):
        delta = now - self.previous if self.previous is not None else 0.
        if name != self.previous_name or not name or not 0 <= delta <= 3:
            self.continuous = delta = 0.
            self.absent = False
        self.previous, self.previous_name = now, name
        if idle >= 300:
            self.absent = True
            self.continuous = 0.
            return 0., None
        if self.absent:
            self.absent = False
            return 0., "wake"
        self.continuous += delta
        if self.continuous >= 7200:
            self.continuous = 0.
            return delta, "rest"
        return delta, None
