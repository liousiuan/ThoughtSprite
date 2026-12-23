"""Packaged Windows smoke checks, loaded only for --self-test."""
import threading

from PySide6.QtCore import QTimer

from src.avatar.characters import CHARACTER_OPTIONS, DEFAULT_CHARACTER
from src.avatar.companion import Companion
from src.avatar.companion_art import ALL_POSES, eyes, expression, pose_frame
from src.services.awakening import AwakeningFrame, AwakeningPhase
from src.services.optimization import optimize
from src.services.environment import EnvironmentWorker, SENSORS


def check_pack(pack):
    required = ({"think", "wave", "cheer"} if pack.character == DEFAULT_CHARACTER else
                {"wave", "jump-tuck", "think", "turn-back", "bow", "wings-open"})
    if not pack.companion_dir:
        return False
    actor = Companion(0, pack.character)
    for level, form in pack.forms.items():
        if not form.image.hasAlphaChannel() or not required <= form.poses.keys():
            return False
        actor.head = (-.8, -.6)
        left = expression(form.image, level, actor, 1.).toImage()
        actor.head = (.8, .6)
        right = expression(form.image, level, actor, 1.).toImage()
        _, ly, _, ry, _, _, r = eyes(pack.character, level)
        hair = int(min(ly, ry) - .36 * r)
        body = int(max(ly, ry) + 1.1 * r)
        if (left.copy(0, 0, left.width(), hair) == right.copy(0, 0, right.width(), hair)
                or left.copy(0, body, left.width(), left.height()-body)
                != right.copy(0, body, right.width(), right.height()-body)):
            return False
        if not all(pose_frame(pack.companion_dir, level, key, form.pivot[1]) for key in ALL_POSES):
            return False
    return True


def run_self_test(app, controller, report_path):
    window = controller.show_showcase()
    settings_window = controller.show_settings()
    controller.dialogue.open_profile()
    controller.show_diagnostics()
    controller.manual(6)
    uia_result = []
    samples, peaks = [], []
    sensors = EnvironmentWorker()
    sensors.sample.connect(samples.append)
    sensors.audio.connect(peaks.append)
    sensors.configure(SENSORS)

    def check_uia():
        from src.adapters.uia_detector import ReasoningEffortDetector

        try:
            detect = ReasoningEffortDetector(lambda: None)
            detect.close()
            uia_result.append("UI Automation COM")
        except Exception as error:
            uia_result.append(f"UIA failed ({type(error).__name__})")

    uia_thread = threading.Thread(target=check_uia, daemon=True)
    uia_thread.start()

    def report():
        if uia_thread.is_alive():
            QTimer.singleShot(250, report)
            return
        levels_ok = window.stage.level == 6
        try:
            poses_ok = all(check_pack(controller.load_character(name)) for name in CHARACTER_OPTIONS)
        except (ValueError, OSError, KeyError, TypeError):
            poses_ok = False
        stage = window.stage
        standing = stage.grab().toImage()
        stage.set_awakening(AwakeningFrame(AwakeningPhase.AWAKENING, .62, 1.28, None, 1.))
        awakened = stage.grab().toImage()
        stage.set_awakening(None)
        motion_ok = not awakened.isNull() and awakened != standing
        readings_ok = optimize(clean_temp=False, measure=True).success
        sensors.close()
        sampled = any(s.cpu is not None for s in samples)
        network = any(s.online is not None for s in samples)
        audio = any(p is not None for p in peaks)
        dialogue = controller.dialogue
        dialogue.request_chat()
        dialogue.tick()
        speech_ok = (settings_window.stack.currentIndex() == settings_window.profile_index
                     and dialogue.panel.isVisible() and bool(dialogue.panel.details.text()))
        focus = controller.focus
        focus.end()
        focus.start(25)
        focus.toggle()
        focus_ok = focus.clock.paused and controller.overlay.stage.focus is focus.clock
        focus.end()
        complete = (focus_ok and speech_ok and sampled and levels_ok and poses_ok and motion_ok and readings_ok
                    and uia_result == ["UI Automation COM"])
        status = "OK" if complete else "FAILED"
        report_path.write_text(
            f"{status}: five characters with six RGBA forms each, three Qt windows, manual state; "
            f"focus={focus_ok}, dialogue={speech_ok}, gesture poses={poses_ok}, awakening render={motion_ok}, Windows readings={readings_ok}; "
            f"CPU sampled={sampled}, network available={network}, output meter available={audio}; {', '.join(uia_result)}",
            encoding="utf-8")
        app.exit(0 if complete else 1)

    QTimer.singleShot(2600, report)
