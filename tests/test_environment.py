from src.adapters.environment import cpu_load
from src.avatar.ambience import Ambience
from src.avatar.companion import Companion
from src.services.environment import Rules, Sample, Rhythm


def test_power_and_night_cooldowns():
    r = Rules()
    assert not r.update(Sample(), 0)
    assert not r.update(Sample(ac=False), 1)
    assert r.update(Sample(False, 20, hour=23), 2) == ["battery","night"]
    assert not r.update(Sample(False, 18, hour=0), 3)
    assert r.update(Sample(True, 18, hour=1), 4) == ["plug"]
    assert not r.update(Sample(True, 18, hour=3), 5)
    assert r.update(Sample(hour=4), 3700) == ["night"]
    assert not r.update(Sample(hour=6), 7400)


def test_cpu_stays_high_and_recovers():
    assert cpu_load((100, 200), (115, 300)) == 85
    assert cpu_load(None, (10,20)) is None
    assert cpu_load((10,10), (10,10)) is None
    r = Rules()
    for t in range(30):
        assert not r.update(Sample(cpu=90 if t != 14 else 81), t)
    assert r.update(Sample(cpu=85), 30) == ["fan"]
    assert not r.update(Sample(cpu=99), 35)


def test_network_requires_consistent_readings():
    r = Rules()
    for i, value in enumerate((False,False,True,True,True,False,None,False,False)):
        assert not r.update(Sample(online=value), i)
    assert r.update(Sample(online=False), 9) == ["offline"]
    for i in (10,11):
        assert not r.update(Sample(online=True), i)
    assert r.update(Sample(online=True), 12) == ["online"]


def test_rhythm_filters_short_sounds_and_silence():
    r = Rhythm()
    assert r.update(.6, 0) == 0
    assert r.update(0, 1.) == 0
    for tick in range(20):
        value = r.update(.15, 2 + tick*.1)
    assert 0 < value < r.update(.9, 4)
    assert not r.update(0, 5)
    assert not r.update(None, 6)


def test_cues_respect_work_and_supersede_stale_conditions():
    c = Companion(0)
    a = c.ambience
    a.offer("offline", 1)
    c.step(2, 0, (0,0), (0,0,20), thinking=True)
    assert c.pose == "think" and not a.active
    a.offer("online", 3)
    c.step(4, 0, (0,0), (0,0,20))
    assert c.pose == "wave" and a.active == "online"
    a.offer("battery", 5)
    a.offer("plug", 6)
    assert a.step(10, True) == "wave" and a.active == "plug"
    a.offer("night", 11)
    assert a.step(40, True) is None
    a.offer("fan", 41, demo=True)
    assert a.step(42, False) == "fan" and a.caption.startswith("预览")
    assert a.step(48, True) is None


def test_hidden_overlay_retains_completion_order(tmp_path):
    import subprocess
    import sys
    import pathlib
    subprocess.run([sys.executable,"-c",
                    "import runpy,sys,pathlib; runpy.run_path(sys.argv[1])['_windows'](pathlib.Path(sys.argv[2]))",
                    str(pathlib.Path(__file__).resolve()), str(tmp_path)], check=True, timeout=35)


def _windows(tmp_path):
    import sys
    sys.coinit_flags = 0
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    from time import monotonic, sleep
    from src.core.application import Application
    from src.services.settings import Settings
    from src.services.environment import Environment
    from src.ui.codex_work_panel import CodexCardItem
    from src.adapters import environment as native
    from src.avatar.ambience import ART, LABELS
    from src.avatar.companion_art import pose_frame
    from src.avatar.characters import CHARACTER_OPTIONS
    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(str(tmp_path / "env.ini"), QSettings.Format.IniFormat))
    controller = Application(app, settings, track=False)
    o = controller.overlay
    env = controller.environment = Environment(controller)
    try:
        env.refresh()
        samples, peaks = [], []
        env.worker.sample.connect(samples.append)
        env.worker.audio.connect(peaks.append)
        deadline = monotonic() + 6
        while monotonic() < deadline and not (peaks and any(s.cpu is not None for s in samples)):
            app.processEvents()
            sleep(.02)
        assert samples and peaks, (env.worker.options,env.worker.thread.is_alive(),o.isVisible(),o.stage.companion,env.status)
        assert any(s.cpu is not None for s in samples)
        print(samples[-1], peaks[-1])
        env.timer.stop()
        for name in CHARACTER_OPTIONS:
            controller.select_character(name)
            stage = o.stage
            for level in range(1,7):
                stage.set_level(level, False)
                for key in ART:
                    assert pose_frame(stage.registry.companion_dir / f"level-{level:02}.png",level,key,stage.registry[level].pivot[1])
                for key in LABELS:
                    stage.preview_companion(key)
                    stage.tick()
                    assert stage.companion.ambience.active == key
                    assert not stage.grab().isNull()
        native.fullscreen = lambda hwnd: True
        settings.set("env_fullscreen", True)
        assert o.fullscreen_quiet and not o.isVisible()
        panel = o.codex_panel
        panel.configure(("test", ()))
        for title in ("first","second"):
            panel.notify("done", CodexCardItem(title))
        assert len(panel.notices) == 2 and not panel.panel.isVisible()
        native.fullscreen = lambda hwnd: False
        controller.request = __import__("dataclasses").replace(controller.request, activity=True)
        env.refresh()
        assert o.isVisible() and panel.notice[1].title == "first"
        env.wake()
        env.refresh()
        assert "resume" in o.stage.companion.ambience.pending
        settings.set("environment", False)
        assert not env.worker.options
    finally:
        controller.close()
