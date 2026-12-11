"""Conservative, configurable UIA labels. Candidate selectors require client validation."""

import math
import re

EFFORT_LABELS = ("Extra High", "Pro Extended", "Pro Standard", "Extended", "Standard", "Longer", "Instant", "Medium", "Heavy",
                 "Light", "High", "Pro", "Low", "Max", "Ultra", "深度思考", "延长", "更长", "标准", "轻量", "轻度", "重度", "即时", "中等", "中度", "中", "超高", "高", "低", "极高")
EFFORT_PATTERN = "|".join(map(re.escape, EFFORT_LABELS))
EFFORT = re.compile(rf"^({EFFORT_PATTERN})(?:\s*[›»▾⌄])?$", re.I)
PANEL_TRIGGER_CAPTIONS = ("选择推理强度", "选择思考强度", "选择推理级别", "选择思考级别", "选择推理等级", "选择思考等级",
                          "Select reasoning effort", "Choose reasoning effort", "Select reasoning level", "Choose reasoning level",
                          "Select thinking level", "Choose thinking level")
PANEL_TRIGGER_NAMES = {name.casefold() for name in PANEL_TRIGGER_CAPTIONS}
EFFORT_CAPTIONS = (*PANEL_TRIGGER_CAPTIONS, "Thinking time", "Reasoning effort", "Thinking effort", "Thinking level", "Reasoning level",
                   "Thinking mode", "思考时间", "思考强度", "推理强度", "思考模式", "思考级别", "推理级别", "思考等级", "推理等级")
CAPTION = re.compile(rf"^(?:{'|'.join(EFFORT_CAPTIONS)})(?:\s*[:：,，·–—]\s*({EFFORT_PATTERN})(?:\s*[›»▾⌄])?)?$", re.I)
MODEL_CAPTIONS = ("Select model", "Choose model", "Model picker", "Model selector", "选择模型", "模型选择器", "切换模型")
MODEL_NAME = r"(?:(?:GPT[-‑ ]?)?[4-9](?:\.[0-9]{1,2}){0,2}(?:[ -](?:Astra|Sol|Terra|Luna|Thinking|Instant|Pro|Auto))*?|Latest|最新)"
MODEL = re.compile(rf"^{MODEL_NAME}$", re.I)
MODEL_PICKER = re.compile(rf"^(?:{'|'.join(MODEL_CAPTIONS)})(?:\s*[:：,，·–—]\s*({MODEL_NAME}|{EFFORT_PATTERN}))?$", re.I)
PANEL_SUMMARY = re.compile(rf"^({EFFORT_PATTERN})(?:\s*[·,，:：/–—]\s*|\s+)({MODEL_NAME})\s*[›»▾⌄]?$", re.I)
COMPOSER_SUMMARY = re.compile(rf"^({MODEL_NAME})(?:\s*[·,，:：/–—]\s*|\s+)({EFFORT_PATTERN})\s*[›»▾⌄]?$", re.I)
DEFAULT_EFFORT_IDS = ("reasoning-effort", "reasoning-effort-switcher", "thinking-time", "thinking-time-picker", "thinking-effort",
                      "effort-picker", "thinking-level", "thinking-level-slider", "reasoning-effort-slider", "reasoning-slider")
DEFAULT_MODEL_IDS = ("model-switcher", "model-picker", "model-selector", "model-selector-button", "model-switcher-button")
CONTROL_TYPES = {50000: "Button", 50002: "CheckBox", 50003: "ComboBox", 50007: "ListItem", 50008: "List",
                 50009: "Menu", 50011: "MenuItem", 50013: "RadioButton", 50015: "Slider", 50018: "TabItem",
                 50020: "Text", 50025: "Custom", 50026: "Group", 50033: "Pane"}


def allowed(value):
    return bool(effort_label(value))


def effort_label(value):
    if isinstance(value, str) and len(value) <= 64 and (match := EFFORT.fullmatch(value.strip())):
        return match.group(1)
    return ""


def safe_label(value):
    if isinstance(value, str) and len(value) <= 100 and any(
        pattern.fullmatch(value.strip()) for pattern in (EFFORT, CAPTION, MODEL, MODEL_PICKER)
    ):
        return value.strip()
    return ""


def aria_fields(value):
    if not isinstance(value, str) or len(value) > 600:
        return {}
    keys = {"checked", "selected", "valuetext", "haspopup", "expanded"}
    fields = {}
    for part in value.split(";"):
        key, separator, content = part.partition("=")
        key = key.strip().casefold().removeprefix("aria-")
        if separator and key in keys:
            fields[key] = content.strip()
    return fields


def safe_id(value):
    if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_.:-]{1,80}", value):
        return value
    return ""


def range_position(value, minimum, maximum, step):
    if not all(math.isfinite(n) for n in (value, minimum, maximum, step)) or step <= 0 or maximum <= minimum:
        return None
    span, index = (maximum - minimum) / step, (value - minimum) / step
    if not 1 <= span <= 20 or not 0 <= index <= span or abs(span - round(span)) > 0.01 or abs(index - round(index)) > 0.01:
        return None
    return round(index), round(span) + 1
