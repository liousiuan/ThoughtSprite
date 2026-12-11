"""Bounded UI Automation queries. This module is opened from an MTA worker only."""

import ctypes as ct
from collections import deque
from contextlib import suppress
from time import monotonic

from src.adapters.uia_rules import (
    CAPTION, COMPOSER_SUMMARY, CONTROL_TYPES, DEFAULT_EFFORT_IDS, DEFAULT_MODEL_IDS, EFFORT_CAPTIONS, EFFORT_LABELS, MODEL,
    MODEL_CAPTIONS, MODEL_PICKER, PANEL_SUMMARY, PANEL_TRIGGER_CAPTIONS, PANEL_TRIGGER_NAMES, aria_fields,
    effort_label, range_position, safe_id, safe_label,
)
from src.core.state import Evidence, Source, work_codex_label

TREE_ELEMENT, TREE_DESCENDANTS = 1, 4
MENU_TYPES = (50002, 50007, 50011, 50013, 50018, 50025)
GROUP_TYPES = (50003, 50008, 50009, 50026)
SLIDER_NAMES = ("Thinking", "Reasoning", "思考", "推理", *EFFORT_CAPTIONS)
SLIDER_NAMES_NORMALIZED = {name.casefold() for name in SLIDER_NAMES}
PROPERTY_IDS = (30005, 30022, 30026, 30045, 30047, 30059, 30070, 30079, 30086, 30096, 30102)
SELECTION_EVENTS = (20010, 20012)
STOP_WORK_NAMES = ("Stop", "Stop response", "Stop generating", "Stop task", "Interrupt", "Interrupt turn",
                   "停止", "停止生成", "停止响应", "停止任务", "中断", "中断任务")
SEND_WORK_NAMES = ("Send", "Send message", "Send prompt", "发送", "发送消息", "发送提示")


class ReasoningEffortDetector:
    def __init__(self, on_event, effort_ids=(), model_ids=()):
        import comtypes
        import comtypes.client

        from comtypes.automation import VARIANT

        self.error = comtypes.COMError
        self.variant = VARIANT
        self.lib = comtypes.client.GetModule("UIAutomationCore.dll")
        self.uia = comtypes.client.CreateObject(self.lib.CUIAutomation8, interface=self.lib.IUIAutomation6)
        self.uia.ConnectionTimeout = 750
        self.uia.TransactionTimeout = 1000
        self.uia.CoalesceEvents = 1
        self.effort_ids = (*DEFAULT_EFFORT_IDS, *(item for item in effort_ids if safe_id(item)))
        self.model_ids = (*DEFAULT_MODEL_IDS, *(item for item in model_ids if safe_id(item)))
        lib = self.lib
        selections = deque(maxlen=16)
        self.selections = selections

        class PropertyListener(comtypes.COMObject):
            _com_interfaces_ = [lib.IUIAutomationPropertyChangedEventHandler]

            def HandlePropertyChangedEvent(self, sender, propertyId, newValue):
                on_event()
                return 0

        class StructureListener(comtypes.COMObject):
            _com_interfaces_ = [lib.IUIAutomationStructureChangedEventHandler]

            def HandleStructureChangedEvent(self, sender, changeType, runtimeId):
                on_event()
                return 0

        class SelectionListener(comtypes.COMObject):
            _com_interfaces_ = [lib.IUIAutomationEventHandler]

            def HandleAutomationEvent(self, sender, event_id):
                # Ever registered on a verified picker choice only. Cache survives popup teardown.
                with suppress(comtypes.COMError):
                    if label := effort_label(sender.CachedName):
                        selections.append((monotonic(), label))
                on_event()
                return 0

        self.listener_types = PropertyListener, StructureListener, SelectionListener
        self.property_listener = self.structure_listener = self.selection_listener = None
        self.selection_cache = self.uia.CreateCacheRequest()
        self.selection_cache.AddProperty(30005)
        self.selection_cache.AutomationElementMode = 0  # AutomationElementMode_None
        self.event_root = None
        self.watched = {}
        self.current_watches = set()
        self.hwnd = 0
        self.pid = 0
        self.nodes = []
        self.event_mode = False
        self.menu_visible = False
        self.panel_trigger_visible = False
        self.working = None
        self.candidates = self._build_candidate_condition()
        self.choice_names = self._condition(30005, EFFORT_LABELS, 1)
        self.choice_controls = self.uia.CreateAndCondition(self._condition(30003, MENU_TYPES), self.choice_names)
        panel_labels = self.uia.CreateOrCondition(self.choice_names, self._condition(30005, ("GPT-", "GPT‑"), 3))
        self.panel_labels = self.uia.CreateAndCondition(self._condition(30003, (50000, 50003, 50020)), panel_labels)
        self.stop_controls = self.uia.CreateAndCondition(self._condition(30003, (50000, 50031)),
                                                          self._condition(30005, STOP_WORK_NAMES, 1))
        self.send_controls = self.uia.CreateAndCondition(self._condition(30003, (50000, 50031)),
                                                          self._condition(30005, SEND_WORK_NAMES, 1))

    def close(self):
        with suppress(self.error):
            self.uia.RemoveAllEventHandlers()
        self.property_listener = self.structure_listener = self.selection_listener = None
        self.event_root = None
        self.watched.clear()
        self.current_watches.clear()
        self.selections.clear()
        self.hwnd = 0
        self.pid = 0
        self.event_mode = False
        self.menu_visible = False
        self.panel_trigger_visible = False

    def _condition(self, prop, values, flags=0):
        conditions = [self.uia.CreatePropertyConditionEx(prop, self.variant(value), flags) for value in values]
        condition = conditions[0]
        for other in conditions[1:]:
            condition = self.uia.CreateOrCondition(condition, other)
        return condition

    def _build_candidate_condition(self):
        ids = self._condition(30011, tuple(dict.fromkeys(self.effort_ids + self.model_ids)))
        captions = self._condition(30005, (*EFFORT_CAPTIONS, *MODEL_CAPTIONS, "GPT-", "GPT‑"), 3)
        arrows = (f"{option}{suffix}" for option in (*EFFORT_LABELS, "Latest", "最新") for suffix in (" ›", " ▾"))
        names = self._condition(30005, (*SLIDER_NAMES, *EFFORT_LABELS, "Latest", "最新", *arrows), 1)
        selectors = self.uia.CreateOrCondition(ids, self.uia.CreateOrCondition(captions, names))
        controls = self._condition(30003, (control for control in CONTROL_TYPES if control != 50020))
        relevant = self.uia.CreateAndCondition(selectors, controls)
        trigger_help = self.uia.CreateAndCondition(self._condition(30003, (50000, 50003)),
                                                   self._condition(30013, PANEL_TRIGGER_CAPTIONS, 1))
        relevant = self.uia.CreateOrCondition(relevant, trigger_help)
        # Anonymous sliders can still be identified by a nearby trusted effort label.
        return self.uia.CreateOrCondition(relevant, self._condition(30003, (50015,)))

    def _items(self, root, condition):
        elements = root.FindAll(TREE_DESCENDANTS, condition)
        if elements:
            for i in range(min(elements.Length, 64)):
                yield elements.GetElement(i)

    def _pattern(self, element, number, interface):
        with suppress(self.error, ValueError):
            pattern = element.GetCurrentPattern(number)
            if pattern:
                return pattern.QueryInterface(getattr(self.lib, interface))
        return None

    def _inside(self, element, target):
        if element.CurrentIsOffscreen or element.CurrentIsPassword:
            return False
        rect = element.CurrentBoundingRectangle
        x1, y1, x2, y2 = target.client
        return rect.right > x1 and rect.left < x2 and rect.bottom > y1 and rect.top < y2

    def _near_chrome(self, element, target):
        if not self._inside(element, target):
            return False
        rect = element.CurrentBoundingRectangle
        _, y1, _, y2 = target.client
        edge = round(180 * target.dpi / 96)
        return rect.top <= y1 + edge or rect.bottom >= y2 - edge

    def _watch(self, element, choice=False):
        key = (tuple(element.GetRuntimeId() or ()), choice)
        if not key[0]:
            return
        self.current_watches.add(key)
        if key in self.watched or len(self.watched) >= 48:
            return
        array = (ct.c_int * len(PROPERTY_IDS))(*PROPERTY_IDS)
        with suppress(self.error):
            self.uia.AddPropertyChangedEventHandlerNativeArray(element, TREE_ELEMENT, None, self.property_listener,
                                                             array, len(array))
        if choice:
            for event_id in SELECTION_EVENTS:
                with suppress(self.error):
                    self.uia.AddAutomationEventHandler(event_id, element, TREE_ELEMENT, self.selection_cache,
                                                       self.selection_listener)
        self.watched[key] = element

    def _prune_watches(self):
        for key in self.watched.keys() - self.current_watches:
            element = self.watched.pop(key)
            with suppress(self.error):
                self.uia.RemovePropertyChangedEventHandler(element, self.property_listener)
            if key[1]:
                for event_id in SELECTION_EVENTS:
                    with suppress(self.error):
                        self.uia.RemoveAutomationEventHandler(event_id, element, self.selection_listener)

    def subscribe(self, target):
        # Chromium can replace the accessible tree without replacing its HWND.
        # Read from a freshly resolved root even when the subscriptions remain valid.
        root = self.uia.ElementFromHandle(target.hwnd)
        if not root:
            return None
        if self.hwnd == target.hwnd and self.pid == target.pid and self.event_root:
            with suppress(self.error):
                if self.uia.CompareElements(root, self.event_root):
                    return root
        self.close()
        self.hwnd, self.event_root = target.hwnd, root
        self.pid = target.pid
        # COM releases event sinks on unsubscribe. Each new window attachment needs fresh sinks.
        self.property_listener, self.structure_listener, self.selection_listener = (listener() for listener in self.listener_types)
        # Structure events carry no text, and the callback ignores sender and payload.
        try:
            self.uia.AddStructureChangedEventHandler(root, TREE_DESCENDANTS, None, self.structure_listener)
        except self.error:
            self.event_mode = False
        else:
            self.event_mode = True
        return root

    def _aria(self, element):
        with suppress(self.error):
            return aria_fields(element.GetCurrentPropertyValue(30102))
        return {}

    def _selection(self, element):
        aria = self._aria(element)
        for key in ("checked", "selected"):
            if aria.get(key) in ("true", "false"):
                return aria[key] == "true"
        selected = self._pattern(element, 10010, "IUIAutomationSelectionItemPattern")
        if selected and selected.CurrentIsSelected:
            return True
        toggle = self._pattern(element, 10015, "IUIAutomationTogglePattern")
        if toggle:
            return toggle.CurrentToggleState == 1
        legacy = self._pattern(element, 10018, "IUIAutomationLegacyIAccessiblePattern")
        return bool(legacy and legacy.CurrentState & 0x0012)  # MSAA CHECKED | SELECTED

    def _direct_value(self, element):
        if text := effort_label(self._aria(element).get("valuetext")):
            return text, None, {"value": text}
        value = self._pattern(element, 10002, "IUIAutomationValuePattern")
        if value and (text := effort_label(value.CurrentValue)):
            return text, None, {"value": text}
        if element.CurrentControlType == 50015:
            legacy = self._pattern(element, 10018, "IUIAutomationLegacyIAccessiblePattern")
            if legacy and (text := effort_label(legacy.CurrentValue)):
                return text, None, {"value": text}
        slider = self._pattern(element, 10003, "IUIAutomationRangeValuePattern")
        if slider:
            properties = (slider.CurrentValue, slider.CurrentMinimum, slider.CurrentMaximum, slider.CurrentSmallChange)
            info = dict(zip(("value", "minimum", "maximum", "small_change"), properties))
            position = range_position(*properties)
            if position:
                return f"#{position[0] + 1}/{position[1]}", position, info
            return "", None, info
        return "", None, {}

    def _choices(self, element, target):
        choices = []
        for item in self._items(element, self.choice_controls):
            if self._inside(item, target) and (label := effort_label(item.CurrentName)):
                choices.append((label, item))
        return choices

    def _has_popup(self, element):
        return self._aria(element).get("haspopup") in {"true", "menu", "listbox"} or bool(
            self._pattern(element, 10005, "IUIAutomationExpandCollapsePattern"))

    def _chosen(self, element, choices, target):
        selected = set()
        group = self._pattern(element, 10001, "IUIAutomationSelectionPattern")
        if group:
            selection = group.GetCurrentSelection()
            for index in range(min(selection.Length, 8)) if selection else ():
                item = selection.GetElement(index)
                if self._inside(item, target) and item.CurrentControlType in MENU_TYPES and (label := effort_label(item.CurrentName)):
                    selected.add(label)
                    self._watch(item, choice=True)
        for label, item in choices:
            self._watch(item, choice=True)
            if self._selection(item):
                selected.add(label)
        return selected.pop() if len(selected) == 1 else ""

    @staticmethod
    def _close_to(bounds, reference, radius):
        horizontal = max(bounds.left - reference.right, reference.left - bounds.right, 0)
        vertical = max(bounds.top - reference.bottom, reference.top - bounds.bottom, 0)
        return horizontal <= radius and vertical <= radius

    def _describe(self, element, target, name, identifier, details=None):
        bounds = element.CurrentBoundingRectangle
        x, y, _, _ = target.client
        dip = 96 / target.dpi
        self.nodes.append({"automation_id": identifier, "name": name,
                           "type": CONTROL_TYPES[element.CurrentControlType],
                           "client_dip_rect": [round(value * dip) for value in (bounds.left - x, bounds.top - y,
                                               bounds.right - bounds.left, bounds.bottom - bounds.top)], **(details or {})})

    def _nearby_menus(self, root, target, anchors):
        if not anchors:
            return
        role = self._condition(30003, (50008, 50009))
        for element in self._items(root, role):
            with suppress(self.error):
                if not self._inside(element, target):
                    continue
                bounds = element.CurrentBoundingRectangle
                if not any(self._close_to(bounds, anchor, 100 * target.dpi / 96) for anchor in anchors):
                    continue
                choices = self._choices(element, target)
                if len({label.casefold() for label, _ in choices}) >= 2:
                    yield element, choices

    def _panel_name(self, element, name):
        if CAPTION.fullmatch(name.strip()) or COMPOSER_SUMMARY.fullmatch(name.strip()):
            return name
        hint = element.CurrentHelpText or ""
        return hint.strip() if hint.strip().casefold() in PANEL_TRIGGER_NAMES else name

    def _panel_label_candidates(self, root, target, trigger):
        """Only inspect narrowly filtered text/buttons in the region beside the composer trigger."""
        dip = 96 / target.dpi
        for element in self._items(root, self.panel_labels):
            with suppress(self.error):
                if not self._inside(element, target):
                    continue
                bounds = element.CurrentBoundingRectangle
                width, height = (bounds.right - bounds.left) * dip, (bounds.bottom - bounds.top) * dip
                if not (0 < width <= 250 and 0 < height <= 55 and self._close_to(bounds, trigger, 155 / dip)):
                    continue
                raw = (element.CurrentName or "").strip()
                if summary := PANEL_SUMMARY.fullmatch(raw):
                    yield "summary", summary.groups(), element, bounds
                elif label := effort_label(raw):
                    yield "effort", label, element, bounds
                elif MODEL.fullmatch(model := raw.rstrip("›»▾⌄ ")):
                    yield "model", model, element, bounds

    def _compact_groups(self, element, target):
        groups = set()
        walker = self.uia.RawViewWalker
        dip = 96 / target.dpi
        for _ in range(5):
            element = walker.GetParentElement(element)
            if not element:
                break
            if element.CurrentControlType not in (50025, 50026, 50033):
                continue
            rect = element.CurrentBoundingRectangle
            width, height = (rect.right - rect.left) * dip, (rect.bottom - rect.top) * dip
            if 40 <= width <= 520 and 25 <= height <= 225:
                if key := tuple(element.GetRuntimeId() or ()):
                    groups.add(key)
        return groups

    def _read_effort_panel(self, root, target, anchor, tracks, launcher_visible):
        """Match the visible selected header and model row of the desktop reasoning panel."""
        subjects = list(self._panel_label_candidates(root, target, anchor))
        dip = 96 / target.dpi
        options = []
        for kind, value, element, title in subjects:
            if (title.bottom - anchor.top) * dip > 8:
                continue
            if kind == "summary":
                if tracks or (launcher_visible and element.CurrentControlType in (50000, 50003)):
                    options.append((*value, element, None))
            if kind != "effort":
                continue
            for model_kind, model, model_element, model_row in subjects:
                if model_kind != "model":
                    continue
                title_center = (title.left + title.right) / 2
                model_center = (model_row.left + model_row.right) / 2
                same_column = abs(title_center - model_center) * dip <= 55
                vertical_gap = (model_row.top - title.bottom) * dip
                if not same_column or not -5 <= vertical_gap <= 32 or (model_row.bottom - anchor.top) * dip > 8:
                    continue
                # Some builds publish the model and current title but omit the custom track.
                # If sliders exist around this trigger, use the one directly below their model row.
                if tracks and not any(
                    bounds.left <= model_center <= bounds.right and -9 <= (bounds.top - model_row.bottom) * dip <= 46
                    for bounds in tracks
                ):
                    continue
                if not tracks:
                    text_model = model_element.CurrentControlType == 50020
                    if not launcher_visible or (text_model and not self._compact_groups(element, target)
                                                & self._compact_groups(model_element, target)):
                        continue
                options.append((value, model, element, model_element))
        agreeing = {(work_codex_label(effort).casefold(), model.casefold()) for effort, model, *_ in options}
        if len(agreeing) != 1:
            return "", ""
        label, model, title_element, model_element = options[0]
        self._watch(title_element)
        self._describe(title_element, target, label, "", {"role": "reasoning_panel_value"})
        if model_element:
            self._watch(model_element)
            self._describe(model_element, target, model, "", {"role": "reasoning_panel_model"})
        self.menu_visible = True
        return label, model

    @staticmethod
    def _composer_track(bounds, target):
        dip = 96 / target.dpi
        return (65 <= (bounds.right - bounds.left) * dip <= 400
                and 5 <= (bounds.bottom - bounds.top) * dip <= 65
                and 0 <= (target.client[3] - bounds.bottom) * dip <= 155)

    @staticmethod
    def _composer_button(bounds, target):
        dip = 96 / target.dpi
        return (25 <= (bounds.right - bounds.left) * dip <= 340
                and 12 <= (bounds.bottom - bounds.top) * dip <= 65
                and 0 <= (target.client[3] - bounds.bottom) * dip <= 160)

    def _composer_activity(self, root, target):
        for condition, working in ((self.stop_controls, True), (self.send_controls, False)):
            for button in self._items(root, condition):
                with suppress(self.error):
                    bounds = button.CurrentBoundingRectangle
                    if (self._inside(button, target) and (not working or button.CurrentIsEnabled)
                            and self._composer_button(bounds, target)
                            and (bounds.right - bounds.left) * 96 / target.dpi <= 100
                            and (target.client[3] - bounds.bottom) * 96 / target.dpi <= 100):
                        self._watch(button)
                        return working
        return None

    def read(self, target, *, watch_activity=False, read_effort=True):
        self.nodes = []
        self.menu_visible = False
        self.panel_trigger_visible = False
        self.working = None
        root = self.subscribe(target)
        if not root:
            return Evidence()
        self.current_watches.clear()
        if watch_activity:
            self.working = self._composer_activity(root, target)
        if not read_effort:
            self._prune_watches()
            return Evidence()
        candidates = []
        for element in self._items(root, self.candidates):
            with suppress(self.error):
                if self._near_chrome(element, target):
                    name = element.CurrentName or ""
                    control = element.CurrentControlType
                    if control in (50000, 50003):
                        name = self._panel_name(element, name)
                    candidates.append((element, name, safe_id(element.CurrentAutomationId), control,
                                       element.CurrentBoundingRectangle))
        radius = 90 * target.dpi / 96
        triggers = [item[4] for item in candidates if item[3] in (50000, 50003) and (
            CAPTION.fullmatch(item[1].strip()) or item[2] in self.effort_ids
            or (effort_label(item[1]) and item[1].rstrip().endswith(("›", "»", "▾", "⌄"))))]
        sliders = [item for item in candidates if item[3] == 50015 and (
            item[1].strip().casefold() in SLIDER_NAMES_NORMALIZED or item[2] in self.effort_ids
            or CAPTION.fullmatch(item[1].strip()) or (not item[1] and any(
                self._close_to(item[4], trigger, radius) for trigger in triggers)))]
        model_triggers = [item[4] for item in candidates if item[3] in (50000, 50003) and (
            item[2] in self.model_ids or MODEL_PICKER.fullmatch(item[1].strip()))]
        model = ""
        evidence = {}
        anchors = []
        composer_tracks = [item for item in candidates if item[3] == 50015 and self._composer_track(item[4], target)]
        summaries = {}
        panel_triggers = [item[4] for item in candidates if item[3] in (50000, 50003)
                          and item[1].strip().casefold() in PANEL_TRIGGER_NAMES]

        def record(rank, label, position=None):
            if label:
                evidence.setdefault(rank, {})[label.casefold()] = (label, position)

        for element, raw_name, identifier, control, bounds in candidates:
            with suppress(self.error):
                raw_name = raw_name.strip()
                if control in (50000, 50003) and self._composer_button(bounds, target) and not MODEL.fullmatch(raw_name):
                    if summary := COMPOSER_SUMMARY.fullmatch(raw_name):
                        composer_model, composer_effort = summary.groups()
                        key = composer_model.casefold(), work_codex_label(composer_effort).casefold()
                        summaries[key] = Evidence(composer_effort, composer_model, Source.UIA, work_codex=True)
                        panel_triggers.append(bounds)
                        self._watch(element)
                        self._describe(element, target, raw_name, identifier,
                                       {"role": "composer_model_effort", "model": composer_model, "effort": composer_effort})
                        continue
                name = safe_label(raw_name)
                caption = CAPTION.fullmatch(name)
                picker = MODEL_PICKER.fullmatch(name)
                near_slider = any(self._close_to(bounds, item[4], radius) for item in sliders)
                is_picker = identifier in self.model_ids or bool(picker)
                bare = effort_label(picker.group(1) if picker else name)
                near_composer = bounds.bottom >= target.client[3] - 180 * target.dpi / 96
                menu_button = control in (50000, 50003) and (is_picker or near_slider or (
                    bool(bare) and self._has_popup(element) and (near_composer or any(
                        self._close_to(bounds, trigger, radius) for trigger in model_triggers))))
                identified_effort = bool(caption) or identifier in self.effort_ids
                named_slider = control == 50015 and any(item[0] is element for item in sliders)
                if identified_effort or is_picker or named_slider or (menu_button and bare):
                    self._watch(element)
                    anchors.append(bounds)
                    details = {}
                    model_name = picker.group(1) if picker else raw_name.rstrip("›»▾⌄ ")
                    if menu_button and model_name and MODEL.fullmatch(model_name) and not effort_label(model_name):
                        model = model_name
                    if caption and caption.group(1):
                        record(3, caption.group(1))
                    if bare and (menu_button or (identified_effort and control in (50000, 50003))):
                        # A nearby labeled slider establishes that the standalone label is the effort display.
                        record(3, bare)
                    if identified_effort or named_slider or is_picker:
                        label, position, details = self._direct_value(element)
                        # Work/Codex lets users hide specific tiers. A track index alone cannot name the tier.
                        panel_track = control == 50015 and (raw_name.casefold() in PANEL_TRIGGER_NAMES or any(
                            self._close_to(bounds, button, radius) for button in panel_triggers))
                        if not (panel_track and position):
                            record(2 if position else 3, label, position)
                        if control in GROUP_TYPES or self._pattern(element, 10001, "IUIAutomationSelectionPattern"):
                            choices = self._choices(element, target)
                            self.menu_visible |= bool(choices)
                            selected = self._chosen(element, choices, target)
                            if selected:
                                details["selected"] = selected
                                record(4, selected)
                    slider_name = raw_name if raw_name.casefold() in SLIDER_NAMES_NORMALIZED else ""
                    self._describe(element, target, name or slider_name, identifier, details)
                elif near_slider and control == 50000:
                    model_name = raw_name.rstrip("›»▾⌄ ")
                    if MODEL.fullmatch(model_name):
                        self._watch(element)
                        self._describe(element, target, model_name, identifier)
                        model = model_name
                        anchors.append(bounds)

        self.panel_trigger_visible = bool(panel_triggers)
        panel_matches = {}
        panel_regions = [(trigger, [item[4] for item in composer_tracks if self._close_to(item[4], trigger, radius)], True)
                         for trigger in panel_triggers]
        if not panel_triggers:
            panel_regions = [(item[4], [item[4]], False) for item in composer_tracks]
        for anchor, tracks, launcher_visible in panel_regions:
            with suppress(self.error):
                label, panel_model = self._read_effort_panel(root, target, anchor, tracks, launcher_visible)
                if label:
                    key = panel_model.casefold(), work_codex_label(label).casefold()
                    panel_matches[key] = Evidence(label, panel_model, Source.UIA, work_codex=True)

        for element, choices in self._nearby_menus(root, target, anchors):
            with suppress(self.error):
                self.menu_visible = True
                selected = self._chosen(element, choices, target)
                if selected:
                    record(4, selected)
                    self._describe(element, target, "", "", {"selected": selected})
        self._prune_watches()

        # The visible panel reflects the selection being edited. Its live reading and
        # the composer's committed caption both outrank older menu choice events.
        if len(panel_matches) == 1:
            return next(iter(panel_matches.values()))
        if len(summaries) == 1:
            return next(iter(summaries.values()))
        if self.selections:
            stamp, label = self.selections[-1]
            if monotonic() - stamp < 1.5:
                record(5, label)
        best = evidence[max(evidence)] if evidence else {}
        if len(best) == 1:
            effort, position = next(iter(best.values()))
            return Evidence(effort, model, Source.UIA, position, work_codex=self.panel_trigger_visible)
        return Evidence(model=model, work_codex=self.panel_trigger_visible)
