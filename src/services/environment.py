"""Read-only environment worker and deterministic edge/cooldown rules."""
import ctypes as ct
import threading
from _ctypes import COMError
from dataclasses import dataclass
from time import localtime, monotonic

from PySide6.QtCore import QObject, Signal, QTimer

from src.adapters import environment as native

SENSORS = frozenset({"power", "cpu", "network", "audio", "night"})
EVENT_SENSOR = {"battery": "power", "plug": "power", "fan": "cpu",
                "online": "network", "offline": "network", "night": "night"}
DEVICE_ERRORS = (COMError, OSError, AttributeError, ImportError, ValueError, TypeError)


@dataclass(frozen=True)
class Sample:
    ac: bool | None = None
    percent: int | None = None
    cpu: int | None = None
    online: bool | None = None
    hour: int = 12


class Rules:
    def __init__(self):
        self.ac = self.online = self.hot_since = None
        self.network_count = 0
        self.candidate = None
        self.next_low = self.next_hot = self.next_night = 0.

    def update(self, s, now):
        events = []
        if s.ac is not None:
            if self.ac is False and s.ac:
                events.append("plug")
            self.ac = s.ac
        if s.ac or (s.percent is not None and s.percent > 23):
            self.next_low = 0.
        if s.ac is False and s.percent is not None and s.percent <= 20 and now >= self.next_low:
            events.append("battery")
            self.next_low = now + 900
        if s.cpu is None or s.cpu < 85:
            self.hot_since = None
        elif self.hot_since is None:
            self.hot_since = now
        elif now - self.hot_since >= 15 and now >= self.next_hot:
            events.append("fan")
            self.next_hot = now + 120
        if s.online is None or s.online == self.online:
            self.network_count = 0
        else:
            if self.candidate != s.online:
                self.network_count = 0
            self.candidate = s.online
            self.network_count += 1
            if self.network_count >= 3:
                if self.online is not None or not s.online:
                    events.append("online" if s.online else "offline")
                self.online = s.online
                self.network_count = 0
        if s.hour >= 23 or s.hour < 6:
            if now >= self.next_night:
                events.append("night")
                self.next_night = now + 3600
        else:
            self.next_night = 0.
        return events


class Rhythm:
    """Require sustained output, then follow peaks with a short release."""
    def __init__(self):
        self.since = self.last = None
        self.active = False
        self.energy = 0.

    def update(self, peak, now):
        if peak is None or (self.last is not None and now - self.last > .8):
            self.__init__()
        if peak is not None and peak > .008:
            if self.since is None:
                self.since = now
            self.last = now
            self.active = now - self.since >= 1.4
        self.energy = max(self.energy * .69, min(1., (peak or 0.) ** .5 * 1.6))
        return self.energy if self.active else 0.


class EnvironmentWorker(QObject):
    sample = Signal(object)
    audio = Signal(object)
    def __init__(self):
        super().__init__()
        self.options = frozenset()
        self.stop = threading.Event()
        self.changed = threading.Event()
        self.thread = threading.Thread(target=self.run, name="ThoughtSprite environment", daemon=True)
        self.thread.start()

    def configure(self, options):
        options = frozenset(options)
        if options != self.options:
            self.options = options
            self.changed.set()

    def close(self):
        self.stop.set()
        self.changed.set()
        self.thread.join(timeout=2)

    def run(self):
        ole = ct.windll.ole32
        init = ole.CoInitializeEx(None, 0) in (0, 1)
        meter = network = previous = None
        try:
            next_sample = next_device = 0.
            while not self.stop.is_set():
                self.changed.clear()
                options = self.options
                now = monotonic()
                if "audio" not in options:
                    meter = None
                    next_device = 0.
                if "network" not in options:
                    network = None
                if not options:
                    previous = None
                    if not self.stop.is_set():
                        self.changed.wait()
                    continue
                if now >= next_sample:
                    next_sample = now + 1.
                    ac, percent = native.battery() if "power" in options else (None, None)
                    current = native.counters() if "cpu" in options else None
                    cpu = native.cpu_load(previous, current)
                    previous = current
                    online = None
                    if "network" in options and init:
                        try:
                            if network is None:
                                network = native.connectivity()
                            online = bool(network.IsConnectedToInternet)
                        except DEVICE_ERRORS:
                            network = None
                    hour = localtime().tm_hour if "night" in options else 12
                    self.sample.emit(Sample(ac, percent, cpu, online, hour))
                if "audio" in options and init:
                    peak = None
                    try:
                        if now >= next_device:
                            next_device = now + 12.
                            meter = native.output_meter()
                        if meter is not None:
                            peak = meter.GetPeakValue()
                    except DEVICE_ERRORS:
                        meter = None
                    self.audio.emit(peak)
                if not self.stop.is_set():
                    self.changed.wait(.08 if "audio" in options else 1.)
        finally:
            meter = network = None
            if init:
                ole.CoUninitialize()


class Environment(QObject):
    def __init__(self, controller):
        super().__init__(controller)
        self.controller = controller
        self.overlay = controller.overlay
        self.settings = controller.settings
        self.worker = EnvironmentWorker()
        self.worker.sample.connect(self.on_sample)
        self.worker.audio.connect(self.on_audio)
        self.rules, self.rhythm = Rules(), Rhythm()
        self.last_wake = -100.
        self.pending_wake = False
        self.timer = QTimer(self, interval=750)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.overlay.resumed.connect(self.wake)
        self.status = "等待读数"
        self.audio_available = None

    def refresh(self):
        o = self.overlay
        quiet = (self.settings["env_fullscreen"] and self.settings["enabled"] and
                 not o.awakening.busy and o.drag is None and native.fullscreen(int(o.winId())))
        if quiet != o.fullscreen_quiet:
            o.fullscreen_quiet = quiet
            self.controller.refresh_display()
        active = o.isVisible() and o.stage.companion is not None and self.settings["environment"]
        if active and self.pending_wake:
            if self.settings["env_resume"] and monotonic() - self.last_wake < 180:
                o.stage.companion.ambience.offer("resume", monotonic())
            self.pending_wake = False
        opts = {k for k in SENSORS if active and self.settings["env_" + k]}
        if opts != self.worker.options:
            if "cpu" not in opts:
                self.rules.hot_since = None
            if "network" not in opts:
                self.rules.network_count = 0
            if "audio" not in opts:
                self.rhythm = Rhythm()
                self.audio_available = None
                if o.stage.companion:
                    o.stage.companion.ambience.energy = 0.
            self.worker.configure(opts)
        if not opts:
            self.report("感知已暂停，或未启用检测项")

    def report(self, status):
        self.status = status
        window = self.controller.windows.get("settings")
        if window and window.isVisible():
            window.environment_status.setText(status)

    def wake(self):
        now = monotonic()
        if now - self.last_wake < 5:
            return
        self.last_wake = now
        self.rules.hot_since = None
        if self.settings["environment"] and self.settings["env_resume"]:
            self.pending_wake = True

    def on_audio(self, peak):
        actor = self.overlay.stage.companion
        if actor and "audio" in self.worker.options:
            self.audio_available = peak is not None
            actor.ambience.energy = self.rhythm.update(peak, monotonic())

    def on_sample(self, s):
        actor = self.overlay.stage.companion
        opts = self.worker.options
        if not opts or not actor:
            return
        now = monotonic()
        for event in self.rules.update(s, now):
            if EVENT_SENSOR[event] in opts:
                title = f"电量 {s.percent}% · 记得充电" if event == "battery" else ""
                if event == "fan":
                    title = f"CPU {s.cpu}% · 持续高负载"
                actor.ambience.offer(event, now, title)
        lines = []
        if "power" in opts:
            lines.append(f"电量 {s.percent}%" if s.percent is not None else "无电池读数")
        if "cpu" in opts:
            lines.append(f"CPU {s.cpu}%" if s.cpu is not None else "CPU 等待采样")
        if "network" in opts:
            lines.append({None:"网络未知", True:"已联网", False:"离线"}[s.online])
        if "audio" in opts:
            lines.append("音频律动中" if self.rhythm.active else "音频待机" if self.audio_available else "无音频读数")
        if "night" in opts:
            lines.append("深夜" if s.hour >= 23 or s.hour < 6 else "日间")
        self.report(" · ".join(lines))

    def close(self):
        self.timer.stop()
        self.worker.configure(())
        self.worker.close()
