import json
import os
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from src.services.codex_work import CodexWorkReader


class WorkFixture:
    def __init__(self, home):
        self.home = home
        self.database = home / "state_5.sqlite"
        with sqlite3.connect(self.database) as db:
            db.execute("""CREATE TABLE threads(id TEXT, rollout_path TEXT, title TEXT, source TEXT,
                          originator TEXT, archived INTEGER, updated_at INTEGER)""")

    def thread(self, identifier="desktop", *, source="vscode", originator="Codex Desktop", indexed_path=None,
               title="窗口最小化测试", updated_at=1):
        path = self.home / "sessions" / f"rollout-{identifier}.jsonl"
        path.parent.mkdir(exist_ok=True)
        path.touch()
        with sqlite3.connect(self.database) as db:
            db.execute("INSERT INTO threads VALUES (?, ?, ?, ?, ?, 0, ?)",
                       (identifier, str(indexed_path or path), title, source, originator, updated_at))
        return path

    @staticmethod
    def append(path, record_type="event_msg", *, timestamp=None, **payload):
        record = {"type": record_type, "payload": payload}
        if timestamp is not None:
            record["timestamp"] = timestamp.isoformat()
        with path.open("ab") as rollout:
            rollout.write(json.dumps(record, ensure_ascii=False).encode() + b"\n")


@pytest.fixture
def codex_work(tmp_path):
    return WorkFixture(tmp_path)


def test_read_live_work_and_detect_confirmed_end(codex_work):
    work = codex_work
    path = work.thread()
    work.append(path, type="task_started", turn_id="historical")
    work.append(path, type="task_complete", turn_id="historical", completed_at=1)
    reader = CodexWorkReader(work.home)
    assert not reader.read().ended

    work.append(path, type="task_started", turn_id="now")
    work.append(path, type="item_completed", turn_id="now",
                item={"type": "AgentMessage", "phase": "commentary", "content": [{"text": "正在验证任务状态"}]})
    work.append(path, "response_item", type="message", role="user", phase="commentary", content=[{"text": "private"}])
    work.append(path, "response_item", type="message", role="assistant", phase="final_answer", content=[{"text": "final"}])
    snapshot = reader.read()
    assert [(turn.title, turn.progress) for turn in snapshot.active] == [("窗口最小化测试", "正在验证任务状态")]
    assert not snapshot.ended

    partial = b'{"type":"event_msg","payload":{"type":"turn_aborted","turn_id":"now"}}'
    with path.open("ab") as rollout:
        rollout.write(partial[:45])
    assert reader.read().active == snapshot.active
    with path.open("ab") as rollout:
        rollout.write(partial[45:] + b"\n")
    snapshot = reader.read()
    assert not snapshot.active
    assert [(turn.turn, turn.state) for turn in snapshot.ended] == [("now", "interrupted")]


def test_large_rollout_restart_recovers_current_turn_only(codex_work, monkeypatch):
    monkeypatch.setattr("src.services.codex_work.CHUNK", 256)
    work = codex_work
    outside = work.home / "rollout-outside.jsonl"
    outside.touch()
    work.append(outside, type="task_started", turn_id="outside")
    work.thread("outside", indexed_path=outside)
    for path in (work.thread("cli", originator="Codex CLI"), work.thread("child", source='{"subagent":{}}')):
        work.append(path, type="task_started", turn_id="ignored")
    path = work.thread()
    work.append(path, type="task_started", turn_id="older")
    work.append(path, type="task_complete", turn_id="older", completed_at=1)
    work.append(path, type="task_started", turn_id="active")
    for _ in range(40):
        work.append(path, "response_item", type="tool", output="a" * 50)
    work.append(path, "response_item", type="message", role="assistant", phase="commentary",
                content=[{"text": "Running checks"}])
    reader = CodexWorkReader(work.home)
    snapshot = reader.read()
    assert [(turn.turn, turn.progress) for turn in snapshot.active] == [("active", "Running checks")]
    assert not snapshot.ended

    old = work.thread("old")
    work.append(old, type="task_started", turn_id="stale")
    os.utime(old, (1, 1))
    assert [turn.turn for turn in reader.read().active] == ["active"]


def test_parallel_progress_and_completion_order(codex_work):
    work = codex_work
    paths = [work.thread(str(index), title=f"任务 {index}", updated_at=index) for index in range(14)]
    reader = CodexWorkReader(work.home)
    assert not reader.read().active
    for index, path in enumerate(paths):
        work.append(path, type="task_started", turn_id="turn")
        work.append(path, "response_item", type="message", role="assistant", phase="commentary",
                    content=[{"text": f"进度 {index}"}])
    work.append(paths[4], "response_item", type="message", role="assistant", phase="commentary",
                content=[{"text": "进度 4 更新"}])
    snapshot = reader.read()
    progress = {turn.title: turn.progress for turn in snapshot.active}
    assert progress == {f"任务 {index}": "进度 4 更新" if index == 4 else f"进度 {index}" for index in range(14)}

    first = datetime.now(UTC)
    work.append(paths[2], type="task_complete", turn_id="turn", timestamp=first)
    work.append(paths[12], type="turn_aborted", turn_id="turn", timestamp=first + timedelta(milliseconds=10))
    snapshot = reader.read()
    assert [(turn.title, turn.state) for turn in snapshot.ended] == [("任务 2", "finished"), ("任务 12", "interrupted")]
    assert len(snapshot.active) == 12
