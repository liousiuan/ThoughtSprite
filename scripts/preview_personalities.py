"""Paint the real companion frames at desktop scale for visual inspection."""
from time import monotonic
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtCore import Qt, QRect
from src.avatar.characters import CharacterRegistry
from src.avatar.stage import AvatarStage
from src.avatar.companion_art import POSES, atlas
from src.avatar.personality import SPECIAL, PROFILES
from src.services.settings import DEFAULTS, ROOT


def render():
    app = QApplication.instance() or QApplication([])
    names = tuple(PROFILES)
    keys = (None,) + POSES + SPECIAL
    summary = QPixmap(5 * 236, 2 * 270)
    summary.fill(QColor("#171932"))
    hands = QPixmap(6 * 210, 4 * 210)
    hands.fill(QColor("#181832"))
    for index, character in enumerate(names):
        folder = ROOT / "assets/characters" / ("frost_dragon" if index == 0 else character)
        stage = AvatarStage(CharacterRegistry(folder), DEFAULTS.copy())
        stage.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        stage.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        stage.resize(236, 270)
        stage.show()
        stage.timer.stop()
        sheet = QPixmap(236 * len(keys), 270 * 6)
        sheet.fill(QColor("#181832"))
        p = QPainter(sheet)
        for level in range(1, 7):
            stage.set_level(level, False)
            if index > 0:
                image = atlas(folder / "companion" / f"life-{level}.png")
                if image.isNull():
                    continue
                m = QPainter(hands)
                m.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                m.drawPixmap(QRect((level-1)*210, (index-1)*210,209,209), image, QRect(0,0,418,418))
                m.end()
            for i, key in enumerate(keys):
                actor = stage.companion
                actor.pose, actor.mix = key, 1.
                actor.gaze = (.3,.1)
                actor.phase = 1.
                stage.started = monotonic() - 1.
                pix = stage.grab()
                p.drawPixmap(i * 236, (level-1)*270, pix)
                if level == 4 and key in SPECIAL:
                    painter = QPainter(summary)
                    painter.drawPixmap(index * 236, SPECIAL.index(key)*270, pix)
                    painter.end()
        p.end()
        stage.hide()
        assert sheet.save(str(ROOT / f"dist/{character}-092.png"))
        assert sheet.scaledToWidth(940, Qt.TransformationMode.SmoothTransformation).save(str(ROOT / f"build/check-{character}.png"))
    assert summary.save(str(ROOT / "dist/personalities-092.png"))
    hands.save(str(ROOT / "build/keys-092.png"))


if __name__ == "__main__":
    render()
