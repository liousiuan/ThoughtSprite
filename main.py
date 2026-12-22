import argparse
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

    from PySide6.QtCore import QLockFile, QSettings, QStandardPaths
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
        from src.core.self_test import run_self_test

        run_self_test(app, controller, args.self_test)
    else:
        controller.start()
        if args.settings or not controller.tray.isSystemTrayAvailable():
            controller.show_settings()
        if args.showcase:
            controller.show_showcase()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
