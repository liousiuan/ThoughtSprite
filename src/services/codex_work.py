"""Read current local Codex Desktop turns without depending on window visibility."""

import json
import os
import sqlite3
from collections import deque
from contextlib import closing
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from time import time


CHUNK = 2 * 1024 * 1024
LOOKBACK = 32 * 1024 * 1024
ACTIVE_AGE = 3600
NOTICE_AGE = 45
END_EVENTS = {"task_complete": "finished", "turn_aborted": "interrupted", "task_failed": "failed"}
LIFECYCLE = tuple(f'"{name}"'.encode() for name in ("task_started", *END_EVENTS))


def compact_text(value, limit):
    text = " ".join(value.split()) if isinstance(value, str) else ""
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def local_path(value):
    # The native index also records Windows extended-length absolute paths.
    value = str(value)
    if value.startswith("\\\\?\\UNC\\"):
        value = "\\\\" + value[8:]
    elif value.startswith("\\\\?\\"):
        value = value[4:]
    return Path(value)


@dataclass(frozen=True)
class WorkTurn:
    thread: str
    turn: str
    title: str
    progress: str = ""
    state: str = "running"
    ended_at: float = 0.

    @property
    def key(self):
        return self.thread, self.turn


@dataclass(frozen=True)
class WorkSnapshot:
    active: tuple[WorkTurn, ...] = ()
    ended: tuple[WorkTurn, ...] = ()


@dataclass
class Rollout:
    path: Path
    offset: int = 0
    stamp: tuple = ()
    active: WorkTurn | None = None
    updated: float = 0
    ended: deque = field(default_factory=lambda: deque(maxlen=12))
    initialized: bool = False
    discarding: bool = False

    def read(self, thread, title, since, now):
        try:
            stat = self.path.stat()
            if not self.initialized and now - stat.st_mtime > ACTIVE_AGE:
                return None
            stamp = stat.st_ino, stat.st_size, stat.st_mtime_ns
            if stamp != self.stamp or self.offset + CHUNK <= stat.st_size:
                self.read_new(thread, title, since, now, stat)
                self.stamp = stamp
                self.updated = stat.st_mtime
        except (OSError, OverflowError):
            pass
        while self.ended and now - self.ended[0][0] > NOTICE_AGE:
            self.ended.popleft()
        if self.active and now - self.updated <= ACTIVE_AGE:
            return replace(self.active, title=title)
        return None

    def read_new(self, thread, title, since, now, stat):
        if self.stamp and (stat.st_ino != self.stamp[0] or stat.st_size < self.stamp[1]):
            self.offset = 0
            self.active = None
            self.initialized = False
            self.discarding = False
        with self.path.open("rb") as stream:
            if not self.initialized and stat.st_size > CHUNK:
                self.offset = stat.st_size - CHUNK
                if now - stat.st_mtime <= ACTIVE_AGE:
                    self.seed_turn(stream, self.offset, thread, title)
                self.discarding = True
            stream.seek(self.offset)
            data = stream.read(CHUNK)
        if self.discarding:
            boundary = data.find(b"\n") + 1
            if not boundary:
                self.offset += len(data)
                self.initialized = True
                return
            data = data[boundary:]
            self.offset += boundary
            self.discarding = False
        boundary = data.rfind(b"\n") + 1
        for line in data[:boundary].split(b"\n"):
            self.parse_line(line, thread, title, since, now)
        self.offset += boundary
        if not boundary and len(data) == CHUNK:
            self.offset += len(data)
            self.discarding = True
        self.initialized = True

    def seed_turn(self, stream, end, thread, title):
        """Recover the latest lifecycle marker before the commentary tail."""
        # Overlap one line at each chunk boundary by finding its real end.
        stream.seek(end)
        stream.readline(CHUNK)
        end = stream.tell()
        lower = max(0, end - LOOKBACK)
        while end > lower:
            start = max(lower, end - CHUNK)
            stream.seek(start)
            data = stream.read(end - start)
            first_end = data.find(b"\n") + 1 if start else 0
            for line in reversed(data[first_end:].split(b"\n")):
                if not any(marker in line for marker in LIFECYCLE):
                    continue
                try:
                    record = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(record, dict) or record.get("type") != "event_msg":
                    continue
                payload = record.get("payload")
                if not isinstance(payload, dict):
                    continue
                event, turn = payload.get("type"), payload.get("turn_id")
                if isinstance(turn, str) and turn and event in ("task_started", *END_EVENTS):
                    if event == "task_started":
                        self.active = WorkTurn(thread, turn, title)
                    return
            end = start + first_end if 0 < first_end < len(data) else start

    def parse_line(self, line, thread, title, since, now):
        # Tool calls and user messages can occupy most of a rollout. Only
        # lifecycle records and explicitly public agent messages are needed.
        if not any(marker in line for marker in (*LIFECYCLE, b'"commentary"')):
            return
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):
            return
        payload = record.get("payload") if isinstance(record, dict) else None
        if not isinstance(payload, dict):
            return
        if record.get("type") == "event_msg":
            event = payload.get("type")
            turn = payload.get("turn_id")
            if not isinstance(event, str) or not isinstance(turn, str) or not turn:
                return
            if event == "task_started" and turn:
                self.active = WorkTurn(thread, turn, title)
            elif event in END_EVENTS and turn:
                completed = event_time(record, payload, now)
                tracked = self.active and self.active.turn == turn
                if (self.initialized and tracked) or since <= completed <= now + 2:
                    self.ended.append((now, WorkTurn(thread, turn, title, state=END_EVENTS[event],
                                                     ended_at=completed or now)))
                if tracked:
                    self.active = None
            elif event == "item_completed" and self.active and turn == self.active.turn:
                item = payload.get("item", {})
                if isinstance(item, dict) and item.get("type") == "AgentMessage" and item.get("phase") == "commentary":
                    self.set_progress(item)
        elif (record.get("type") == "response_item" and self.active
              and payload.get("type") == "message" and payload.get("role") == "assistant"
              and payload.get("phase") == "commentary"):
            self.set_progress(payload)

    def set_progress(self, payload):
        parts = payload.get("content", ())
        if not isinstance(parts, (tuple, list)):
            return
        text = " ".join(part["text"] for part in parts if isinstance(part, dict)
                        and isinstance(part.get("text"), str))
        if progress := compact_text(text, 180):
            self.active = replace(self.active, progress=progress)


def event_time(record, payload, now):
    stamp = record.get("timestamp")
    if isinstance(stamp, str):
        try:
            value = datetime.fromisoformat(stamp)
            if value.tzinfo is not None and 0 < (seconds := value.timestamp()) <= now + 2:
                return seconds
        except (OverflowError, OSError, ValueError):
            pass
    completed = payload.get("completed_at")
    return completed if isinstance(completed, (int, float)) and 0 < completed <= now + 2 else 0.


class CodexWorkReader:
    def __init__(self, home=None):
        self.home = Path(home or os.environ.get("CODEX_HOME") or Path.home() / ".codex").absolute()
        self.sessions = local_path((self.home / "sessions").resolve())
        self.since = time()
        self.rollouts = {}
        self.threads = {}

    def read(self):
        now = time()
        try:
            with closing(sqlite3.connect((self.home / "state_5.sqlite").as_uri() + "?mode=ro",
                                         uri=True, timeout=.1)) as db:
                rows = db.execute("""
                    SELECT id, rollout_path, title FROM threads
                    WHERE lower(originator) = 'codex desktop' AND source IN ('vscode', 'desktop') AND archived = 0
                    ORDER BY updated_at DESC
                """).fetchall()
            self.threads = {thread: (path, title) for thread, path, title in rows}
        except sqlite3.Error:
            # A locked or missing index cannot confirm a change in task state.
            pass

        now_looking = {}
        active, ended = [], []
        for thread, (value, title) in self.threads.items():
            entry = self.rollouts.get(thread)
            if not entry or entry[0] != value:
                try:
                    path = local_path(local_path(value).resolve())
                except (OSError, RuntimeError, TypeError, ValueError):
                    continue
                if not path.is_relative_to(self.sessions) or not path.match("rollout-*.jsonl"):
                    continue
                entry = value, Rollout(path)
            now_looking[thread] = entry
            rollout = entry[1]
            title = compact_text(title, 72) or "Codex 对话"
            if turn := rollout.read(thread, title, self.since, now):
                active.append(turn)
            ended.extend(turn for _, turn in rollout.ended)
        self.rollouts = now_looking
        return WorkSnapshot(tuple(active), tuple(sorted(ended, key=lambda turn: turn.ended_at)))
