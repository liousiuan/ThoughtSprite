"""Pack the nine painted poses for each frost-dragon form into PNG atlases."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

from PIL import Image

CHARACTERS = Path(__file__).resolve().parents[1] / "assets" / "characters" / "frost_dragon"
SHEET_SIZE = (1254, 1254)
POSES = (
    "turn-right", "turn-back", "turn-left",
    "jump-ready", "jump-tuck", "bow",
    "wings-fold", "wings-half", "wings-open",
)
UPRIGHT = (0, 1, 2, 6, 7)
ALPHA_CLEANUP = [0 if value <= 16 else value for value in range(256)]
GUTTER = 3

# Hand-placed boot anchors, relative to the nominal 418 px cell origins
# in the supplied sheets. The tucked poses use the tucked boots, and
# tails and floating dress hems do not affect the anchor.
FOOT_ANCHORS = {
    1: ((250, 397), (210, 395), (163, 397),
        (211, 381), (212, 321), (215, 379),
        (216, 383), (213, 375), (197, 346)),
    2: ((246, 397), (208, 393), (167, 398),
        (221, 387), (202, 320), (189, 386),
        (211, 392), (207, 384), (189, 374)),
    3: ((251, 396), (214, 396), (181, 397),
        (215, 369), (194, 309), (204, 372),
        (206, 387), (211, 383), (204, 379)),
    4: ((239, 394), (216, 395), (179, 396),
        (212, 365), (186, 276), (201, 365),
        (214, 386), (194, 383), (194, 367)),
    5: ((242, 393), (212, 395), (158, 395),
        (210, 375), (199, 273), (207, 380),
        (210, 393), (211, 397), (208, 357)),
    6: ((254, 385), (205, 380), (154, 388),
        (189, 382), (199, 281), (213, 378),
        (215, 402), (213, 395), (209, 345)),
}


def gutters(projection: list[int]) -> tuple[int, int, int, int]:
    cell_size = len(projection) // 3
    search_radius = cell_size // 9
    cuts = [0]
    for center in (cell_size, cell_size * 2):
        gap = [position for position in range(center - search_radius, center + search_radius)
               if not projection[position]]
        if not gap:
            raise ValueError(f"No transparent gutter near pixel {center}.")
        cuts.append(min(gap, key=lambda position: abs(position - center)))
    return cuts[0], cuts[1], cuts[2], len(projection)


def extract_poses(sheet: Image.Image, level: int) -> list[tuple[Image.Image, tuple[int, int]]]:
    if sheet.size != SHEET_SIZE or "A" not in sheet.getbands():
        raise ValueError(f"Level {level} requires the calibrated RGBA sheet {SHEET_SIZE}.")
    matte = sheet.getchannel("A").point(ALPHA_CLEANUP)
    sheet = sheet.convert("RGBA")
    sheet.putalpha(matte)
    _, horizontal = matte.getprojection()
    rows = gutters(horizontal)
    poses = []
    nominal_cell_size = sheet.width // 3
    for row, (top, bottom) in enumerate(zip(rows, rows[1:])):
        vertical, _ = matte.crop((0, top, sheet.width, bottom)).getprojection()
        columns = gutters(vertical)
        for column, (left, right) in enumerate(zip(columns, columns[1:])):
            index = row * 3 + column
            cell = sheet.crop((left, top, right, bottom))
            box = cell.getbbox()
            if not box:
                raise ValueError(f"Missing {POSES[index]} on level {level}.")
            x, y = FOOT_ANCHORS[level][index]
            pivot = (x + nominal_cell_size * column - left - box[0],
                     y + nominal_cell_size * row - top - box[1])
            if not (0 <= pivot[0] <= box[2] - box[0] and 0 <= pivot[1] <= box[3] - box[1]):
                raise ValueError(f"Anchor outside {POSES[index]} on level {level}.")
            poses.append((cell.crop(box), pivot))
    return poses


def make_atlas(sheet: Image.Image, reference: Image.Image, entry: dict) -> tuple[Image.Image, dict]:
    frames = extract_poses(sheet, entry["level"])
    reference_top = reference.getchannel("A").point(ALPHA_CLEANUP).getbbox()[1]
    target_height = entry["pivot"][1] - reference_top
    paint_height = median(frames[index][1][1] for index in UPRIGHT)
    scale = target_height / paint_height
    frames = [(
        frame.resize((round(frame.width * scale), round(frame.height * scale)), Image.Resampling.LANCZOS),
        (round(pivot[0] * scale), round(pivot[1] * scale)),
    ) for frame, pivot in frames]
    row_widths, row_heights = [], []
    for start in range(0, len(frames), 3):
        images = [frame for frame, _ in frames[start:start + 3]]
        row_widths.append(sum(frame.width + GUTTER for frame in images) + GUTTER)
        row_heights.append(max(frame.height for frame in images))
    size = (max(row_widths), sum(row_heights) + GUTTER * (len(row_heights) + 1))
    atlas = Image.new("RGBA", size)
    poses = {}
    top = GUTTER
    for row, height in enumerate(row_heights):
        left = GUTTER
        for index in range(row * 3, (row + 1) * 3):
            frame, pivot = frames[index]
            atlas.paste(frame, (left, top))
            poses[POSES[index]] = {
                "rect": [left, top, frame.width, frame.height],
                "pivot": list(pivot),
            }
            left += frame.width + GUTTER
        top += height + GUTTER
    return atlas, poses


def prepare(sheets: dict[int, Path], output: Path) -> None:
    character = json.loads((CHARACTERS / "character.json").read_text(encoding="utf-8"))
    output.mkdir(parents=True, exist_ok=True)
    levels = {}
    for entry in character["levels"]:
        level = entry["level"]
        reference_path = CHARACTERS / entry["image"]
        with Image.open(sheets[level]) as sheet, Image.open(reference_path) as reference:
            atlas, poses = make_atlas(sheet, reference, entry)
        filename = f"level-{level:02}.png"
        atlas.save(output / filename, optimize=True)
        levels[str(level)] = {
            "image": filename,
            "source_sha256": hashlib.sha256(reference_path.read_bytes()).hexdigest(),
            "poses": poses,
        }
    manifest = json.dumps({"levels": levels}, indent=2)
    (output / "manifest.json").write_text(manifest + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sheet", action="append", required=True, metavar="LEVEL=PATH",
                        help="The source RGBA sheet for one level. Supply all six levels.")
    parser.add_argument("--output", type=Path, default=CHARACTERS / "motion")
    args = parser.parse_args()
    sheets = {}
    for argument in args.sheet:
        level, separator, path = argument.partition("=")
        if not separator or level not in "123456" or len(level) != 1 or not path:
            parser.error(f"Expected LEVEL=PATH from 1 to 6, got {argument!r}.")
        if int(level) in sheets:
            parser.error(f"Level {level} supplied twice.")
        sheets[int(level)] = Path(path)
    if sheets.keys() != FOOT_ANCHORS.keys():
        parser.error("Supply a sheet for each level from 1 to 6.")
    prepare(sheets, args.output)


if __name__ == "__main__":
    main()
