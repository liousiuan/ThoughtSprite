"""Measure sprite rectangles from alpha gutters. Only writes positioning metadata."""
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "assets/characters"
KEYS = ("typing", "read", "sleep", "stretch", "pout", "carry", "heart", "signature", "hobby")


def cuts(ink):
    size = len(ink)
    marks = [0]
    for frac in (1 / 3, 2 / 3):
        middle = round(frac * size)
        candidates = range(middle - size // 16, middle + size // 16)
        marks.append(min(candidates, key=lambda x: ink[x] + abs(x-middle) * .08))
    return marks + [size]


def measure(path):
    with Image.open(path) as im:
        alpha = np.asarray(im.getchannel("A"))
    solid = alpha >= 120
    rows = cuts(solid.sum(1))
    frames = {}
    for row in range(3):
        y0, y1 = rows[row:row+2]
        cols = cuts(solid[y0:y1].sum(0))
        for col in range(3):
            key = KEYS[row * 3 + col]
            x0, x1 = cols[col:col+2]
            # Refine horizontal gutters separately to accommodate detached ornaments.
            y0, y1 = cuts(solid[:, x0:x1].sum(1))[row:row+2]
            cell = solid[y0:y1, x0:x1]
            yy, xx = np.where(cell)
            if len(xx) < 3500:
                raise ValueError((path, key, "empty cell"))
            above, below = np.flatnonzero(cell.sum(1) >= 8)[[0,-1]]
            mid = (xx.min() + xx.max()) / 2
            # Bias towards the central body, away from outstretched arms and tails.
            head = cell[above+int((below-above)*.12):above+int((below-above)*.39)]
            center = round(.4 * mid + .6 * np.median(np.where(head)[1]))
            frames[key] = [int(n) for n in (x0,y0,x1-x0,y1-y0,center,below+1,below-above+1,xx.max()-xx.min()+1)]
            if min(cell.shape) < 260 or max(cell[0].sum(),cell[-1].sum(),cell[:,0].sum(),cell[:,-1].sum()) > 8:
                print(path.parent.parent.name, path.stem, key, "check edges")
    return frames


if __name__ == "__main__":
    for folder in sorted(ROOT.glob("*/companion")):
        sheets = sorted(folder.glob("life-*.png"))
        if sheets:
            specs = {file.stem[-1]:measure(file) for file in sheets}
            print(folder.parent.name, len(specs))
            (folder / "layout.json").write_text(json.dumps(specs, indent=2), encoding="utf-8")
