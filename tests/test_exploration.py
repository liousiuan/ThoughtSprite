from pathlib import Path
import sys
import subprocess
from PySide6.QtCore import QPoint, QRect
from src.ui.exploration import coast, glide, bound


def test_negative_display_and_arc():
    area = QRect(-1920,-100,1920,1040)
    home = QRect(-1700,150,300,340)
    assert bound(QPoint(-5000,-200), home, area) == area.topLeft()
    assert bound(QPoint(5,900),home,area) == QPoint(-300,600)
    a,b = home.topLeft(), QPoint(-500,150)
    assert glide(a,b,0,80) == a
    assert glide(a,b,1,80) == b
    assert glide(a,b,.5,80) == QPoint(-1100,70)


def test_inertia_bounces_and_loses_speed():
    x,v = coast(98,900,100,.02)
    assert x == 100 and -300 < v < 0
    for _ in range(100):
        x,v = coast(x,v,100,.016)
        assert 0 <= x <= 100
    assert abs(v)<1


def test_all_travel_poses_and_return(tmp_path):
    subprocess.run([sys.executable, "-c", "import runpy,sys;runpy.run_path(sys.argv[1])['desktop'](sys.argv[2])",
                    str(Path(__file__).resolve()), str(tmp_path/"roam.ini")], check=True, timeout=45)


def desktop(path):
    sys.coinit_flags=0
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QSettings
    from src.core.application import Application
    from src.services.settings import Settings
    from src.avatar.characters import CHARACTER_OPTIONS
    from src.avatar.companion_art import TRAVEL,pose_frame
    from src.ui import exploration
    app=QApplication([])
    settings=Settings(QSettings(path,QSettings.Format.IniFormat))
    c=Application(app,settings,track=False)
    o=c.overlay
    e=o.exploration
    try:
        app.processEvents()
        assert settings["roaming"]=="fixed"
        for name in CHARACTER_OPTIONS:
            c.select_character(name)
            stage=o.stage
            for level in range(1,7):
                stage.set_level(level,False)
                images=set()
                for key in TRAVEL:
                    entry=pose_frame(stage.registry.companion_dir,level,key,stage.registry[level].pivot[1])
                    assert entry,(name,level,key)
                    images.add(entry[0].image.cacheKey())
                    stage.trip=key
                    assert stage.current_pose()[0]==((key,1.),)
                    assert not stage.grab().isNull()
                assert len(images)==4
                stage.trip=None
        baseline=o.pos()
        for key in TRAVEL:
            e.start(key,True)
            assert e.phase
            e.started-=e.duration+.01
            e.tick()
            assert o.stage.trip==key
            assert e.area.contains(o.geometry())
            c.refresh_display()
            assert o.pos()==e.end
            e.started-=e.duration+e.hold+1
            e.tick()
            assert not e.phase and o.pos()==baseline
        settings.set("roaming","free")
        exploration.idle_seconds=lambda:20
        e.next=0
        o.stage.companion.pose=None
        e.tick()
        assert e.phase
        e.finish()
        e.sample=(QPoint(),exploration.monotonic())
        e.velocity=(-900,0)
        e.release()
        assert e.phase=="coast"
        for _ in range(40):
            if e.phase:
                e.inertia(e.last+.03)
        assert not e.phase and settings["offset_x"] < 0
        pos=o.pos()
        c.refresh_display()
        assert pos==o.pos()
    finally:
        c.close()
