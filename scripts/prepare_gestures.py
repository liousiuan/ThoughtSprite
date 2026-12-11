"""Pack the 0.7.3 contact sheets with calibrated standing anchors."""
import hashlib
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "assets"
CHARACTER = ROOT / "characters/frost_dragon"
FEET = (
    ((230, 385), (229, 802), (225, 1217)),
    ((628, 393), (629, 805), (628, 1227)),
    ((1030, 403), (1025, 815), (1030, 1239)),
    ((229, 397), (227, 811), (211, 1230)),
    ((626, 401), (625, 813), (626, 1232)),
    ((1035, 400), (1038, 814), (1035, 1234)),
)
CUTS = ((418, 836), (418, 836), (418, 836), (418, 836), (417, 835), (416, 831))


def pack():
    entries = json.loads((CHARACTER / "character.json").read_text(encoding="utf-8"))["levels"]
    output = CHARACTER / "gestures"
    output.mkdir(exist_ok=True)
    manifest = {}
    for index, entry in enumerate(entries):
        group = "1-3" if index < 3 else "4-6"
        column = index % 3
        items = {}
        with Image.open(ROOT / "original" / f"gestures-{group}.png") as sheet:
            if sheet.size != (1254, 1254) or sheet.mode != "RGBA":
                raise ValueError("Expected the calibrated 1254×1254 contact sheet")
            for name, top, bottom, foot in zip(("think", "wave", "cheer"),
                                                (0, *CUTS[index]), (*CUTS[index], 1254), FEET[index]):
                left = 418 * column
                image = sheet.crop((left, top, left+418, bottom))
                image.putalpha(image.getchannel("A").point([0]*33 + list(range(33, 256))))
                box = image.getbbox()
                pivot_x, pivot_y = foot[0] - left - box[0], foot[1] - top - box[1]
                scale = entry["pivot"][1] / pivot_y
                image = image.crop(box)
                image = image.resize((round(image.width*scale), round(image.height*scale)), Image.Resampling.LANCZOS)
                items[name] = image, [round(pivot_x*scale), round(pivot_y*scale)]
        canvas = Image.new("RGBA", (sum(image.width+2 for image, _ in items.values()), max(image.height for image, _ in items.values())))
        placements = {}
        x = 0
        for name, (image, pivot) in items.items():
            canvas.paste(image, (x, 0))
            placements[name] = {"rect": [x, 0, image.width, image.height], "pivot": pivot}
            x += image.width + 2
        filename = entry["image"]
        canvas.save(output / filename, optimize=True)
        manifest[str(entry["level"])] = {"image": filename, "poses": placements,
                                        "source_sha256": hashlib.sha256((CHARACTER / filename).read_bytes()).hexdigest()}
    (output / "manifest.json").write_text(json.dumps({"levels": manifest}, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    pack()
