from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import QSettings
from src.services.focus import FocusClock

NOW = datetime(2026,12,1,12)


def clock(tmp_path):
    return FocusClock(QSettings(str(tmp_path/"timer.ini"),QSettings.Format.IniFormat))


def test_work_break_and_double_start(tmp_path):
    c = clock(tmp_path)
    assert c.start(5, 3, 0)
    assert not c.start(2, 4, 0)
    c.advance(5, NOW)
    assert c.phase == "trophy" and c.stats(NOW.date()) == [5,1,0]
    c.advance(11,NOW)
    assert c.phase == "tea"
    c.advance(14,NOW)
    assert c.phase == "idle" and c.stats(NOW.date()) == [5,1,0]
    c.start(2,0,14)
    c.advance(16,NOW)
    c.advance(22,NOW)
    assert c.phase == "idle" and c.stats(NOW.date()) == [7,2,0]


def test_paused_time_and_partial_sessions(tmp_path):
    c = clock(tmp_path)
    c.start(60,5,0)
    c.advance(3,NOW)
    c.paused = True
    c.advance(30,NOW)
    c.paused = False
    c.advance(32,NOW)
    c.stop()
    assert c.stats(NOW.date()) == [5,0,0]


def test_midnight_and_streak(tmp_path):
    c = clock(tmp_path)
    c.start(5,0,0)
    c.advance(5,NOW.replace(hour=0,second=2))
    yesterday = NOW.date()-timedelta(days=1)
    assert c.stats(yesterday) == [3,0,0]
    assert c.stats(NOW.date()) == [2,1,0]
    c.row(yesterday)[1] = 2
    assert c.streak(NOW.date()) == 2
    assert c.streak(NOW.date()+timedelta(days=2)) == 0


def test_restart_pause_and_lock(tmp_path):
    c = clock(tmp_path)
    c.start(60,5,0)
    c.advance(3,NOW)
    c.save()
    restored = clock(tmp_path)
    assert restored.paused and restored.left == 57
    restored.paused = False
    restored.advance(1,NOW,True)
    assert restored.paused and restored.left == 57
    restored.paused = False
    restored.advance(999,NOW)
    assert restored.paused and restored.left == 57


def test_desktop_clock(tmp_path):
    subprocess.run([sys.executable,"-c","import runpy,sys;runpy.run_path(sys.argv[1])['desktop'](sys.argv[2])",
                    str(Path(__file__).resolve()), str(tmp_path/"work.ini")], check=True, timeout=45)


def desktop(path):
    sys.coinit_flags=0
    from PySide6.QtWidgets import QApplication
    from src.core.application import Application
    from src.services.settings import Settings
    from src.avatar.characters import CHARACTER_OPTIONS
    from src.avatar.companion_art import pose_frame
    from src.services.focus import ART
    from src.ui import focus as ui
    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(path, QSettings.Format.IniFormat))
    controller = Application(app,settings,track=False)
    f = controller.focus
    o = controller.overlay
    stage = o.stage
    now = [100.]
    ui.monotonic = lambda: now[0]
    try:
        f.open()
        w = controller.windows["settings"]
        app.processEvents()
        assert w.stack.currentIndex() == w.focus_index
        w.length.setValue(1)
        w.go.click()
        assert f.clock.left == 60 and stage.focus is f.clock
        now[0]+=3
        w.go.click()
        assert f.clock.paused and f.clock.left == 57
        now[0]+=20
        w.go.click()
        assert not f.clock.paused
        settings.set("roaming","free")
        o.exploration.start("peek")
        assert not o.exploration.phase
        for name in CHARACTER_OPTIONS:
            controller.select_character(name)
            for level in range(1,7):
                stage.set_level(level,False)
                images=set()
                for key in ART:
                    frame=pose_frame(stage.registry.companion_dir,level,key,stage.registry[level].pivot[1])
                    assert frame,(name,level,key)
                    images.add(frame[0].image.cacheKey())
                    f.preview(key)
                    stage.tick()
                    assert stage.companion.pose == key
                    stage.companion.mix = 1.
                    assert not stage.grab().isNull()
                assert len(images)==3
        for step in [9]*6+[3]:
            now[0]+=step
            f.tick()
        assert f.clock.phase=="trophy" and f.clock.stats(datetime.now().date())[1]==1
        now[0]+=6
        f.tick()
        assert f.clock.phase=="tea"
        f.end()
        assert stage.focus is None
        f.task_done()
        assert f.clock.stats(datetime.now().date())[2]==1
        assert sum(r[0] for r in f.clock.days.values())==60
    finally:
        controller.close()
