"""Index 3 × 4 transparent sheets without changing the source art."""
import json
import numpy as np
from PIL import Image
from scripts.measure_companions import ROOT
from src.avatar.companion_art import TRAVEL


def gutters(weights, count):
    step = len(weights) / count
    edges = [0]
    for i in range(1, count):
        m = step*i
        candidates = range(round(m-step*.27), round(m+step*.27))
        edges.append(min(candidates, key=lambda x: weights[x]+weights[x-1]+.06*abs(x-m)))
    return edges+[len(weights)]


def cells(path):
    with Image.open(path) as image:
        ink = np.asarray(image.getchannel("A")) > 125
    rows = gutters(ink.sum(1), 4)
    for j,key in enumerate(TRAVEL):
        cols = gutters(ink[rows[j]:rows[j+1]].sum(0),3)
        if key == "sit" and path.parent.parent.name == "claude" and path.stem == "travel-4":
            cols[1] = 320  # Detached page belongs to Lv.5.
        for i in range(3):
            x,r = cols[i:i+2]
            y,b = gutters(ink[:,x:r].sum(1),4)[j:j+2]
            cell = ink[y:b,x:r]
            assert cell.sum() > 3500, (path, i, key)
            top,base = np.flatnonzero(cell.sum(1)>6)[[0,-1]]
            left,right = np.flatnonzero(cell.sum(0)>5)[[0,-1]]
            x0 = max(x,x+left-8)
            x1 = min(r,x+right+9)
            y0 = max(y,y+top-6)
            y1 = min(b,y+base+7)
            yield i,key,list(map(int,(x0,y0,x1-x0,y1-y0,(x1-x0)//2,y+base-y0+1,base-top+1,right-left+1)))


def index():
    for folder in ROOT.glob("*/companion"):
        layout = {}
        for start in (1,4):
            path = folder / f"travel-{start}.png"
            if path.exists():
                for i,key,frame in cells(path):
                    layout.setdefault(str(start+i),{})[key] = frame
        if layout:
            print(folder.parent.name, len(layout)*4)
            (folder/"travel.json").write_text(json.dumps(layout,indent=2),encoding="utf-8")


def preview():
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QPainter,QPixmap,QColor
    from PySide6.QtCore import Qt
    from src.avatar.characters import CharacterRegistry
    from src.avatar.stage import AvatarStage
    from src.services.settings import DEFAULTS
    app = QApplication.instance() or QApplication([])
    w,h = 165,185
    for name in ("frost_dragon","claude","grok","deepseek","gemini"):
        sheet = QPixmap(w*6,h*4)
        sheet.fill(QColor("#171933"))
        stage = AvatarStage(CharacterRegistry(ROOT/name),DEFAULTS.copy())
        stage.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        stage.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        stage.resize(w,h)
        stage.show()
        stage.timer.stop()
        p = QPainter(sheet)
        for i in range(6):
            stage.set_level(i+1,False)
            for j,key in enumerate(TRAVEL):
                stage.trip = key
                p.drawPixmap(w*i,h*j,stage.grab())
        p.end()
        stage.hide()
        assert sheet.save(str(ROOT.parents[1]/"dist"/f"{name}-095.png"))


if __name__ == "__main__":
    index()
    preview()
