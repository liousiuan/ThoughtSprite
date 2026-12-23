from src.avatar.companion import Companion
from src.avatar.personality import PROFILES, SPECIAL
import pytest

FACE = (100, 100, 32)


def test_pointer_jitter_near_face_does_not_turn_head():
    actor = Companion(0)
    for index in range(1, 20):
        step(actor, index * .05, point=(100 + (-1)**index * 3, 102))
        assert actor.head == actor.gaze == (0., 0.)


@pytest.mark.parametrize("name", PROFILES)
def test_personality_interrupts_and_cooldown(name):
    c = Companion(0, name)
    start = c.profile.interval
    assert step(c, start, start) == "signature"
    after = c.activity_until + 1
    assert step(c, after, after) not in SPECIAL
    assert step(c, c.next_activity, c.next_activity) == "hobby"
    assert step(c, 90, 90, thinking=True) == "think"
    assert step(c, 92, 92, personality=False) not in SPECIAL
    assert step(c, 310, 310) == "sleep"
    assert step(c, 311) == "stretch"
    for now in (313., 313.1, 313.2):
        c.pulse(now)
    assert step(c, 313.3, thinking=True) == "typing"
    assert step(c, 314.5, thinking=True) == "think"


def test_touch_priority_and_click_sequence():
    c = Companion(0)
    t = c.touch
    assert t.tap("cheek", .1)
    assert step(c, .2, thinking=True) == "pout"
    assert t.tap("body", .3, True)
    assert step(c, .4, thinking=True) == "heart"
    assert t.tap("body", .5)
    assert step(c, .6) == "carry"
    assert t.tap("body", .7, True)
    assert step(c, .8) == "pout"
    assert step(c, 3, thinking=True) == "think"
    assert not t.tap("body", 4.)


def test_touch_drag_and_landing_are_bounded():
    c = Companion(0)
    c.touch.carry(.1, 80)
    assert step(c, .12) == "carry"
    assert c.touch.swing < 0
    c.touch.carry(.16, -50)
    assert step(c, .24) == "carry"
    assert c.touch.swing > 0
    c.touch.drop(.25)
    assert step(c, .45) == "jump-ready"
    assert step(c, .8) is None and c.touch.lift == 0


def test_wing_hover_once_per_entry():
    c = Companion(0)
    t = c.touch
    t.hover("left", .1)
    t.hover("left", .34)
    assert t.action == "left"
    t.update(3)
    t.hover("left", 3)
    assert not t.action
    t.hover("right", 3.1)
    t.hover("right", 3.4)
    assert t.action == "right"


def step(c, now, idle=0, point=(0, 0), **options):
    c.step(now, idle, point, FACE, **options)
    return c.pose


def test_keyboard_priority_and_release():
    c = Companion(0)
    c.pulse(.01)
    c.pulse(.08)
    assert step(c, .1, thinking=True) == "think"
    c.pulse(.2)
    assert step(c, .21, thinking=True) == "typing"
    assert step(c, .31, thinking=True, typing=False) == "think"
    assert step(c, .32, thinking=True) == "typing"
    assert step(c, 1.2, thinking=True) == "think"
    assert step(c, 1.5) is None
    assert sum(w for _, w in c.frames()) == 1


def test_sleep_and_wake():
    c = Companion(0)
    assert step(c, 60, 60) == "read"
    assert step(c, 301, 301) == "sleep"
    assert step(c, 900, 900) == "sleep"
    assert step(c, 901) == "stretch"
    assert step(c, 903) is None
    assert step(c, 1300, 397, thinking=True) == "think"
    assert step(c, 1301, 398, sleep=False) != "sleep"
    c.preview("sleep", 1302)
    assert step(c, 1303) == "sleep"
    assert step(c, 1306.1) == "stretch"


def test_background_task_interrupts_sleep_without_user_input():
    c = Companion(0)
    assert step(c, 600, 600) == "sleep"
    assert step(c, 601, 601, thinking=True) == "think"
    assert step(c, 604, 604) == "sleep"


@pytest.mark.parametrize("name", PROFILES)
def test_head_lags_eyes_and_returns_without_snapping(name):
    c = Companion(0, name)
    step(c, .05, point=(180, 40))
    assert 0 < c.head[0] < c.gaze[0]
    assert c.gaze[1] < c.head[1] < 0
    for i in range(2, 21):
        step(c, .05*i, point=(180, 40))
    assert c.head == pytest.approx((.8, -.6), abs=.02)
    step(c, 1.05, point=(500, 100))
    assert 0 < c.gaze[0] < c.head[0] < .8
    for i in range(22, 44):
        step(c, .05*i, point=(500, 100))
    assert c.head == pytest.approx((0., 0.), abs=.005)


def test_gaze_blink_and_pet_reversal():
    c = Companion(0)
    step(c, .1, point=(165, 100))
    assert c.gaze[0] > .5
    step(c, .3, point=(800, 100))
    assert c.gaze[0] < .3
    for i, x in enumerate((83, 90, 101, 112, 100)):
        step(c, .5 + i * .04, point=(x, 79))
    assert c.pet_until > 1
    step(c, .85)
    assert c.joy > .7
    step(c, 2.5)
    c.blink_at = 3
    step(c, 3.08)
    assert c.lid > .95
    step(c, 3.35)
    assert c.lid < .1


def test_all_companion_frames_and_overlay_lifecycle(tmp_path):
    # Keep Qt's STA initialization separate from UIA tests that require MTA.
    import subprocess
    import sys
    from pathlib import Path
    subprocess.run([sys.executable, "-c",
                    "import runpy,sys,pathlib; runpy.run_path(sys.argv[1])['_exercise'](pathlib.Path(sys.argv[2]))",
                    str(Path(__file__).resolve()), str(tmp_path)], check=True, timeout=25)


def _exercise(tmp_path):
    import ctypes
    from ctypes import wintypes as wt
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import QApplication
    from src.avatar.characters import CharacterRegistry
    from src.avatar.companion_art import POSES, pose_frame, tapping
    from src.services.settings import ROOT, Settings
    from src.ui.overlay_window import AvatarOverlay

    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(str(tmp_path / "test.ini"), QSettings.Format.IniFormat))
    root = ROOT / "assets/characters"
    registry = CharacterRegistry(root / "frost_dragon")
    from src.avatar.companion_art import expression, eyes
    for level in (1, 2):
        form = registry[level]
        actor = Companion(0)
        # Neutral expressions preserve the painted eyes pixel for pixel.
        assert expression(form.image, level, actor, 1).toImage() == form.image.toImage()
        lx, ly, rx, ry, *_ = eyes("chatgpt", level)
        for x, y in ((lx, ly), (rx, ry)):
            iris = form.image.toImage().pixelColor(x, y)
            assert iris.alpha() > 230 and iris.blue() > iris.red()
        actor.lid = 1.
        assert expression(form.image, level, actor, 1).toImage() != form.image.toImage()
        assert len(form.poses) == 12
    window = AvatarOverlay(app, registry, settings)
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.resize(302, 364)
    window.show()
    try:
        stage = window.stage
        assert window.listening and stage.companion
        # Exercise only our own window's notification path, with no keyboard data.
        post = ctypes.WinDLL("user32").PostMessageW
        post.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        for _ in range(3):
            assert post(int(window.winId()), 0x00FF, 1, 0)
            app.processEvents()
        assert stage.companion.pulses == 3
        _gestures(window, app)
        for level in range(1, 7):
            stage.set_level(level, False)
            for key in POSES + SPECIAL:
                frame, ratio = pose_frame(registry.companion_dir, level, key, registry[level].pivot[1])
                assert frame.image.hasAlphaChannel() and ratio > 0
                if key == "typing":
                    assert tapping(frame.image, level, 1).toImage() != tapping(frame.image, level, -1).toImage()
                stage.companion.pose = key
                assert not stage.grab().isNull()
        settings.set("sync_typing", False)
        window.configure()
        assert not window.listening and stage.companion
        settings.set("sync_typing", True)
        window.configure()
        assert window.listening
        for name in ("claude", "grok", "deepseek", "gemini"):
            pack = CharacterRegistry(root / name)
            stage.set_registry(pack)
            assert window.listening and stage.companion.character == name
            assert stage.companion.pose is None and stage.companion.touch.action is None
            window.sync_demos()
            assert tuple(a.text() for a in window.special_demos) == PROFILES[name].activities
            _gestures(window, app)
            from src.avatar.companion_art import hands_for, expression, flutter
            from src.avatar.personality import EDGES
            for level in range(1,7):
                stage.set_level(level, False)
                form = pack[level]
                actor = stage.companion
                actor.touch.play("right", 0)
                actor.touch.update(.09)
                assert flutter(form.image, level, actor.touch, EDGES[name]).toImage() != form.image.toImage()
                actor.lid = 1.
                closed = expression(form.image, level, actor, 1.)
                actor.lid = 0.
                assert closed.toImage() != expression(form.image, level, actor, 1.).toImage()
                seen = set()
                for key in POSES + SPECIAL:
                    frame, ratio = pose_frame(pack.companion_dir, level, key, form.pivot[1])
                    assert frame.image.hasAlphaChannel() and ratio > 0
                    assert frame.image.cacheKey() not in seen
                    seen.add(frame.image.cacheKey())
                    if key == "typing":
                        hands = hands_for(name, level)
                        assert tapping(frame.image, level, 1, hands).toImage() != tapping(frame.image, level, -1, hands).toImage()
                    actor.pose, actor.mix = key, 1.
                    assert not stage.grab().isNull()
        stage.set_registry(registry)
        assert window.listening
        settings.set("low_power", True)
        window.configure()
        assert not window.listening and not stage.companion
    finally:
        window.hide()
        window.deleteLater()


def _gestures(window, app):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from src.avatar.companion_art import eyes
    from src.avatar.personality import EDGES
    from src.avatar.touch import WINGS

    stage = window.stage
    for level in range(1, 7):
        stage.set_level(level, False)
        lx, ly, rx, ry, *_ = eyes(stage.registry.character, level)
        def local(x, y):
            a, b = stage.registry[stage.level].pivot
            return stage.anchor() + QPointF(x-a, y-b) * stage.sprite_scale()
        assert stage.touch_zone(local((lx+rx)/2, (ly+ry)/2 - 10)) == "cheek"
        root, top, bottom = EDGES.get(stage.registry.character, WINGS)[level-1]
        assert any(stage.touch_zone(local(x, y)) == "left" for x in range(10, root, 6)
                   for y in range(top, bottom, 6))
    stage.set_level(1, False)
    left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    lx, ly, rx, ry, *_ = eyes(stage.registry.character, 1)
    point = stage.pos().toPointF() + local((lx+rx)/2, (ly+ry)/2)
    original = window.settings["offset_x"]
    def send(kind, pos, button=left, buttons=left):
        app.sendEvent(window, QMouseEvent(kind, pos, window.mapToGlobal(pos), button, buttons,
                                          Qt.KeyboardModifier.NoModifier))
    send(QEvent.Type.MouseButtonPress, point)
    send(QEvent.Type.MouseButtonRelease, point, left, none)
    assert stage.companion.touch.action == "pout"
    send(QEvent.Type.MouseButtonDblClick, point)
    send(QEvent.Type.MouseButtonRelease, point, left, none)
    assert stage.companion.touch.action == "heart" and not window.awakening.busy
    send(QEvent.Type.MouseButtonPress, point)
    end = point + QPointF(52, -18)
    send(QEvent.Type.MouseMove, end, none)
    assert stage.companion.touch.action == "carry" and not window.awakening.busy
    send(QEvent.Type.MouseButtonRelease, end, left, none)
    assert stage.companion.touch.action == "landing"
    assert window.settings["offset_x"] == original + 52
