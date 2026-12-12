"""Import the supplied level and action sheets into the transparent sprite format."""

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[1]
SHEET_SIZE = (1536, 1024)
REFERENCE_HEIGHT, REFERENCE_WIDTH = 520, 605
SPRITE_HEIGHTS = (235, 290, 338, 388, 435, 480)
POSES = ("wave", "jump-tuck", "think", "turn-back", "bow", "wings-open")


@dataclass(frozen=True)
class SheetLayout:
    columns: tuple[int, int, int, int]
    rows: tuple[tuple[int, int], tuple[int, int]]
    feet: tuple[tuple[int, int], ...]


# Coordinates are measured in the original sheets. Margins and captions belong
# to the sheets. The anchors mark the feet even in the cells with detached FX.
LEVELS = {
    "claude": SheetLayout((19, 481, 961, 1517), ((72, 439), (485, 958)),
                          ((251, 425), (715, 428), (1225, 432), (253, 941), (716, 943), (1248, 918))),
    "grok": SheetLayout((14, 476, 984, 1522), ((73, 415), (457, 956)),
                        ((254, 404), (733, 405), (1248, 409), (289, 928), (746, 929), (1260, 929))),
    "deepseek": SheetLayout((14, 464, 956, 1522), ((75, 446), (488, 951)),
                            ((226, 438), (703, 440), (1239, 441), (247, 939), (722, 945), (1250, 935))),
    "gemini": SheetLayout((15, 500, 996, 1520), ((69, 429), (475, 950)),
                          ((246, 420), (740, 421), (1273, 426), (269, 936), (752, 941), (1265, 920))),
}
ACTIONS = {
    "claude": SheetLayout((20, 511, 980, 1516), ((68, 483), (522, 954)),
                          ((273, 476), (744, 441), (1245, 476), (247, 944), (719, 943), (1254, 899))),
    "grok": SheetLayout((18, 512, 1019, 1519), ((67, 472), (517, 949)),
                        ((290, 466), (752, 425), (1263, 466), (267, 934), (747, 941), (1261, 897))),
    "deepseek": SheetLayout((17, 513, 992, 1519), ((71, 471), (517, 951)),
                            ((264, 463), (747, 415), (1240, 462), (242, 944), (757, 941), (1257, 896))),
    "gemini": SheetLayout((15, 519, 1014, 1521), ((63, 467), (514, 954)),
                          ((266, 459), (751, 387), (1243, 457), (286, 938), (746, 948), (1254, 884))),
}
NAMES = {"claude": "Claude", "grok": "Grok", "deepseek": "DeepSeek", "gemini": "Gemini"}
LEVEL_NAMES = ("萌芽", "初识", "凝思", "觉醒", "超越", "神谕")


def fill_artwork(outline, delta):
    # Transparent gaps between curls, wings or limbs can also be closed. Keep
    # those open when their color matches the surrounding paper.
    pixels = np.asarray(outline).copy()
    pixels[[0, -1], :] = 0
    pixels[:, [0, -1]] = 0
    flood = Image.fromarray(pixels)
    ImageDraw.floodfill(flood, (0, 0), 128)
    regions = np.asarray(flood)
    holes = regions == 0
    opaque = regions == 255
    height, width = holes.shape
    for start_y, start_x in np.argwhere(holes):
        if not holes[start_y, start_x]:
            continue
        positions = [(start_y, start_x)]
        holes[start_y, start_x] = False
        for y, x in positions:
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < height and 0 <= nx < width and holes[ny, nx]:
                    holes[ny, nx] = False
                    positions.append((ny, nx))
        ys, xs = zip(*positions)
        colors = delta[ys, xs]
        near_paper = np.max(np.abs(colors), axis=-1) <= 4
        if len(positions) < 15 or np.mean(near_paper) < .65:
            opaque[ys, xs] = True
    return Image.fromarray(np.uint8(opaque) * 255)


def matte(cell):
    rgb = np.asarray(cell, dtype=np.float32)
    flat = rgb.reshape(-1, 3)
    # The paper is the most common color. A row estimate follows gentle
    # variations in the backdrop while ignoring any samples near the character.
    palette, counts = np.unique(flat, axis=0, return_counts=True)
    paper = palette[counts.argmax()]
    samples = np.max(np.abs(rgb - paper), axis=2) <= 8
    sample_count = samples.sum(axis=1, keepdims=True)
    backdrop = np.divide((rgb * samples[..., None]).sum(axis=1), np.maximum(sample_count, 1))
    backdrop[sample_count[:, 0] < 12] = paper
    backdrop = np.asarray(Image.fromarray(np.uint8(backdrop[:, None, :].round())).filter(ImageFilter.BoxBlur(5)),
                          dtype=np.float32)
    delta = rgb - backdrop
    difference = np.max(np.abs(delta), axis=2)

    contrast = Image.fromarray(np.uint8(difference.round()))
    local_contrast = np.asarray(contrast.filter(ImageFilter.MaxFilter(5)), dtype=np.float32)
    alpha = np.clip((difference - 7) / np.clip(local_contrast * .72 - 7, 10, 110), 0, 1)
    foreground = Image.fromarray(np.uint8(difference >= 11) * 255)
    closed = foreground.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    solid = fill_artwork(closed, delta).filter(ImageFilter.MinFilter(3))
    alpha = np.maximum(alpha, np.asarray(solid) / 255)
    alpha[[0, -1], :] = 0
    alpha[:, [0, -1]] = 0
    alpha[alpha < .045] = 0
    color = np.clip(backdrop + delta / np.maximum(alpha[..., None], .001), 0, 255)
    color[alpha == 0] = 0
    return Image.fromarray(np.uint8(np.dstack((color, 255 * alpha)).round()))


def extract(sheet, layout, index, height, *, airborne=False):
    row, column = divmod(index, 3)
    left, right = layout.columns[column:column + 2]
    top, bottom = layout.rows[row]
    foot_x, foot_y = layout.feet[index]
    left, right, top = left + 5, right - 5, top + 3
    if airborne:
        bottom = min(bottom, foot_y + 8)
    local_x, local_y = foot_x - left, foot_y - top
    # Grid dividers lie on the measured column edges.
    sprite = matte(sheet.crop((left, top, right, bottom)))
    return fit_sprite(sprite, (local_x, local_y), height)


def fit_sprite(sprite, foot, height):
    local_x, local_y = foot
    x1, y1, x2, y2 = sprite.getbbox()
    x1, y1 = min(local_x, x1) - 3, min(local_y, y1) - 3
    x2, y2 = max(local_x, x2) + 3, max(local_y, y2) + 3
    pivot = local_x - x1, local_y - y1
    scale = min(height / pivot[1], (REFERENCE_WIDTH - 14) / (2 * max(pivot[0], x2 - local_x)))
    sprite = sprite.crop((x1, y1, x2, y2))
    sprite = sprite.resize((round(sprite.width * scale), round(sprite.height * scale)), Image.Resampling.LANCZOS)
    return sprite, [round(value * scale) for value in pivot]


def clear_seam(projection, center, radius):
    start = max(1, center - radius)
    end = min(len(projection), center + radius + 1)
    return min(range(start, end), key=lambda index: (projection[index], abs(index - center)))


def read_action_atlas(path):
    with Image.open(path) as image:
        sheet = image.convert("RGBA")
    alpha = sheet.getchannel("A")
    if alpha.getextrema()[0] == 255:
        sheet = matte(sheet.convert("RGB"))
        alpha = sheet.getchannel("A")
    mask = np.asarray(alpha) >= 96
    height, width = mask.shape
    seam = clear_seam(mask.sum(axis=1), height // 2, height // 13)
    cells = []
    for top, bottom in ((0, seam), (seam, height)):
        columns = mask[top:bottom, :].sum(axis=0)
        cuts = (0, *(clear_seam(columns, width * index // 3, width // 14) for index in (1, 2)), width)
        for left, right in zip(cuts, cuts[1:]):
            cell = sheet.crop((left, top, right, bottom))
            pixels = np.asarray(cell.getchannel("A")).copy()
            solid = Image.fromarray(np.uint8(pixels >= 120) * 255)
            nearby = np.asarray(solid.filter(ImageFilter.MaxFilter(9))) > 0
            pixels[(pixels < 18) | ((pixels < 96) & ~nearby)] = 0
            alpha = Image.fromarray(pixels)
            cell.putalpha(alpha)
            box = alpha.getbbox()
            if not box or min(box[2] - box[0], box[3] - box[1]) < 68:
                raise ValueError(f"{path.name} has no full pose in cell {len(cells) + 1}")
            x1, y1, x2, y2 = box
            bottom_strip = np.asarray(alpha)[max(y1, y2 - 16):y2, x1:x2]
            _, feet = np.where(bottom_strip >= 150)
            pivot_x = round(np.median(feet)) + x1 if len(feet) else (x1 + x2) // 2
            cells.append((cell, (pivot_x, y2 - 2)))
    return cells


def read_sheet(path):
    with Image.open(path) as image:
        if image.size != SHEET_SIZE:
            raise ValueError(f"{path.name} must be the calibrated {SHEET_SIZE[0]} × {SHEET_SIZE[1]} sheet")
        return image.convert("RGB")


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def pack_actions(directory, body, entries):
    gutter = 3
    rows = [entries[index:index + 3] for index in range(0, len(entries), 3)]
    heights = [max(image.height for _, image, _ in row) + gutter for row in rows]
    widths = [sum(image.width + gutter for _, image, _ in row) for row in rows]
    atlas = Image.new("RGBA", (max(widths) + gutter, sum(heights) + gutter))
    poses = {}
    y = gutter
    for row, height in zip(rows, heights):
        x = gutter
        for name, image, pivot in row:
            atlas.paste(image, (x, y))
            poses[name] = {"rect": [x, y, image.width, image.height], "pivot": pivot}
            x += image.width + gutter
        y += height
    poses["turn-right"] = poses["turn-back"]
    poses["cheer"] = poses["jump-tuck"]
    directory.mkdir(exist_ok=True)
    atlas.save(directory / body.name, optimize=True)
    return {
        "image": body.name, "source_sha256": hashlib.sha256(body.read_bytes()).hexdigest(), "poses": poses,
    }


def prepare(art, output):
    for key, name in NAMES.items():
        directory = output / key
        directory.mkdir(parents=True, exist_ok=True)
        sheet = read_sheet(art / f"{key}-levels.png")
        forms = []
        for index, (label, height) in enumerate(zip(LEVEL_NAMES, SPRITE_HEIGHTS)):
            sprite, pivot = extract(sheet, LEVELS[key], index, height)
            filename = f"level-{index + 1:02}.png"
            sprite.save(directory / filename, optimize=True)
            forms.append({"level": index + 1, "name": label, "image": filename, "pivot": pivot})
        save_json(directory / "character.json", {"name": name, "reference_height": REFERENCE_HEIGHT,
                                                "reference_width": REFERENCE_WIDTH, "levels": forms})
        gestures = directory / "gestures"
        entries = {}
        for form in forms:
            level, upright = form["level"], form["pivot"][1]
            if level == 4:
                sheet = read_sheet(art / f"{key}-actions.png")
                cells = None
            else:
                cells = read_action_atlas(art / "level-actions" / f"{key}-lv{level}.png")
            poses = []
            for index, pose in enumerate(POSES):
                ratio = {"jump-tuck": .81, "bow": .89}.get(pose, 1.)
                if cells is None:
                    image, pivot = extract(sheet, ACTIONS[key], index, upright * ratio, airborne=pose == "jump-tuck")
                else:
                    cell, foot = cells[index]
                    image, pivot = fit_sprite(cell, foot, upright * ratio)
                poses.append((pose, image, pivot))
                if pose == "turn-back":
                    poses.append(("turn-left", ImageOps.mirror(image), [image.width - pivot[0], pivot[1]]))
            entries[str(level)] = pack_actions(gestures, directory / form["image"], poses)
        save_json(gestures / "manifest.json", {"levels": entries})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--art", type=Path, default=ROOT / "assets/concepts/ai-characters")
    parser.add_argument("--output", type=Path, default=ROOT / "assets/characters")
    args = parser.parse_args()
    prepare(args.art, args.output)


if __name__ == "__main__":
    main()
