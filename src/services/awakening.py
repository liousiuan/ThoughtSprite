from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass
from enum import StrEnum, auto
from threading import Thread
from time import monotonic
from typing import TYPE_CHECKING, Callable

from PySide6.QtCore import QObject, Qt, QTimer, Signal

if TYPE_CHECKING:
    from src.services.optimization import OptimizationResult


class AwakeningPhase(StrEnum):
    IDLE = auto()
    CHARGING = auto()
    AWAKENING = auto()
    ASCENDING = auto()
    OPTIMIZING = auto()
    COMPLETED = auto()
    RETURNING = auto()


@dataclass(frozen=True)
class AwakeningFrame:
    phase: AwakeningPhase
    progress: float
    time: float
    success: bool | None
    energy: float


DURATIONS = {
    AwakeningPhase.CHARGING: 0.8,
    AwakeningPhase.AWAKENING: 0.8,
    AwakeningPhase.ASCENDING: 0.9,
    AwakeningPhase.OPTIMIZING: 0.72,
    AwakeningPhase.COMPLETED: 2.0,
    AwakeningPhase.RETURNING: 0.9,
}
CANCEL_DURATION = 0.28


def _failed_result() -> OptimizationResult:
    from src.services.optimization import OptimizationResult

    return OptimizationResult("未完成优化检查", ("检查过程中遇到错误，未取得可确认的结果。",), False)


def _perform_operation(operation, request, future):
    # The worker owns only Python data. It can finish after the window or Qt is gone.
    try:
        if operation is None:
            from src.services.optimization import optimize

            operation = optimize
        result = operation(*request)
    except Exception:
        result = _failed_result()
    future.set_result(result)


class Awakening(QObject):
    frame = Signal(object)
    result = Signal(object)
    finished = Signal()

    def __init__(self, parent: QObject, operation: Callable[[bool, bool], OptimizationResult] | None = None):
        super().__init__(parent)
        self._operation = operation
        self._timer = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._phase = AwakeningPhase.IDLE
        self._started = self._phase_started = 0.0
        self._request = False, False
        self._task: Future[OptimizationResult] | None = None
        self._success: bool | None = None
        self._return_energy = 0.0

    @property
    def phase(self) -> AwakeningPhase:
        return self._phase

    @property
    def busy(self) -> bool:
        return self._phase is not AwakeningPhase.IDLE or (self._task is not None and not self._task.done())

    def press(self, clean_temp: bool, measure: bool) -> bool:
        if self.busy:
            return False
        now = monotonic()
        self._task = None
        self._request = clean_temp, measure
        self._started = now
        self._set_phase(AwakeningPhase.CHARGING, now)
        self._timer.start()
        self._publish(now)
        return True

    def release(self) -> None:
        if self._phase is not AwakeningPhase.CHARGING:
            return
        now = monotonic()
        progress = self._progress(now)
        if progress >= 1:
            # A late timer event must not turn a completed charge into a cancellation.
            self._set_phase(AwakeningPhase.AWAKENING, now)
            self._publish(now)
        else:
            self._return_from_charge(now, progress)

    def cancel_charge(self) -> None:
        """End a cancelled gesture before any takeoff phase is entered."""
        if self._phase is AwakeningPhase.CHARGING:
            now = monotonic()
            self._return_from_charge(now, self._progress(now))

    def reset(self) -> None:
        if self._phase is not AwakeningPhase.IDLE:
            self._idle()

    def _return_from_charge(self, now: float, energy: float) -> None:
        self._return_energy = energy
        self._set_phase(AwakeningPhase.RETURNING, now)
        self._publish(now)

    def _set_phase(self, phase: AwakeningPhase, now: float) -> None:
        self._phase = phase
        self._phase_started = now

    def _progress(self, now: float) -> float:
        duration = DURATIONS.get(self._phase)
        if self._phase is AwakeningPhase.RETURNING and self._success is None:
            duration = CANCEL_DURATION
        return min(1.0, (now - self._phase_started) / duration) if duration else 0.0

    def _publish(self, now: float) -> None:
        if self._phase is AwakeningPhase.IDLE:
            self.frame.emit(AwakeningFrame(self._phase, 0.0, 0.0, None, 0.0))
            return
        progress = self._progress(now)
        energy = 1.0
        if self._phase is AwakeningPhase.CHARGING:
            energy = progress
        elif self._phase is AwakeningPhase.RETURNING:
            energy = self._return_energy
        self.frame.emit(AwakeningFrame(self._phase, progress, now - self._started, self._success, energy))

    def _idle(self) -> None:
        self._timer.stop()
        self._phase = AwakeningPhase.IDLE
        self._success = None
        self._return_energy = 0.0
        if self._task is not None and self._task.done():
            self._task = None
        self._publish(self._phase_started)

    def _launch(self) -> None:
        self._task = Future()
        worker = Thread(target=_perform_operation, args=(self._operation, self._request, self._task),
                        name="ThoughtSprite optimization", daemon=True)
        try:
            worker.start()
        except (RuntimeError, OSError):
            self._task.set_result(_failed_result())

    def _tick(self) -> None:
        now = monotonic()
        phase = self._phase
        if phase is AwakeningPhase.OPTIMIZING:
            if self._task.done():
                result = self._task.result()
                self._task = None
                self._success = result.success
                self._set_phase(AwakeningPhase.COMPLETED, now)
                self._publish(now)
                if self._phase is AwakeningPhase.COMPLETED:
                    self.result.emit(result)
                return
        elif self._progress(now) >= 1:
            match phase:
                case AwakeningPhase.CHARGING:
                    self._set_phase(AwakeningPhase.AWAKENING, now)
                case AwakeningPhase.AWAKENING:
                    self._set_phase(AwakeningPhase.ASCENDING, now)
                    self._launch()
                case AwakeningPhase.ASCENDING:
                    self._set_phase(AwakeningPhase.OPTIMIZING, now)
                case AwakeningPhase.COMPLETED:
                    self._return_energy = 1.0
                    self._set_phase(AwakeningPhase.RETURNING, now)
                case AwakeningPhase.RETURNING:
                    self._idle()
                    if self._phase is AwakeningPhase.IDLE:
                        self.finished.emit()
                    return
        self._publish(now)
