import argparse
import threading
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="ThoughtSprite Desktop")
    parser.add_argument("--settings", action="store_true", help="open the settings window on launch")
    parser.add_argument("--showcase", action="store_true", help="open the avatar showcase on launch")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--self-test", metavar="REPORT", type=Path, help=argparse.SUPPRESS)
    mode.add_argument("--watch-chatgpt", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--from-chatgpt", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.exit(1, "ThoughtSprite Desktop requires Windows.\n")
    if args.watch_chatgpt:
        from src.services.chatgpt_startup import watch_chatgpt

        return watch_chatgpt()
    sys.coinit_flags = 0

    from PySide6.QtCore import QLockFile, QSettings, QStandardPaths, QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    from src.core.application import Application
    from src.services.settings import Settings

    app = QApplication([sys.argv[0]])
    app.setApplicationName("ThoughtSprite Desktop")
    app.setQuitOnLastWindowClosed(False)
    lock = None
    if not args.self_test:
        location = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
        location.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(location / "instance.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            if not args.from_chatgpt:
                QMessageBox.information(None, "ThoughtSprite Desktop", "ThoughtSprite 已在运行。请从系统托盘打开。")
            return 0
    settings = Settings(QSettings(str(args.self_test.with_suffix(".ini")), QSettings.Format.IniFormat)) if args.self_test else Settings()
    try:
        controller = Application(app, settings, track=not args.self_test)
    except (ValueError, OSError) as error:
        if args.self_test:
            args.self_test.write_text(type(error).__name__, encoding="utf-8")
        else:
            QMessageBox.critical(None, "ThoughtSprite Desktop", f"应用启动失败\n{error}")
        return 1
    if args.self_test:
        from src.avatar.characters import CHARACTER_OPTIONS, DEFAULT_CHARACTER
        from src.services.awakening import AwakeningFrame, AwakeningPhase
        from src.services.optimization import optimize

        window = controller.show_showcase()
        controller.show_settings()
        controller.show_diagnostics()
        controller.manual(6)
        uia_result = []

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
            try:
                packs = {key: controller.load_character(key) for key in CHARACTER_OPTIONS}
                levels_ok = window.stage.level == 6 and all(form.image.hasAlphaChannel()
                                                            for pack in packs.values() for form in pack.forms.values())
                default_poses = all({"think", "wave", "cheer"} <= form.poses.keys()
                                    for form in packs[DEFAULT_CHARACTER].forms.values())
                variant_poses = {"wave", "jump-tuck", "think", "turn-back", "bow", "wings-open"}
                poses_ok = default_poses and all(variant_poses <= form.poses.keys()
                                                 for key, pack in packs.items() if key != DEFAULT_CHARACTER
                                                 for form in pack.forms.values())
            except (ValueError, OSError, KeyError, TypeError):
                levels_ok = poses_ok = False
            stage = window.stage
            standing = stage.grab().toImage()
            stage.set_awakening(AwakeningFrame(AwakeningPhase.AWAKENING, .62, 1.28, None, 1.))
            awakened = stage.grab().toImage()
            stage.set_awakening(None)
            motion_ok = not awakened.isNull() and awakened != standing
            readings_ok = optimize(clean_temp=False, measure=True).success
            complete = levels_ok and poses_ok and motion_ok and readings_ok and uia_result == ["UI Automation COM"]
            status = "OK" if complete else "FAILED"
            args.self_test.write_text(
                f"{status}: five characters with six RGBA forms each, three Qt windows, manual state; "
                f"gesture poses={poses_ok}, awakening render={motion_ok}, Windows readings={readings_ok}; {', '.join(uia_result)}",
                encoding="utf-8")
            app.exit(0 if complete else 1)

        QTimer.singleShot(950, report)
    else:
        controller.start()
        if args.settings or not controller.tray.isSystemTrayAvailable():
            controller.show_settings()
        if args.showcase:
            controller.show_showcase()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
