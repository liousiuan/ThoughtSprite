import os
import sys
from collections import deque
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QInputDialog, QMessageBox

from src.adapters.window_detector import CODEX_PACKAGE, PACKAGE
from src.avatar.characters import CHARACTER_OPTIONS, DEFAULT_CHARACTER, CharacterRegistry
from src.core.state import Evidence, StateManager
from src.services.codex_work import WorkSnapshot
from src.services.effort_worker import EffortWorker, Request
from src.services.settings import ROOT, Settings
from src.services.window_tracker import WindowTracker
from src.services.environment import Environment
from src.ui.codex_work_panel import CodexCardItem
from src.ui.companion_dialogue import Dialogue
from src.ui.focus import Focus
from src.ui.desktop_cleanup import DesktopCleanup
from src.ui.diagnostics_window import DiagnosticsWindow
from src.ui.overlay_window import AvatarOverlay
from src.ui.settings_window import SettingsWindow
from src.ui.showcase_window import ShowcaseWindow
from src.ui.theme import THEME
from src.ui.tray_icon import TrayIcon


class Application(QObject):
    def __init__(self, app, settings=None, track=True):
        super().__init__()
        self.app = app
        self.settings = settings or Settings()
        self.target = None
        self.identity = None
        self.codex_identity = None
        self.context_revision = 0
        self.composer_working = False
        self.codex_work = ()
        self.announced_work = deque(maxlen=128)
        self.request = Request(None)
        self.evidence = Evidence()
        self.state = StateManager()
        self.nodes = []
        self.status = "等待 ChatGPT 连接"
        self.vision_spec = None
        self.windows = {}
        bundled = Path(getattr(sys, "_MEIPASS", ROOT)) / "assets"
        self.character_assets = bundled / "characters"
        self.character_overrides = (Path(sys.executable).parent / "assets/characters"
                                    if getattr(sys, "frozen", False) else None)
        character = self.settings["character"]
        if character not in CHARACTER_OPTIONS:
            character = DEFAULT_CHARACTER
        try:
            self.registry = self.load_character(character)
        except (OSError, ValueError, KeyError, TypeError):
            if character == DEFAULT_CHARACTER:
                raise
            character = DEFAULT_CHARACTER
            self.registry = self.load_character(character)
        self.settings.set("character", character)
        icon = QIcon(str(bundled / "icons/thoughtsprite.ico"))
        app.setStyle("Fusion")
        app.setStyleSheet(THEME)
        app.setWindowIcon(icon)
        self.overlay = AvatarOverlay(app, self.registry, self.settings)
        self.overlay.configure()
        self.cleanup = DesktopCleanup(self.overlay)
        self.overlay.cleanup_requested.connect(self.cleanup.arm)
        self.worker = EffortWorker()
        self.worker.observed.connect(self.observed)
        self.worker.calibrated.connect(self.calibration_finished)
        self.tracker = WindowTracker(app, int(self.overlay.winId())) if track else None
        if self.tracker:
            self.tracker.changed.connect(self.target_changed)
            self.tracker.navigation.connect(self.rescan_conversation)
            self.tracker.auto_connect = self.settings["auto_connect"]
        self.tray = TrayIcon(icon, self)
        self.environment = Environment(self) if track else None
        self.dialogue = Dialogue(self, live=track)
        self.focus = Focus(self)
        self.settings.changed.connect(self.setting_changed)
        self.app.aboutToQuit.connect(self.close)
        self.refresh_display()

    def load_character(self, character):
        folder = "frost_dragon" if character == DEFAULT_CHARACTER else character
        if self.character_overrides:
            override = self.character_overrides / folder
            if (override / "character.json").is_file():
                return CharacterRegistry(override)
        return CharacterRegistry(self.character_assets / folder)

    def select_character(self, character):
        if character not in CHARACTER_OPTIONS or character == self.settings["character"]:
            return
        try:
            registry = self.load_character(character)
        except (OSError, ValueError, KeyError, TypeError):
            if window := self.windows.get("settings"):
                window.sync_control("character")
            self.tray.sync_character()
            QMessageBox.warning(self.windows.get("settings"), "形象加载失败",
                                f"无法载入 {CHARACTER_OPTIONS[character]} 的素材。")
            return
        self.registry = registry
        self.overlay.stage.set_registry(registry)
        for key in ("settings", "showcase"):
            if window := self.windows.get(key):
                window.set_registry(registry)
        self.settings.set("character", character)

    def start(self):
        self.tray.show()
        self.tracker.refresh()

    def show(self, key, cls):
        if key not in self.windows:
            self.windows[key] = cls(self)
        self.configure_worker()
        window = self.windows[key]
        self.refresh_display()
        window.showNormal() if window.isMinimized() else window.show()
        window.raise_()
        window.activateWindow()
        return window

    def show_settings(self):
        return self.show("settings", SettingsWindow)

    def show_showcase(self):
        return self.show("showcase", ShowcaseWindow)

    def show_diagnostics(self):
        return self.show("diagnostics", DiagnosticsWindow)

    def reconnect(self):
        self.tracker.pinned = None
        self.tracker.codex_pid = None
        self.detach_codex()
        self.target_changed(None)
        if not self.settings["auto_connect"]:
            candidate = self.tracker.detector.choose()
            if candidate:
                self.tracker.pinned = candidate.hwnd, candidate.pid
        self.tracker.target = None
        self.tracker.refresh()

    def pick_target(self):
        windows = [item for item in self.tracker.detector.candidates(include_unverified=True)
                   if item.visible and item.pid != os.getpid()]
        if not windows:
            QMessageBox.information(self.windows.get("settings"), "选择目标窗口", "目前没有可用的桌面窗口。")
            return
        descriptions = [f"{item.executable} · {item.package or '未验证软件'} · {item.kind} · 0x{item.hwnd:X}" for item in windows]
        text, ok = QInputDialog.getItem(self.windows.get("settings"), "选择目标窗口", "选择官方 ChatGPT 桌面窗口。",
                                       ["自动检测", *descriptions], 0, False)
        if not ok:
            return
        if text == "自动检测":
            self.reconnect()
            return
        item = windows[descriptions.index(text)]
        if not PACKAGE.fullmatch(item.package):
            message = "该窗口的官方包身份未识别。确认选择后，只有明确匹配的控件会被检查。"
            if QMessageBox.question(self.windows.get("settings"), "确认目标窗口", message) != QMessageBox.StandardButton.Yes:
                return
        if (item.hwnd, item.pid) != self.codex_identity:
            self.detach_codex()
        self.tracker.pinned = item.hwnd, item.pid
        self.tracker.refresh()

    def target_changed(self, target):
        self.target = target
        identity = (target.hwnd, target.pid) if target else None
        if not (self.tracker and self.tracker.codex_pid):
            self.detach_codex()
        elif self.codex_identity != identity:
            self.composer_working = False
            if target and target.package.casefold() == CODEX_PACKAGE and target.kind in {"main", "companion"}:
                self.codex_identity = identity
        if identity != self.identity or not (target and target.visible):
            self.evidence = Evidence()
            self.nodes = []
            if not target:
                error = self.tracker.detector.last_error if self.tracker else ""
                self.status = ("Codex 正在后台运行" if self.tracker and self.tracker.codex_pid
                               else error or "等待 ChatGPT 连接")
            else:
                self.status = "正在检查 ChatGPT 档位" if target.visible else "ChatGPT 已最小化或隐藏"
        self.identity = identity
        self.configure_worker()
        self.refresh_display()

    def detach_codex(self):
        self.codex_identity = None
        self.composer_working = False
        self.codex_work = ()
        self.overlay.codex_panel.reset()

    def configure_worker(self):
        enabled = (self.target and self.target.visible
                   and self.target.kind in {"main", "companion"})
        detect = bool(enabled and self.settings["auto_effort"])
        inspect = bool(enabled and self.windows.get("diagnostics"))
        activity = bool(self.tracker and self.tracker.codex_pid
                        and (self.settings["codex_gestures"] or self.settings["codex_task_feedback"]))
        activity_uia = bool(activity and self.identity and self.identity == self.codex_identity and self.settings["uia"])
        self.request = Request(self.identity if detect or inspect or activity_uia else None,
                               bool((detect or inspect) and self.settings["uia"]),
                               tuple(self.settings["effort_ids"]), tuple(self.settings["model_ids"]),
                               self.vision_spec if detect and self.settings["vision"] else None,
                               self.context_revision, activity, activity_uia)
        if not activity:
            self.codex_work = ()
        if not activity or not self.settings["uia"]:
            self.composer_working = False
        self.worker.configure(self.request)

    def rescan_conversation(self, title_changed):
        if not self.request.identity:
            return
        if title_changed:
            # Navigation invalidates UIA evidence for the previous composer.
            self.context_revision += 1
            if self.request.activity_uia:
                self.composer_working = False
            self.evidence = Evidence()
            self.nodes = []
            self.state.last.pop(self.identity, None)
            self.configure_worker()
            self.refresh_display()
        self.worker.changed.set()

    def setting_changed(self, key):
        if key in ("focus_minutes","break_minutes"):
            return
        if key in {"dialogue", "dialogue_rate", "journal_enabled", "character"}:
            self.dialogue.reset()
            if key != "character":
                return
        if key.startswith("env") and self.environment:
            self.environment.refresh()
            if self.overlay.stage.companion:
                from src.avatar.ambience import Ambience
                self.overlay.stage.companion.ambience = Ambience()
            return
        if key == "character":
            self.refresh_display()
            return
        if key == "auto_connect" and self.tracker:
            self.tracker.auto_connect = self.settings[key]
            if not self.settings[key] and not self.tracker.pinned:
                self.detach_codex()
            self.tracker.refresh()
        if key == "vision" and not self.settings[key]:
            self.reset_vision()
        if key == "interactive" and not self.settings[key]:
            self.cleanup.cancel()
        if key in {"uia", "vision", "effort_ids", "model_ids", "auto_effort"}:
            self.evidence = Evidence()
            self.nodes = []
        self.overlay.configure()
        self.configure_worker()
        self.refresh_display()

    def observed(self, request, evidence, nodes, status, working=None, work=WorkSnapshot()):
        if request != self.request:
            return
        self.evidence, self.nodes, self.status = evidence, nodes, status
        active = {turn.key: turn for turn in work.active}
        retained = [active.pop(turn.key) for turn in self.codex_work if turn.key in active]
        self.codex_work = (*retained, *active.values())
        ended = []
        for turn in work.ended:
            if turn.key not in self.announced_work:
                self.announced_work.append(turn.key)
                ended.append(turn)
        if working is not None:
            self.composer_working = working
        elif ended:
            self.composer_working = False
        if self.identity:
            self.state.remember(self.identity, evidence)
        self.refresh_display()
        labels = {"finished": "工作已结束", "interrupted": "工作已中断", "failed": "工作失败"}
        for turn in ended:
            if turn.state == "finished":
                self.focus.task_done()
            response = self.dialogue.completed() if turn.state == "finished" else ""
            if self.settings["codex_task_feedback"]:
                self.dialogue.dismiss()
                item = CodexCardItem(turn.title, thread=turn.thread, response=response)
                self.overlay.codex_panel.notify(labels[turn.state], item)

    def enable_effort_tracking(self):
        self.settings.set("uia", True)
        self.settings.set("auto_effort", True)
        self.worker.changed.set()

    def manual(self, level):
        self.settings.set("manual_level", level)
        self.settings.set("auto_effort", False)

    def calibrate(self, identity, spec, effort):
        self.worker.calibrate(identity, spec, effort)

    def calibration_finished(self, success, count):
        diagnostics = self.windows.get("diagnostics")
        if diagnostics:
            if success and self.settings["vision"]:
                self.vision_spec = diagnostics.calibration_spec
                self.configure_worker()
            diagnostics.calibrated(success, count)

    def reset_vision(self):
        self.vision_spec = None
        self.worker.reset_vision()
        self.configure_worker()

    def refresh_display(self):
        background = bool(not self.target and self.tracker and self.tracker.codex_pid)
        current = self.state.display(self.identity or self.codex_identity, self.evidence, self.settings)
        self.overlay.update_state(current)
        working = bool(self.codex_work or self.composer_working)
        self.overlay.stage.set_thinking(self.settings["codex_gestures"] and working)
        self.overlay.follow(self.target, locked=bool(self.tracker and self.tracker.locked), background=background)
        self.overlay.codex_panel.configure(self.codex_card() if self.request.activity
                                           and self.settings["codex_task_feedback"] else None)
        self.tray.update_status(current)
        if window := self.windows.get("settings"):
            window.update_status(current, self.target, codex_background=background)
        if window := self.windows.get("showcase"):
            window.update_status(current)
        if window := self.windows.get("diagnostics"):
            window.update_details(self.target, current, self.nodes, self.status)

    def codex_card(self):
        if self.codex_work:
            count = len(self.codex_work)
            heading = "Codex 正在工作" if count == 1 else f"Codex 正在处理 {count} 项任务"
            tasks = tuple(CodexCardItem(turn.title, turn.progress or "等待 Codex 发布进度", turn.thread)
                          for turn in self.codex_work)
            return heading, tasks
        if self.composer_working:
            if self.target and self.identity == self.codex_identity and self.target.visible:
                return "Codex 正在工作", (CodexCardItem("当前对话 · 等待本地任务信息"),)
            return "Codex 最近一次检测为工作中", (CodexCardItem("等待确认任务状态"),)
        return "Codex 工作动态", (CodexCardItem("当前没有检测到进行中的任务"),)

    def close(self):
        self.focus.close()
        self.dialogue.close()
        if self.environment:
            self.environment.close()
        self.cleanup.cancel()
        self.tray.hide()
        self.tray.menu.close()
        for window in self.windows.values():
            if isinstance(window, DiagnosticsWindow):
                window.countdown.stop()
            window.close()
        self.overlay.hide()
        if self.tracker:
            self.tracker.close()
        self.worker.close()
        self.settings.sync()
