import os
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.services import optimization


def test_measurements_are_current_values_and_do_not_enable_cleanup(monkeypatch, tmp_path):
    gib = 1024 ** 3
    memory = iter(((56, 7 * gib, 16 * gib), (53, 8 * gib, 16 * gib)))
    disk = iter((SimpleNamespace(free=31 * gib), SimpleNamespace(free=30 * gib)))
    monkeypatch.setattr(optimization, "_physical_memory", memory.__next__)
    monkeypatch.setattr(optimization, "_local_app_data", lambda: tmp_path)
    monkeypatch.setattr(optimization.shutil, "disk_usage", lambda _: next(disk))

    def fail_cleanup(*_):
        pytest.fail("Resource measurement must not clean anything")

    monkeypatch.setattr(optimization, "_clean_scratch", fail_cleanup)
    result = optimization.optimize(clean_temp=False, measure=True)
    assert result.success
    assert result.lines == ("系统读数（开始时 → 结束时）", "内存 56%（可用 7.0 GiB） → 53%（可用 8.0 GiB）",
                            "磁盘可用 31.0 GiB → 30.0 GiB")


def test_measurement_error_preserves_other_confirmed_readings(monkeypatch, tmp_path):
    gib = 1024 ** 3
    memory = iter((None, (64, 4 * gib, 16 * gib)))
    disk = iter((SimpleNamespace(free=10 * gib), None))

    def require_value(values):
        value = next(values)
        if value is None:
            raise OSError("permission denied")
        return value

    monkeypatch.setattr(optimization, "_physical_memory", lambda: require_value(memory))
    monkeypatch.setattr(optimization, "_local_app_data", lambda: tmp_path)
    monkeypatch.setattr(optimization.shutil, "disk_usage", lambda _: require_value(disk))
    result = optimization.optimize(clean_temp=False, measure=True)
    assert not result.success
    assert result.title == "检查部分完成"
    assert result.lines[1:] == ("内存 未读到 → 64%（可用 4.0 GiB）", "磁盘可用 10.0 GiB → 未读到")


def test_measurements_surround_cleanup_and_reuse_the_same_drive_path(monkeypatch, tmp_path):
    calls = []

    def local_data():
        calls.append("folder")
        return tmp_path

    def memory():
        calls.append("memory")
        return 32, 7 * 1024 ** 3, 16 * 1024 ** 3

    def disk(path):
        assert path == tmp_path
        calls.append("disk")
        return SimpleNamespace(free=1024 ** 3)

    def cleanup(path):
        assert path == tmp_path / "Temp" / "ThoughtSpriteDesktop"
        calls.append("cleanup")
        return 1, 20, False

    monkeypatch.setattr(optimization, "_local_app_data", local_data)
    monkeypatch.setattr(optimization, "_physical_memory", memory)
    monkeypatch.setattr(optimization.shutil, "disk_usage", disk)
    monkeypatch.setattr(optimization, "_clean_scratch", cleanup)
    result = optimization.optimize(clean_temp=True, measure=True)

    assert result.success
    assert calls == ["folder", "memory", "disk", "cleanup", "memory", "disk"]
    assert result.lines[0] == "已清理 1 个 ThoughtSprite 旧临时文件，文件合计 20 字节。"


def _new_scratch(directory, contents=optimization._SCRATCH_HEADER + b"test scratch body"):
    path = directory / f"thoughtsprite-{uuid4().hex}.tmp"
    path.write_bytes(contents)
    return path


def test_cleanup_only_removes_unlocked_old_marked_files(monkeypatch, tmp_path):
    scratch = tmp_path / "Temp" / "ThoughtSpriteDesktop"
    scratch.mkdir(parents=True)
    old = _new_scratch(scratch)
    byte_count = old.stat().st_size
    fresh = _new_scratch(scratch)
    locked = _new_scratch(scratch)
    wrong_header = _new_scratch(scratch, b"personal data")
    outside = _new_scratch(tmp_path)
    hardlink = scratch / f"thoughtsprite-{uuid4().hex}.tmp"
    hardlink.hardlink_to(outside)
    other = scratch / "personal.tmp"
    other.write_bytes(optimization._SCRATCH_HEADER)
    future = time.time() + 10 * 24 * 60 * 60
    os.utime(fresh, (future, future))
    monkeypatch.setattr(optimization, "time", SimpleNamespace(time=lambda: future))
    monkeypatch.setattr(optimization, "_local_app_data", lambda: tmp_path)

    with locked.open("rb"):
        result = optimization.optimize(clean_temp=True, measure=False)

    assert result.success
    assert result.lines == (f"已清理 1 个 ThoughtSprite 旧临时文件，文件合计 {byte_count:,} 字节。",)
    assert not old.exists()
    assert all(file.exists() for file in (fresh, locked, wrong_header, outside, hardlink, other))


def test_cleanup_does_not_traverse_redirected_scratch_directory(monkeypatch, tmp_path):
    destination = tmp_path / "outside"
    destination.mkdir()
    canary = _new_scratch(destination)
    (tmp_path / "Temp").mkdir()
    scratch = tmp_path / "Temp" / "ThoughtSpriteDesktop"
    try:
        scratch.symlink_to(destination, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"Windows symlink creation is unavailable ({error.winerror})")
    future = time.time() + 10 * 24 * 60 * 60
    monkeypatch.setattr(optimization, "time", SimpleNamespace(time=lambda: future))
    monkeypatch.setattr(optimization, "_local_app_data", lambda: tmp_path)

    assert not optimization.optimize(clean_temp=True, measure=False).success
    assert canary.exists()


def test_cleanup_stops_at_the_removal_limit(monkeypatch, tmp_path):
    scratch = tmp_path / "Temp" / "ThoughtSpriteDesktop"
    scratch.mkdir(parents=True)
    files = [_new_scratch(scratch) for _ in range(3)]
    future = time.time() + 10 * 24 * 60 * 60
    monkeypatch.setattr(optimization, "time", SimpleNamespace(time=lambda: future))
    monkeypatch.setattr(optimization, "_MAX_REMOVALS", 1)
    monkeypatch.setattr(optimization, "_local_app_data", lambda: tmp_path)

    result = optimization.optimize(clean_temp=True, measure=False)

    assert result.success
    assert "上限" in result.lines[-1]
    assert sum(file.exists() for file in files) == 2


def test_cleanup_and_measurement_are_both_optional(monkeypatch):
    def unexpected(*_):
        pytest.fail("Disabled optimization options must not access the system")

    monkeypatch.setattr(optimization, "_local_app_data", unexpected)
    monkeypatch.setattr(optimization, "_physical_memory", unexpected)
    monkeypatch.setattr(optimization, "_clean_scratch", unexpected)
    assert optimization.optimize(clean_temp=False, measure=False).title == "本次未执行系统检查"
