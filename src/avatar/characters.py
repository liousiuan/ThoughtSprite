import hashlib
import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtGui import QPixmap
from src.avatar.personality import PROFILES


DEFAULT_CHARACTER = "chatgpt"
CHARACTER_OPTIONS = {
    DEFAULT_CHARACTER: "ChatGPT",
    "claude": "Claude",
    "grok": "Grok",
    "deepseek": "DeepSeek",
    "gemini": "Gemini",
}


@dataclass(frozen=True)
class Frame:
    image: QPixmap
    pivot: tuple[int, int]


@dataclass(frozen=True)
class Form:
    level: int
    name: str
    image: QPixmap
    pivot: tuple[int, int]
    motion: tuple[Path, dict] | None = None
    gestures: tuple[Path, dict] | None = None

    @cached_property
    def poses(self):
        frames = {}
        for source in (self.motion, self.gestures):
            if source is None:
                continue
            path, placements = source
            atlas = QPixmap(str(path))
            if atlas.isNull() or not atlas.hasAlphaChannel():
                continue
            for name, placement in placements.items():
                rect = QRect(*placement["rect"])
                if rect.isValid() and atlas.rect().contains(rect):
                    image = atlas.copy(rect)
                    frames[name] = Frame(image, tuple(placement["pivot"]))
        return frames


class CharacterRegistry:
    def __init__(self, directory: Path):
        self.character = DEFAULT_CHARACTER if directory.name == "frost_dragon" else directory.name
        folder = directory / "companion"
        self.companion_dir = folder if self.character in PROFILES and folder.is_dir() else None
        manifest = json.loads((directory / "character.json").read_text(encoding="utf-8"))
        atlases = {}
        for kind in ("motion", "gestures"):
            path = directory / kind / "manifest.json"
            atlases[kind] = json.loads(path.read_text(encoding="utf-8"))["levels"] if path.is_file() else {}
        self.reference_height = manifest["reference_height"]
        self.reference_width = manifest.get("reference_width", 560)
        self.name = manifest["name"]
        self.forms = {}
        for entry in manifest["levels"]:
            image = directory / entry["image"]
            pixmap = QPixmap(str(image))
            if pixmap.isNull():
                raise ValueError(f'无法读取角色素材 {entry["image"]}')
            fingerprint = hashlib.sha256(image.read_bytes()).hexdigest()
            sources = {}
            for kind, levels in atlases.items():
                spec = levels.get(str(entry["level"]))
                if spec and spec["source_sha256"] == fingerprint:
                    sources[kind] = directory / kind / spec["image"], spec["poses"]
            level = entry["level"]
            self.forms[level] = Form(level, entry["name"], pixmap, tuple(entry["pivot"]), **sources)
        if set(self.forms) != set(range(1, 7)) or min(self.reference_height, self.reference_width) <= 0:
            raise ValueError("角色配置需要六个等级和有效的参考尺寸")

    def __getitem__(self, level):
        return self.forms[level]
