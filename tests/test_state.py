from src.adapters.uia_rules import aria_fields, effort_label, range_position, safe_id, safe_label
from src.core.state import DisplayState, Evidence, Source, StateManager, mapped_level


def test_labeled_effort_and_model_override():
    observed = Evidence("Medium", "GPT-5", Source.UIA)
    assert mapped_level(observed, {}) == 3
    assert mapped_level(observed, {"medium": 2, "gpt-5|MEDIUM": 5}) == 5


def test_work_codex_uses_six_distinct_levels_and_preserves_chat_mapping():
    ordered_labels = ("Light", "Medium", "High", "Extra High", "Max", "Ultra")
    for level, effort in enumerate(ordered_labels, 1):
        assert mapped_level(Evidence(effort, "GPT-6.2 Sol", Source.UIA, work_codex=True), {}) == level
    assert mapped_level(Evidence("Low", work_codex=True), {}) == 1
    raw_labels = ("轻度", "中", "高", "极高", "Max", "Ultra")
    assert [mapped_level(Evidence(label, work_codex=True), {}) for label in raw_labels] == list(range(1, 7))
    assert mapped_level(Evidence("High"), {}) == 4


def test_work_codex_extra_high_uses_same_level_and_override_in_both_languages():
    model = "GPT-6.2 Sol"
    localized = Evidence("极高", model, Source.UIA, work_codex=True)
    english = Evidence("Extra High", model, Source.UIA, work_codex=True)
    settings = {"manual_level": 1, "auto_effort": True, "mapping": {}}
    manager = StateManager()
    assert manager.display((1, 10), localized, settings) == DisplayState(4, Source.UIA, "Extra High", model)
    manager.remember((1, 10), localized)
    assert manager.display((1, 10), Evidence(), settings) == DisplayState(4, Source.LAST, "Extra High", model)
    assert mapped_level(localized, {"极高": 2, "gpt-6.2 sol|extra high": 4}) == 4
    assert mapped_level(english, {"gpt-6.2 sol|极高": 3}) == 3
    assert mapped_level(english, {"极高": 2}) == 2
    assert all(mapped_level(item, {"Extra High": 4, "极高": 2}) == 4 for item in (english, localized))
    assert mapped_level(Evidence("Max", source=Source.VISION), {}) == 5


def test_supported_discrete_steps_use_default_mapping():
    assert range_position(30, 10, 60, 10) == (2, 6)
    assert range_position(30.5, 10, 60, 10) is None
    assert range_position(5, 0, 100, 1) is None
    assert mapped_level(Evidence("#3/6", position=(2, 6)), {}) == 3
    assert [mapped_level(Evidence(f"#{index + 1}/4", position=(index, 4)), {}) for index in range(4)] == [1, 3, 4, 5]


def test_manual_and_last_observation_do_not_leak_between_windows():
    mgr = StateManager()
    settings = {"manual_level": 5, "auto_effort": True, "mapping": {}}
    target = (1, 10)
    observed = Evidence("High", "GPT-5", Source.UIA)
    mgr.remember(target, observed)
    assert mgr.display(target, Evidence(), settings) == DisplayState(4, Source.LAST, "High", "GPT-5")
    assert mgr.display((2, 10), Evidence(), settings).source == Source.UNKNOWN
    settings["auto_effort"] = False
    assert mgr.display(target, observed, settings) == DisplayState(5, Source.MANUAL)


def test_unrelated_labels_never_appear_in_diagnostics():
    assert safe_label("Thinking time: Extended") == "Thinking time: Extended"
    assert safe_label("Select model, GPT-5") == "Select model, GPT-5"
    assert safe_label("Thinking time: compare with Heavy") == ""
    assert safe_label("Select model, GPT-5 from my private notes") == ""
    assert safe_label("a private conversation about models") == ""
    assert safe_id("model-switcher") == "model-switcher"
    assert safe_id("private heading with spaces") == ""


def test_effort_caption_chevrons_and_aria_state_are_sanitized_separately():
    assert effort_label("Extra High ›") == "Extra High"
    assert effort_label("High written in a chat") == ""
    assert aria_fields("checked=true;selected=false;description=private text;valuetext=Extended") == {
        "checked": "true", "selected": "false", "valuetext": "Extended",
    }
