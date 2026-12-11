import json
from dataclasses import asdict

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QFormLayout, QMainWindow, QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget

from src.adapters.uia_rules import allowed
from src.ui.settings_window import button, label


class DiagnosticsWindow(QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.calibration_spec = None
        self.setWindowTitle("ThoughtSprite Desktop · 诊断")
        self.resize(680, 630)
        root = QWidget(objectName="Panel")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(label("连接诊断", "Title"))
        self.output = QPlainTextEdit(readOnly=True)
        layout.addWidget(self.output, 1)
        layout.addWidget(button("启用并重新识别思考档位", controller.enable_effort_tracking))
        layout.addWidget(label("局部视觉校准", "Section"))
        help_text = label("只框选档位按钮。填入相对于客户端的坐标（设备无关像素），在 4 秒内切回 ChatGPT。用相同区域校准至少两个档位。")
        help_text.setWordWrap(True)
        layout.addWidget(help_text)
        form = QFormLayout()
        self.edge = QComboBox()
        self.edge.addItem("距客户端顶部", "top")
        self.edge.addItem("距客户端底部", "bottom")
        form.addRow("垂直基准", self.edge)
        self.inputs = []
        for name, lower, upper, default in (("距左侧 X", 0, 5000, 160), ("距所选边 Y", 0, 165, 40),
                                              ("宽度", 36, 220, 100), ("高度", 14, 64, 32)):
            field = QSpinBox(minimum=lower, maximum=upper, value=default)
            form.addRow(name, field)
            self.inputs.append(field)
        self.choice = QComboBox(editable=True)
        self.choice.addItems(["Instant", "Low", "Medium", "High", "Extra High", "Max", "Ultra", "Standard", "Extended", "Heavy"])
        form.addRow("当前档位文本", self.choice)
        layout.addLayout(form)
        self.feedback = label("在设置中启用局部视觉匹配后即可校准。")
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        self.capture = button("延迟 4 秒取样", self.schedule, "Primary")
        layout.addWidget(self.capture)
        layout.addWidget(button("清除本次运行的样本", self.clear_samples))
        self.countdown = QTimer(self, singleShot=True, interval=4000)
        self.countdown.timeout.connect(self.take_sample)
        self.sample = None

    def update_details(self, target, state, nodes, status):
        details = {"status": status, "display": asdict(state), "target": asdict(target) if target else None,
                   "relevant_controls": nodes}
        snapshot = json.dumps(details, ensure_ascii=False, indent=2)
        if snapshot != self.output.toPlainText():
            self.output.setPlainText(snapshot)

    def schedule(self):
        target = self.controller.target
        if not self.controller.settings["vision"] or not target or not target.visible:
            self.feedback.setText("请先启用视觉匹配并连接一个可见的 ChatGPT 窗口。")
            return
        effort = self.choice.currentText().strip()
        if not allowed(effort):
            self.feedback.setText("请输入已知档位标签，避免从聊天区域取样。")
            return
        spec = self.edge.currentData(), *(field.value() for field in self.inputs)
        self.sample = (target.hwnd, target.pid), spec, effort
        self.capture.setEnabled(False)
        self.countdown.start()
        self.feedback.setText("请立即切回目标窗口，确保指定区域显示完整档位按钮。")

    def take_sample(self):
        self.capture.setEnabled(True)
        if self.sample and self.controller.settings["vision"]:
            identity, spec, effort = self.sample
            self.calibration_spec = spec
            self.controller.calibrate(identity, spec, effort)

    def calibrated(self, success, count):
        self.feedback.setText(f"取样成功 · 当前共有 {count} 个档位样本。" if success else "取样失败 · 请检查窗口焦点、遮挡与区域坐标。")

    def clear_samples(self):
        self.countdown.stop()
        self.capture.setEnabled(True)
        self.calibration_spec = None
        self.controller.reset_vision()
        self.feedback.setText("已清除视觉样本。")
