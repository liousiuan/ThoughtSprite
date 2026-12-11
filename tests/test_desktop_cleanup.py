import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.adapters.desktop_files import DesktopFile


def test_desktop_file_rejects_folders_and_other_locations(tmp_path):
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    file = desktop / "draft.txt"
    file.write_text("sample")
    outside = tmp_path / "other.txt"
    outside.write_text("sample")
    roots = {desktop.resolve()}
    assert DesktopFile.capture(outside, roots) is None
    assert DesktopFile.capture(desktop, roots) is None
    assert DesktopFile.capture(file, roots).still_exists()


def test_confirm_targets_only_approved_file_and_rechecks_it(tmp_path):
    # Qt initializes an STA on its GUI thread, so keep it out of the other UIA tests' process.
    subprocess.run([sys.executable, __file__, str(tmp_path)], check=True, timeout=20)


def test_confirmation_placement_uses_left_or_vertical_space_when_right_is_unavailable():
    from PySide6.QtCore import QRect, QSize

    from src.ui.desktop_cleanup import adjacent_position

    screen = QRect(-900, 25, 900, 520)
    size = QSize(278, 170)
    right_edge = QRect(-185, 325, 180, 200)
    at_left = QRect(adjacent_position(right_edge, screen, size), size)
    assert screen.contains(at_left)
    assert at_left.right() < right_edge.left()

    middle = QRect(-320, 30, 638, 264)
    screen = QRect(-425, 25, 850, 520)
    below = QRect(adjacent_position(middle, screen, size), size)
    assert screen.contains(below)
    assert below.top() > middle.bottom()
    assert adjacent_position(screen, screen, size) is None


def check_confirmation(tmp_path):
    from PySide6.QtCore import Signal
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLabel, QWidget

    import src.ui.desktop_cleanup as module

    class TestOverlay(QWidget):
        dismissed = Signal()

        def __init__(self):
            super().__init__()
            self.bubble = QLabel(self)

        def say(self, message):
            self.bubble.setText(message)

    app = QApplication.instance() or QApplication([])
    moved = []

    class MockTrash:
        def __init__(self, path):
            self.path = Path(path)

        def moveToTrash(self):
            moved.append(self.path)
            return True

    module.QFile = MockTrash
    overlay = TestOverlay()
    screen = app.primaryScreen().availableGeometry()
    overlay.resize(160, 200)
    overlay.move(screen.right() - overlay.width() - 20, screen.center().y())
    overlay.show()
    app.processEvents()
    cleanup = module.DesktopCleanup(overlay)
    file = (tmp_path / "draft.txt").resolve()
    file.write_text("sample")
    candidate = DesktopFile.capture(file, {tmp_path.resolve()})
    try:
        cleanup.show_confirmation(cleanup.generation, candidate)
        assert cleanup.dialog.prompt.text() == "是这个文件吗？"
        assert str(file) == cleanup.dialog.path_display.toPlainText()
        assert cleanup.dialog.isWindow() and cleanup.dialog.isVisible()
        assert cleanup.dialog.frameGeometry().right() < overlay.frameGeometry().left()
        overlay.move(screen.left() + 20, screen.center().y())
        app.processEvents()
        assert cleanup.dialog.frameGeometry().left() > overlay.frameGeometry().right()
        assert not moved
        cleanup.dialog.cancel_button.click()
        assert not moved

        cleanup.show_confirmation(cleanup.generation, candidate)
        overlay.dismissed.emit()
        assert cleanup.dialog is None and not moved

        cleanup.show_confirmation(cleanup.generation, candidate)
        file.write_text("changed after being selected")
        cleanup.dialog.move_button.click()
        assert not moved

        cleanup.show_confirmation(cleanup.generation, DesktopFile.capture(file, {tmp_path.resolve()}))
        cleanup.dialog.move_button.click()
        assert cleanup.spell.timer.isActive() and not moved
        file.write_text("changed again during casting")
        QTest.qWait(720)
        assert not moved and "文件已变化" in overlay.bubble.text()
        QTest.qWait(440)

        cleanup.show_confirmation(cleanup.generation, DesktopFile.capture(file, {tmp_path.resolve()}))
        cleanup.dialog.move_button.click()
        overlay.dismissed.emit()
        QTest.qWait(720)
        assert not cleanup.spell.timer.isActive() and not moved

        cleanup.show_confirmation(cleanup.generation, DesktopFile.capture(file, {tmp_path.resolve()}), screen.center())
        cleanup.dialog.move_button.click()
        assert cleanup.spell.timer.isActive() and not moved
        QTest.qWait(720)
        assert moved == [file]
    finally:
        cleanup.cancel()
        overlay.close()
        app.processEvents()


if __name__ == "__main__":
    check_confirmation(Path(sys.argv[1]))
