"""Index generated sheets and render the 90 environment poses through AvatarStage."""
import json
from scripts.measure_companions import ROOT, measure, KEYS
from src.avatar.ambience import ART


def index(prefix="environment", poses=ART):
    for folder in sorted(ROOT.glob("*/companion")):
        layout = {}
        for start in (1, 4):
            path = folder / f"{prefix}-{start}.png"
            if not path.is_file():
                print("Missing", path)
                continue
            cells = measure(path)
            for col in range(3):
                layout[str(start+col)] = {key: cells[KEYS[row*3+col]] for row,key in enumerate(poses)}
        if len(layout) == 6:
            (folder / f"{prefix}.json").write_text(json.dumps(layout, indent=2), encoding="utf-8")
            print(folder.parent.name, "18 poses")


def preview(prefix="environment", poses=ART, version="093"):
    from time import monotonic
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QColor, QPainter, QPixmap
    from PySide6.QtCore import Qt
    from src.avatar.characters import CharacterRegistry
    from src.avatar.stage import AvatarStage
    from src.avatar.personality import PROFILES
    from src.services.settings import DEFAULTS
    app = QApplication.instance() or QApplication([])
    for details in (False, True):
        w, h = (160, 186) if details else (230, 270)
        sheet = QPixmap(w * (6 if details else 5), h * (15 if details else 3))
        sheet.fill(QColor("#181831"))
        p = QPainter(sheet)
        for i, name in enumerate(PROFILES):
            pack = CharacterRegistry(ROOT / ("frost_dragon" if not i else name))
            stage = AvatarStage(pack, DEFAULTS.copy())
            stage.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            stage.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            stage.resize(w, h)
            stage.show()
            stage.timer.stop()
            for level in (range(1,7) if details else [4]):
                stage.set_level(level, False)
                for j, key in enumerate(poses):
                    actor = stage.companion
                    actor.pose, actor.mix = key, 1.
                    stage.started = monotonic() - 1.
                    p.drawPixmap((level-1 if details else i)*w, (i*3+j if details else j)*h, stage.grab())
            stage.hide()
        p.end()
        output = ROOT.parents[1] / "dist" / f"{prefix}{'-all' if details else ''}-{version}.png"
        assert sheet.save(str(output))
        if details:
            sheet.scaledToWidth(480, Qt.TransformationMode.SmoothTransformation).save(str(ROOT.parents[1] / f"build/{prefix}-check.png"))


if __name__ == "__main__":
    index()
    preview()
