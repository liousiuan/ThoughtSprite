import hashlib
import json
from dataclasses import replace
from pathlib import Path

from PIL import Image

from src.adapters.vision_detector import VisionDetector
from src.adapters.window_detector import TargetWindow
from src.avatar.characters import CHARACTER_OPTIONS, DEFAULT_CHARACTER
from src.ui.overlay_window import bounded_layout

ROOT = Path(__file__).resolve().parents[1]


def test_right_and_inset_anchors_fit_alternate_display():
    work = (-1920, 0, 0, 1040)
    assert bounded_layout((-1800, 120, -600, 950), work, (280, 350), "right", (0, 0)) == (-592, 588)
    assert bounded_layout(work, work, (280, 350), "right", (900, 900)) == (-280, 690)


def test_vision_uses_a_bounded_dpi_adjusted_region():
    target = TargetWindow(1, 2, "", "", "", "main", (-800, 200, 60, 800), (-800, 200, 60, 800), 144, True, True, False)
    assert VisionDetector.region(target, ("top", 20, 20, 120, 32)) == (-770, 230, -590, 278)
    assert VisionDetector.region(replace(target, dpi=96), ("bottom", 20, 20, 120, 32)) == (-780, 748, -660, 780)
    assert VisionDetector.region(target, ("top", 20, 20, 500, 32)) is None
    assert VisionDetector.region(target, ("top", 20, 170, 120, 32)) is None


def test_asset_manifest_aligns_the_six_growing_forms():
    directory = ROOT / "assets/characters/frost_dragon"
    data = json.loads((directory / "character.json").read_text(encoding="utf-8"))
    heights = []
    for expected, item in enumerate(data["levels"], 1):
        with Image.open(directory / item["image"]) as image:
            assert item["level"] == expected
            assert image.mode == "RGBA"
            assert image.getchannel("A").getextrema() == (0, 255)
            x, y = item["pivot"]
            assert 0 < x < image.width and y <= image.height + 5
            heights.append(image.height)
    assert len(heights) == 6 and heights == sorted(heights)


def test_variant_assets_have_transparent_forms_and_registered_action_art():
    for key, name in CHARACTER_OPTIONS.items():
        if key == DEFAULT_CHARACTER:
            continue
        directory = ROOT / "assets/characters" / key
        manifest = json.loads((directory / "character.json").read_text(encoding="utf-8"))
        assert manifest["name"] == name
        assert [entry["level"] for entry in manifest["levels"]] == list(range(1, 7))
        assert [entry["pivot"][1] for entry in manifest["levels"]] == sorted(
            {entry["pivot"][1] for entry in manifest["levels"]})
        for entry in manifest["levels"]:
            with Image.open(directory / entry["image"]) as image:
                assert image.mode == "RGBA" and image.getchannel("A").getextrema() == (0, 255)
                x, y = entry["pivot"]
                assert 0 < x < image.width <= manifest["reference_width"] and 0 < y < image.height
        gestures = directory / "gestures"
        entries = json.loads((gestures / "manifest.json").read_text(encoding="utf-8"))["levels"]
        keys = ("wave", "jump-tuck", "think", "turn-back", "bow", "wings-open")
        assert set(entries) == set("123456")
        frames = set()
        for form in manifest["levels"]:
            source = directory / form["image"]
            entry = entries[str(form["level"])]
            assert hashlib.sha256(source.read_bytes()).hexdigest() == entry["source_sha256"]
            with Image.open(gestures / entry["image"]) as atlas:
                for pose in keys:
                    x, y, w, h = entry["poses"][pose]["rect"]
                    assert 0 <= x < x + w <= atlas.width and 0 <= y < y + h <= atlas.height
                    frame = atlas.crop((x, y, x + w, y + h))
                    lower, upper = frame.getchannel("A").getextrema()
                    assert frame.mode == "RGBA" and lower == 0 and upper >= 245
                    frames.add(hashlib.sha256(frame.tobytes()).digest())
        assert len(frames) == 6 * len(keys)


def test_every_form_has_nine_distinct_transparent_motion_frames():
    from scripts.prepare_motion import POSES

    directory = ROOT / "assets/characters/frost_dragon"
    motion = directory / "motion"
    manifest = json.loads((motion / "manifest.json").read_text(encoding="utf-8"))["levels"]
    forms = json.loads((directory / "character.json").read_text(encoding="utf-8"))["levels"]
    assert manifest.keys() == {str(form["level"]) for form in forms}
    for form in forms:
        spec = manifest[str(form["level"])]
        assert spec["source_sha256"] == hashlib.sha256((directory / form["image"]).read_bytes()).hexdigest()
        assert spec["poses"].keys() == set(POSES)
        with Image.open(motion / spec["image"]) as atlas:
            frames = set()
            for pose in spec["poses"].values():
                left, top, width, height = pose["rect"]
                x, y = pose["pivot"]
                assert 0 <= left < left + width <= atlas.width and 0 <= top < top + height <= atlas.height
                assert 0 <= x <= width and 0 <= y <= height
                frame = atlas.crop((left, top, left + width, top + height))
                assert frame.getchannel("A").getextrema() == (0, 255)
                frames.add(hashlib.sha256(frame.tobytes()).digest())
            assert len(frames) == len(POSES)
