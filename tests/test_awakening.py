from threading import Event, get_ident

import pytest
from PySide6.QtCore import QObject, Signal
from shiboken6 import delete

from src.services import awakening, optimization
from src.services.awakening import Awakening, AwakeningPhase as Phase


class ManualTimer(QObject):
    timeout = Signal()

    def __init__(self, parent, **_options):
        super().__init__(parent)
        self.active = False

    def start(self):
        self.active = True

    def stop(self):
        self.active = False


class Clock:
    now = 0.0

    def advance(self, controller, seconds, *, dispatch=True):
        self.now += seconds
        if dispatch and controller._timer.active:
            controller._timer.timeout.emit()


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(awakening, "monotonic", lambda: clock.now)
    monkeypatch.setattr(awakening, "QTimer", ManualTimer)
    return clock


def reach_ascent(controller, clock):
    assert controller.press(True, False)
    clock.advance(controller, 0.81)
    assert controller.phase is Phase.AWAKENING
    clock.advance(controller, 0.81)
    assert controller.phase is Phase.ASCENDING


def test_early_release_preserves_partial_energy_until_idle(clock):
    parent = QObject()
    operations, frames, finished = [], [], []
    controller = Awakening(parent, lambda *request: operations.append(request))
    controller.frame.connect(frames.append)
    controller.finished.connect(lambda: finished.append(controller.phase))

    assert controller.press(True, True)
    assert not controller.press(False, False)
    clock.advance(controller, 0.40)
    assert frames[-1].phase is Phase.CHARGING
    assert frames[-1].progress == pytest.approx(0.50)
    controller.release()
    assert frames[-1].phase is Phase.RETURNING
    assert frames[-1].energy == pytest.approx(0.50)
    assert frames[-1].success is None
    clock.advance(controller, 0.10)
    assert frames[-1].phase is Phase.RETURNING
    assert 0 < frames[-1].progress < 1
    clock.advance(controller, 0.20)
    assert frames[-1].phase is Phase.IDLE
    assert frames[-1].time == frames[-1].energy == 0
    assert finished == [Phase.IDLE] and not controller.busy
    assert not operations


def test_gesture_cancellation_does_not_commit_when_the_timer_is_late(clock):
    parent = QObject()
    operations, frames = [], []
    controller = Awakening(parent, lambda *request: operations.append(request))
    controller.frame.connect(frames.append)
    assert controller.press(True, True)
    clock.advance(controller, 0.81, dispatch=False)

    controller.cancel_charge()
    assert frames[-1].phase is Phase.RETURNING and frames[-1].success is None
    clock.advance(controller, 0.30)
    assert controller.phase is Phase.IDLE and not controller.busy
    assert not operations


def test_release_after_threshold_commits_before_late_timer_and_fast_result_waits(clock, monkeypatch):
    parent = QObject()
    observed, requested = [], []
    expected = optimization.OptimizationResult("检查已完成", (), True)

    def worker(clean_temp, measure):
        requested.append((clean_temp, measure, get_ident()))
        return expected

    monkeypatch.setattr(optimization, "optimize", worker)
    controller = Awakening(parent)
    controller.result.connect(lambda result: observed.append((controller.phase, result)))
    assert controller.press(True, False)
    clock.advance(controller, 0.81, dispatch=False)
    controller.release()
    assert controller.phase is Phase.AWAKENING and not requested
    controller.cancel_charge()
    controller.release()
    clock.advance(controller, 0.81)
    assert controller.phase is Phase.ASCENDING
    assert controller._task.result(timeout=3) is expected
    [(clean_temp, measure, worker_id)] = requested
    assert (clean_temp, measure) == (True, False)
    assert worker_id != get_ident()
    clock.advance(controller, 0.5)
    assert not observed and controller.phase is Phase.ASCENDING
    clock.advance(controller, 0.41)
    assert not observed and controller.phase is Phase.OPTIMIZING
    clock.advance(controller, 0.01)
    assert observed == [(Phase.COMPLETED, expected)]
    clock.advance(controller, 1.99)
    assert controller.phase is Phase.COMPLETED
    clock.advance(controller, 0.02)
    assert controller.phase is Phase.RETURNING
    clock.advance(controller, 0.89)
    assert controller.phase is Phase.RETURNING
    clock.advance(controller, 0.02)
    assert controller.phase is Phase.IDLE and not controller.busy


def test_waits_aloft_for_worker_and_surfaces_failure_once(clock):
    parent = QObject()
    started, release = Event(), Event()
    frames, results = [], []

    def worker(_clean_temp, _measure):
        started.set()
        release.wait(3)
        raise OSError("private diagnostic details")

    controller = Awakening(parent, worker)
    controller.frame.connect(frames.append)
    controller.result.connect(results.append)
    reach_ascent(controller, clock)
    assert started.wait(3)
    try:
        clock.advance(controller, 0.91)
        clock.advance(controller, 4)
        assert controller.phase is Phase.OPTIMIZING and not results and controller.busy
    finally:
        release.set()
    controller._task.result(timeout=3)
    clock.advance(controller, 0.01)
    clock.advance(controller, 0.20)
    assert frames[-1].phase is Phase.COMPLETED and frames[-1].success is False
    assert len(results) == 1 and results[0].success is False
    assert "private diagnostic details" not in repr(results[0])


def test_reset_keeps_worker_guard_and_discards_hidden_result(clock):
    parent = QObject()
    release = Event()
    observed = []
    expected = optimization.OptimizationResult("检查已完成", (), True)

    def worker(_clean_temp, _measure):
        release.wait(3)
        return expected

    controller = Awakening(parent, worker)
    controller.result.connect(observed.append)
    reach_ascent(controller, clock)
    detached = controller._task
    try:
        controller.reset()
        assert controller.phase is Phase.IDLE and controller.busy
        assert not controller._timer.active
        assert not controller.press(False, True)
    finally:
        release.set()
    assert detached.result(timeout=3) is expected
    assert not controller.busy
    assert controller.press(False, True) and not observed
    assert controller.phase is Phase.CHARGING


def test_worker_can_finish_after_qt_parent_destruction(clock):
    parent = QObject()
    release = Event()
    expected = optimization.OptimizationResult("检查已完成", (), True)

    def worker(_clean_temp, _measure):
        release.wait(3)
        return expected

    controller = Awakening(parent, worker)
    reach_ascent(controller, clock)
    detached = controller._task
    try:
        delete(parent)
    finally:
        release.set()
    assert detached.result(timeout=3) is expected
