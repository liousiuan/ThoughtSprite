"""Render the six dragon levels through the real stage, with synthetic activity."""
from time import monotonic
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtCore import Qt
from src.avatar.characters import CharacterRegistry
from src.avatar.stage import AvatarStage
from src.services.settings import DEFAULTS, ROOT


def render(touch=False):
    app = QApplication.instance() or QApplication([])
    stage = AvatarStage(CharacterRegistry(ROOT / "assets/characters/frost_dragon"), DEFAULTS.copy())
    stage.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    stage.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    stage.resize(302, 340)
    stage.show()
    stage.timer.stop()
    keys = ("pout", "carry", "heart") if touch else (None, None, "typing", "read", "sleep", "stretch")
    sheet = QPixmap(302 * len(keys), 340 * 6)
    sheet.fill(QColor("#181832"))
    painter = QPainter(sheet)
    try:
        for row in range(6):
            stage.set_level(row + 1, False)
            for col, key in enumerate(keys):
                c = stage.companion
                if touch:
                    c.touch.play(key, 0)
                    c.touch.update(.3)
                c.pose, c.mix = key, 1.
                c.gaze = (1, .2)
                c.lid = c.joy = float(col == 1)
                stage.started = monotonic() - 1.
                painter.drawPixmap(302 * col, 340 * row, stage.grab())
    finally:
        painter.end()
        stage.hide()
    version = "091" if touch else "090"
    assert sheet.save(str(ROOT / f"dist/companion-{version}.png"))
    assert sheet.scaledToWidth(151 * len(keys), Qt.TransformationMode.SmoothTransformation).save(str(ROOT / f"build/check{version}.png"))


if __name__ == "__main__":
    import sys
    render("--touch" in sys.argv)
