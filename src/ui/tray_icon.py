from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from src.avatar.characters import CHARACTER_OPTIONS


class TrayIcon(QSystemTrayIcon):
    def __init__(self, icon, controller):
        super().__init__(icon, controller)
        self.controller = controller
        self.menu = QMenu()
        self.setContextMenu(self.menu)
        self.enabled = self.menu.addAction("显示桌面角色")
        self.enabled.setCheckable(True)
        self.enabled.triggered.connect(lambda checked: controller.settings.set("enabled", checked))
        self.level_label = self.menu.addAction("显示等级标签")
        self.level_label.setCheckable(True)
        self.level_label.triggered.connect(lambda checked: controller.settings.set("show_level", checked))
        self.modes = QActionGroup(self.menu)
        self.auto = self.menu.addAction("自动跟随模式")
        self.manual = self.menu.addAction("手动预览模式")
        for action in (self.auto, self.manual):
            action.setCheckable(True)
            self.modes.addAction(action)
        self.auto.triggered.connect(controller.enable_effort_tracking)
        self.manual.triggered.connect(lambda: controller.manual(controller.settings["manual_level"]))
        self.interactive = self.menu.addAction("角色鼠标互动")
        self.interactive.setCheckable(True)
        self.interactive.triggered.connect(lambda checked: controller.settings.set("interactive", checked))
        self.edit = self.menu.addAction("编辑角色位置")
        self.edit.setCheckable(True)
        self.edit.triggered.connect(lambda checked: controller.settings.set("editing", checked))
        character_menu = self.menu.addMenu("角色形象")
        self.characters = {}
        self.character_group = QActionGroup(self.menu)
        for key, name in CHARACTER_OPTIONS.items():
            action = character_menu.addAction(name)
            action.setCheckable(True)
            action.triggered.connect(lambda _checked, selected=key: controller.select_character(selected))
            self.character_group.addAction(action)
            self.characters[key] = action
        forms = self.menu.addMenu("切换角色形态")
        self.forms = {}
        for level in range(1, 7):
            action = forms.addAction(f"Lv.{level}  {controller.registry[level].name}")
            action.setCheckable(True)
            action.triggered.connect(lambda _checked, number=level: controller.manual(number))
            self.forms[level] = action
        self.menu.addSeparator()
        self.menu.addAction("打开角色展示", controller.show_showcase)
        self.menu.addAction("打开设置", controller.show_settings)
        self.menu.addAction("打开诊断", controller.show_diagnostics)
        self.menu.addAction("重新连接 ChatGPT", controller.reconnect)
        self.menu.addSeparator()
        self.menu.addAction("退出 ThoughtSprite", controller.app.quit)
        self.activated.connect(self.open_settings)

    def open_settings(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.controller.show_settings()

    def sync_character(self):
        self.characters[self.controller.settings["character"]].setChecked(True)

    def update_status(self, state):
        settings = self.controller.settings
        self.enabled.setChecked(settings["enabled"])
        self.level_label.setChecked(settings["show_level"])
        self.interactive.setChecked(settings["interactive"])
        self.edit.setChecked(settings["editing"])
        self.auto.setChecked(settings["auto_effort"])
        self.manual.setChecked(not settings["auto_effort"])
        self.sync_character()
        for level, action in self.forms.items():
            action.setText(f"Lv.{level}  {self.controller.registry[level].name}")
            action.setChecked(not settings["auto_effort"] and state.level == level)
        name = CHARACTER_OPTIONS[settings["character"]]
        self.setToolTip(f"ThoughtSprite · {name} · Lv.{state.level} · {state.source}")
