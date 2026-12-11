"""Split the supplied frost dragon sheet into reusable, foot-aligned RGBA sprites."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_SIZE = (2172, 724)
NAMES = ("萌芽", "初识", "凝思", "觉醒", "超越", "神谕")
# These are seams between silhouettes and rings on the supplied sheet.
SEAMS = (
    ((0, 0), (724, 0)),
    ((0, 267), (400, 268), (466, 270), (520, 273), (724, 276)),
    ((0, 550), (365, 550), (424, 548), (491, 551), (724, 550)),
    ((0, 838), (407, 838), (475, 845), (536, 840), (724, 840)),
    ((0, 1206), (367, 1207), (483, 1204), (573, 1209), (724, 1209)),
    ((0, 1663), (90, 1663), (181, 1654), (316, 1655), (519, 1663), (724, 1663)),
    ((0, 2172), (724, 2172)),
)
PIVOTS = ((147, 630), (410, 630), (694, 630), (1021, 632), (1443, 643), (1934, 655))


def matte(image: Image.Image) -> Image.Image:
    rgb = np.asarray(image, dtype=np.float32)
    # The channel envelopes are fitted per row using only the supplied backdrop.
    samples = rgb[:, :25]
    navy = np.median(samples, axis=1, keepdims=True)
    delta = rgb - navy
    excess = np.maximum(delta[..., 0], delta[..., 1])
    alpha_min = np.max(np.maximum(delta, 0) / (255 - navy), axis=-1)
    signal = np.maximum(excess - 5, 0)
    body_alpha = np.maximum(alpha_min, 1 - np.exp(-signal / 56))
    # Keep dark line art surrounded by opaque artwork. Low-alpha outer light
    # remains translucent and its navy spill is removed by uncompositing.
    core = Image.fromarray(np.uint8(np.clip((excess - 35) / 105, 0, 1) * 255))
    closed = core.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(7))
    density = np.clip(np.asarray(core.filter(ImageFilter.GaussianBlur(6))) / 110, 0, 1)
    alpha = alpha_min + (body_alpha - alpha_min) * density
    alpha *= np.clip((excess - 4) / 14, 0, 1)
    alpha = np.maximum(alpha, np.asarray(closed) / 255 * density)
    alpha = np.where(alpha >= 0.022, alpha, 0)
    color = np.clip(navy + delta / np.maximum(alpha[..., None], 0.001), 0, 255)
    color[alpha == 0] = 0
    return Image.fromarray(np.uint8(np.dstack((color, alpha * 255)).round()))


def process(source: Path, output: Path, previews: Path) -> None:
    image = Image.open(source).convert("RGB")
    width, height = image.size
    if abs(width / height - REFERENCE_SIZE[0] / REFERENCE_SIZE[1]) > 0.015:
        raise ValueError("Use the original six-character artwork with its full horizontal framing.")
    output.mkdir(parents=True, exist_ok=True)
    previews.mkdir(parents=True, exist_ok=True)
    originals = previews / "original-crops"
    originals.mkdir(exist_ok=True)
    transparent = matte(image)
    all_y = np.arange(height)
    x_scale, y_scale = width / REFERENCE_SIZE[0], height / REFERENCE_SIZE[1]

    def seam(points):
        y, x = zip(*points)
        return np.interp(all_y, np.asarray(y) * y_scale, np.asarray(x) * x_scale)

    boundaries = [seam(points) for points in SEAMS]
    entries = []
    sprites = []
    for i, name in enumerate(NAMES):
        left, right = boundaries[i : i + 2]
        x = np.arange(width)
        inside = (x >= left[:, None]) & (x < right[:, None])
        sprite = transparent.copy()
        sprite.putalpha(Image.fromarray(np.where(inside, np.asarray(sprite.getchannel("A")), 0)))
        l, t, r, b = sprite.getbbox(alpha_only=True)
        box = (max(0, l - 3), max(0, t - 3), min(width, r + 3), min(height, b + 3))
        filename = f"level-{i + 1:02}.png"
        image.crop(box).save(originals / filename, optimize=True)
        sprite = sprite.crop(box)
        sprite.save(output / filename, optimize=True)
        sprites.append(sprite)
        px, py = PIVOTS[i]
        entries.append({"level": i + 1, "name": name, "image": filename,
                        "pivot": [round(px * x_scale - box[0]), round(py * y_scale - box[1])]})

    manifest = {"name": "银霜龙族", "reference_height": round(724 * y_scale), "levels": entries}
    (output / "character.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    make_preview(sprites, entries, manifest["reference_height"], previews / "six-forms.png")


def make_preview(sprites, entries, reference_height, target):
    scale = 255 / reference_height
    widths = [max(95, round(sprite.width * scale) + 32) for sprite in sprites]
    row_height = 293
    canvas = Image.new("RGB", (sum(widths), row_height * 3), "white")
    draw = ImageDraw.Draw(canvas)
    for row, background in enumerate(("#FFFFFF", "#080910", "#82858E")):
        y = row * row_height
        draw.rectangle((0, y, canvas.width, y + row_height - 1), fill=background)
        x = 0
        for sprite, entry, cell in zip(sprites, entries, widths):
            scaled = sprite.resize(tuple(round(n * scale) for n in sprite.size), Image.Resampling.LANCZOS)
            canvas.paste(scaled, (x + (cell - scaled.width) // 2, y + 235 - round(entry["pivot"][1] * scale)), scaled)
            draw.text((x + cell // 2, y + 274), f'Lv.{entry["level"]}', fill="#D7D7F4" if row == 1 else "#222139", anchor="mm")
            x += cell
    canvas.save(target, optimize=True)


def make_icon(output):
    output.parent.mkdir(parents=True, exist_ok=True)
    icon = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle((8, 8, 247, 247), 55, fill="#171b3c", outline="#bba5fb", width=8)
    draw.ellipse((53, 83, 203, 174), outline="#8069bf", width=8)
    draw.polygon(((128, 32), (149, 102), (224, 128), (149, 153), (128, 224), (107, 153), (32, 128), (107, 102)),
                 fill="#cbb8ff")
    draw.polygon(((128, 66), (142, 114), (183, 128), (142, 142), (128, 187), (114, 142), (71, 128), (114, 114)),
                 fill="#f2ecff")
    icon.save(output, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default_source = ROOT / "assets/original/image.webp"
    if not default_source.exists():
        default_source = default_source.with_name("reference.png")
    parser.add_argument("source", nargs="?", type=Path, default=default_source)
    parser.add_argument("--output", type=Path, default=ROOT / "assets/characters/frost_dragon")
    parser.add_argument("--previews", type=Path, default=ROOT / "assets/previews")
    parser.add_argument("--icon", type=Path, default=ROOT / "assets/icons/thoughtsprite.ico")
    args = parser.parse_args()
    process(args.source, args.output, args.previews)
    make_icon(args.icon)


if __name__ == "__main__":
    main()
