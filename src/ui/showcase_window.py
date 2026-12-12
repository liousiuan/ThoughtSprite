from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QMainWindow, QPushButton, QVBoxLayout, QWidget

from src.avatar.stage import AvatarStage
from src.ui.settings_window import label, level_slider


class ShowcaseWindow(QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.registry = controller.registry
        self.settings = controller.settings
        self.current = None
        self.resize(800, 720)
        self.setMinimumSize(520, 490)
        root = QWidget(objectName="Panel")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)
        header = QHBoxLayout()
        self.character_name = label(self.registry.name, "Title")
        header.addWidget(self.character_name)
        header.addStretch()
        self.modes = QButtonGroup(self, exclusive=True)
        for i, name in enumerate(("自动跟随", "手动预览")):
            tab = QPushButton(name, checkable=True)
            self.modes.addButton(tab, i)
            header.addWidget(tab)
        self.modes.button(0).setChecked(True)
        self.modes.idClicked.connect(self.change_mode)
        layout.addLayout(header)
        self.stage = AvatarStage(self.registry, self.settings, sky=True)
        layout.addWidget(self.stage, 1)
        footer = QFrame(objectName="Card")
        controls = QVBoxLayout(footer)
        controls.setContentsMargins(18, 11, 18, 13)
        controls.setSpacing(9)
        heading = QHBoxLayout()
        self.form_name = label(f"Lv.1   {self.registry[1].name}", "Section")
        heading.addWidget(self.form_name)
        heading.addStretch()
        self.status = label("等待 ChatGPT")
        self.status.setWordWrap(True)
        self.status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        heading.addWidget(self.status)
        controls.addLayout(heading)
        self.slider = level_slider()
        self.slider.setEnabled(False)
        self.slider.valueChanged.connect(self.show_level)
        controls.addWidget(self.slider)
        levels = QHBoxLayout()
        self.level_names = {}
        for level in range(1, 7):
            if level > 1:
                levels.addStretch()
            name = label(self.registry[level].name)
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            levels.addWidget(name)
            self.level_names[level] = name
        controls.addLayout(levels)
        layout.addWidget(footer)
        self.set_registry(self.registry)
        self.settings.changed.connect(lambda _: self.stage.refresh_animation())

    def set_registry(self, registry):
        self.registry = registry
        self.stage.set_registry(registry)
        self.setWindowTitle(f"ThoughtSprite Desktop · {registry.name}")
        self.character_name.setText(registry.name)
        for level, widget in self.level_names.items():
            widget.setText(registry[level].name)
        self.show_level(self.stage.level)

    def change_mode(self, mode):
        self.slider.setEnabled(mode == 1)
        if self.current:
            self.update_status(self.current)

    def show_level(self, level):
        self.stage.set_level(level)
        self.form_name.setText(f"Lv.{level}   {self.registry[level].name}")

    def update_status(self, state):
        self.current = state
        if self.modes.checkedId() == 1:
            self.status.setText("本地手动预览")
            return
        self.status.setText(" · ".join(part for part in (str(state.source), state.model, state.effort,
                                                         "未映射" if not state.mapped else "") if part))
        with QSignalBlocker(self.slider):
            self.slider.setValue(state.level)
        self.show_level(state.level)
