import json
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Signal

from src.avatar.characters import DEFAULT_CHARACTER

ROOT = Path(__file__).resolve().parents[2]
DEFAULTS = {
    "character": DEFAULT_CHARACTER,
    "enabled": True, "auto_connect": True, "auto_effort": True, "uia": True, "vision": False,
    "interactive": True, "editing": False, "size": 340, "opacity": 100, "anchor": "right",
    "offset_x": 0, "offset_y": 0, "show_level": True, "show_model": False, "idle": True, "evolve": True,
    "particles": True, "speed": 100, "intensity": 55, "low_power": False, "manual_level": 1,
    "startup": False, "chatgpt_startup": False, "standalone_desktop": True, "always_on_top": True,
    "codex_gestures": True,
    "companion": True, "sync_typing": True, "auto_sleep": True, "touch": True,
    "personality": True,
    "roaming": "fixed", "physics": True,
    "focus_minutes": 25, "break_minutes": 5,
    "dialogue": True, "dialogue_rate": "normal", "journal_enabled": True,
    "environment": True, "env_power": True, "env_cpu": True, "env_network": True,
    "env_night": True, "env_audio": True, "env_resume": True, "env_fullscreen": False,
    "codex_task_feedback": True,
    "awakening_clean": False, "awakening_measure": True, "awakening_reduce_idle": True,
    "mapping": {}, "effort_ids": [], "model_ids": [],
}


class Settings(QObject):
    changed = Signal(str)

    def __init__(self, store=None):
        super().__init__()
        self.store = store if store is not None else QSettings("ThoughtSprite", "Desktop")

    def __getitem__(self, key):
        default = DEFAULTS[key]
        if isinstance(default, (dict, list)):
            try:
                result = json.loads(self.store.value(key, json.dumps(default), type=str))
                if isinstance(result, type(default)):
                    return result
            except (ValueError, TypeError):
                pass
            return default.copy()
        return self.store.value(key, default, type=type(default))

    def set(self, key, value):
        if self[key] == value:
            return
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        self.store.setValue(key, value)
        self.changed.emit(key)

    def sync(self):
        self.store.sync()

    def set_chatgpt_startup(self, enabled):
        from src.services.chatgpt_startup import set_chatgpt_startup

        set_chatgpt_startup(enabled)
        self.set("chatgpt_startup", enabled)
        self.sync()

    def set_startup(self, enabled):
        import winreg

        if getattr(sys, "frozen", False):
            command = f'"{sys.executable}"'
        else:
            interpreter = Path(sys.executable)
            pythonw = interpreter.with_name("pythonw.exe")
            command = f'"{pythonw if pythonw.exists() else interpreter}" "{ROOT / "main.py"}"'
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run",
                                0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, "ThoughtSpriteDesktop", 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, "ThoughtSpriteDesktop")
                except FileNotFoundError:
                    pass
        self.set("startup", enabled)
