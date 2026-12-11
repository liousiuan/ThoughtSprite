import subprocess
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.services import chatgpt_startup as startup

NO_WINDOWS = frozenset()
FIRST_SESSION = frozenset({41})
SECOND_SESSION = frozenset({52})


@pytest.fixture
def memory_registry(monkeypatch):
    values = {"ThoughtSpriteDesktop": ("existing Windows sign-in command", startup.winreg.REG_SZ)}
    current_user = object()

    def open_key(root, path, *_):
        assert root is current_user and path == startup.RUN_KEY
        return nullcontext(values)

    def query_value(key, name):
        if name not in key:
            raise FileNotFoundError(name)
        return key[name]

    def delete_value(key, name):
        query_value(key, name)
        key.pop(name)

    def set_value(key, name, _reserved, kind, value):
        key[name] = value, kind

    fake = SimpleNamespace(HKEY_CURRENT_USER=current_user, KEY_QUERY_VALUE=startup.winreg.KEY_QUERY_VALUE,
                           KEY_SET_VALUE=startup.winreg.KEY_SET_VALUE, REG_SZ=startup.winreg.REG_SZ,
                           OpenKey=open_key, CreateKeyEx=open_key, QueryValueEx=query_value,
                           SetValueEx=set_value, DeleteValue=delete_value)
    monkeypatch.setattr(startup, "winreg", fake)
    return values


def run_watcher(observations, launch=None):
    pending = deque(observations)
    reading = -1
    launches = []

    def chatgpt_running():
        nonlocal reading
        reading += 1
        return pending.popleft()

    def launch_companion():
        launches.append(reading)
        if launch:
            launch(reading)

    startup._watch_loop(lambda: bool(pending), chatgpt_running, launch_companion, lambda *_: None)
    return launches


def test_watcher_starts_once_per_chatgpt_session():
    launches = run_watcher((NO_WINDOWS, FIRST_SESSION, FIRST_SESSION, NO_WINDOWS, FIRST_SESSION, FIRST_SESSION,
                            NO_WINDOWS, NO_WINDOWS, SECOND_SESSION, SECOND_SESSION))

    # A lone missed observation does not create a second launch. A confirmed close rearms the watcher.
    assert launches == [1, 8]


def test_enumeration_error_does_not_split_a_chatgpt_session():
    assert run_watcher((FIRST_SESSION, NO_WINDOWS, None, NO_WINDOWS, FIRST_SESSION, NO_WINDOWS, NO_WINDOWS,
                        SECOND_SESSION, SECOND_SESSION)) == [0, 7]


def test_watcher_recognizes_a_restart_without_waiting_for_an_empty_poll():
    additional_window = frozenset({41, 42})
    assert run_watcher((FIRST_SESSION, additional_window, FIRST_SESSION, SECOND_SESSION, SECOND_SESSION)) == [0, 3]


def test_failed_companion_launch_does_not_spam_retries_or_disable_later_sessions():
    def fail_first(reading):
        if reading == 0:
            raise OSError("temporary process launch failure")

    assert run_watcher((FIRST_SESSION, FIRST_SESSION, NO_WINDOWS, NO_WINDOWS, SECOND_SESSION, SECOND_SESSION),
                       fail_first) == [0, 4]


def test_watcher_exits_when_startup_registration_is_removed():
    def unexpected(*_):
        pytest.fail("Disabled startup should not check for windows, launch, or wait")

    startup._watch_loop(lambda: False, unexpected, unexpected, unexpected)


def test_minimized_chatgpt_still_counts_as_running():
    minimized = SimpleNamespace(pid=41, kind="main", visible=False)
    auxiliary = SimpleNamespace(pid=52, kind="auxiliary", visible=True)
    detector = SimpleNamespace(candidates=lambda: [minimized, auxiliary], last_error="")
    assert startup._chatgpt_session_pids(detector) == FIRST_SESSION
    detector.candidates = lambda: [auxiliary]
    assert startup._chatgpt_session_pids(detector) == NO_WINDOWS
    detector.last_error = "EnumWindows failed"
    assert startup._chatgpt_session_pids(detector) is None


def test_registration_only_controls_the_chatgpt_watcher(monkeypatch, memory_registry):
    original = memory_registry.copy()
    watcher = [r"C:\Program Files\ThoughtSprite\ThoughtSpriteDesktop.exe", "--watch-chatgpt"]
    launches = []
    monkeypatch.setattr(startup, "_startup_commands", lambda: (watcher, []))
    monkeypatch.setattr(startup, "_spawn", launches.append)

    startup.set_chatgpt_startup(True)
    assert launches == [watcher]
    assert startup._registered_command() == subprocess.list2cmdline(watcher)
    assert memory_registry["ThoughtSpriteDesktop"] == original["ThoughtSpriteDesktop"]

    startup.set_chatgpt_startup(False)
    startup.set_chatgpt_startup(False)
    assert startup._registered_command() is None
    assert memory_registry == original


@pytest.mark.parametrize("previous", (None, "previous watcher command"))
def test_failed_watcher_launch_restores_previous_registration(previous, monkeypatch, memory_registry):
    if previous is not None:
        memory_registry[startup.RUN_VALUE] = previous, startup.winreg.REG_SZ
    before = memory_registry.copy()
    monkeypatch.setattr(startup, "_startup_commands", lambda: (["watcher.exe"], []))

    def fail_to_launch(_):
        raise OSError("watcher process could not start")

    monkeypatch.setattr(startup, "_spawn", fail_to_launch)
    with pytest.raises(OSError, match="watcher process could not start"):
        startup.set_chatgpt_startup(True)
    assert memory_registry == before


def test_registered_watcher_starts_the_companion_in_silent_mode(monkeypatch):
    watcher = ["ThoughtSpriteDesktop.exe", "--watch-chatgpt"]
    companion = ["ThoughtSpriteDesktop.exe", "--from-chatgpt"]
    launches = []
    minimized = SimpleNamespace(pid=41, kind="main", visible=False)
    monkeypatch.setattr(startup, "_startup_commands", lambda: (watcher, companion))
    monkeypatch.setattr(startup, "_registered_command", lambda: None if launches else subprocess.list2cmdline(watcher))
    monkeypatch.setattr(startup, "_session_mutex", lambda: nullcontext(True))
    monkeypatch.setattr(startup, "ChatGPTWindowDetector",
                        lambda: SimpleNamespace(candidates=lambda: [minimized], last_error=""))
    monkeypatch.setattr(startup, "_spawn", launches.append)
    monkeypatch.setattr(startup, "time", SimpleNamespace(sleep=lambda _: None))

    assert startup.watch_chatgpt() == 0
    assert launches == [companion]


def test_native_session_mutex_blocks_competing_watcher_and_can_be_released():
    name = rf"Local\ThoughtSpriteStartupTest.{uuid4().hex}"

    def try_lock():
        with startup._session_mutex(name=name, timeout_ms=0) as owned:
            return owned

    with ThreadPoolExecutor(max_workers=1) as other_thread:
        with startup._session_mutex(name=name, timeout_ms=0) as owned:
            assert owned
            assert other_thread.submit(try_lock).result(timeout=3) is False
        assert other_thread.submit(try_lock).result(timeout=3) is True


def test_native_process_launch_preserves_arguments_with_spaces(tmp_path):
    marker = tmp_path / "app launch marker.txt"
    script = "import pathlib, sys; pathlib.Path(sys.argv[1]).write_text(sys.argv[2])"
    startup._spawn((sys.executable, "-c", script, str(marker), "launch argv ok"))
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if marker.exists() and marker.read_text() == "launch argv ok":
            return
        time.sleep(0.02)
    pytest.fail("The native process did not receive the intended startup arguments")
