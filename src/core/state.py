"""Effort evidence and display state are intentionally independent of avatar form."""

from dataclasses import dataclass
from enum import StrEnum

DEFAULT_MAPPING = {
    "Instant": 1, "Medium": 3, "High": 4, "Extra High": 5, "Pro Standard": 5, "Pro Extended": 6,
    "Low": 2, "Light": 2, "Standard": 3, "Extended": 4, "Longer": 5, "Heavy": 5, "Pro": 6, "Max": 5, "Ultra": 6,
    "即时": 1, "低": 2, "轻量": 2, "轻度": 2, "标准": 3, "中等": 3, "中度": 3, "中": 3,
    "高": 4, "延长": 4, "更长": 5, "深度思考": 4, "超高": 5, "极高": 5, "重度": 5,
}
WORK_CODEX_LEVELS = {"Light": 1, "Medium": 2, "High": 3, "Extra High": 4, "Max": 5, "Ultra": 6}
WORK_CODEX_ALIASES = {label.casefold(): label for label in WORK_CODEX_LEVELS} | {
    "low": "Light", "低": "Light", "轻量": "Light", "轻度": "Light",
    "中等": "Medium", "中度": "Medium", "中": "Medium", "高": "High", "超高": "Extra High", "极高": "Extra High",
}
SLIDER_LEVELS = {2: (3, 4), 3: (1, 3, 4), 4: (1, 3, 4, 5), 5: (1, 2, 3, 4, 5), 6: (1, 2, 3, 4, 5, 6)}


def work_codex_label(effort):
    return WORK_CODEX_ALIASES.get(effort.casefold(), effort)


class Source(StrEnum):
    UNKNOWN = "未知状态"
    UIA = "自动识别 · UI Automation"
    VISION = "视觉辅助识别"
    LAST = "上一次已确认状态"
    MANUAL = "手动选择"


@dataclass(frozen=True)
class Evidence:
    effort: str = ""
    model: str = ""
    source: Source = Source.UNKNOWN
    position: tuple[int, int] | None = None
    work_codex: bool = False

    @property
    def display_effort(self):
        return work_codex_label(self.effort) if self.work_codex else self.effort


@dataclass(frozen=True)
class DisplayState:
    level: int
    source: Source
    effort: str = ""
    model: str = ""
    mapped: bool = True


def mapped_level(evidence, mapping):
    if not evidence.effort:
        return None
    effort = evidence.effort.casefold()
    model = evidence.model.casefold()
    canonical = evidence.display_effort
    label_keys = (effort,)
    if evidence.work_codex and canonical in WORK_CODEX_LEVELS:
        label_keys = tuple(alias for alias, label in WORK_CODEX_ALIASES.items() if label == canonical)
    overrides = {key.strip().casefold(): value for key, value in mapping.items() if type(value) is int and 1 <= value <= 6}
    for key in (*(f"{model}|{label}" for label in label_keys), *label_keys):
        if key in overrides:
            return overrides[key]
    if evidence.work_codex and canonical in WORK_CODEX_LEVELS:
        return WORK_CODEX_LEVELS[canonical]
    if evidence.position:
        index, count = evidence.position
        levels = SLIDER_LEVELS.get(count, ())
        if 0 <= index < len(levels):
            return levels[index]
    return next((value for key, value in DEFAULT_MAPPING.items() if key.casefold() == effort), None)


class StateManager:
    def __init__(self):
        self.last = {}

    def remember(self, target, evidence):
        if target and evidence.effort and evidence.source in (Source.UIA, Source.VISION):
            self.last[target] = evidence

    def display(self, target, evidence, settings):
        manual = settings["manual_level"]
        if not settings["auto_effort"]:
            return DisplayState(manual, Source.MANUAL)
        if evidence.effort:
            level = mapped_level(evidence, settings["mapping"])
            return DisplayState(level or 1, evidence.source, evidence.display_effort, evidence.model, level is not None)
        if target in self.last:
            last = self.last[target]
            if evidence.model and last.model and evidence.model.casefold() != last.model.casefold():
                self.last.pop(target, None)
                return DisplayState(1, Source.UNKNOWN, model=evidence.model)
            level = mapped_level(last, settings["mapping"])
            return DisplayState(level or 1, Source.LAST, last.display_effort, last.model, level is not None)
        return DisplayState(1, Source.UNKNOWN, model=evidence.model)
