"""Native integration fixture with public control labels and a deliberately private edit."""

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QGroupBox, QLabel, QLineEdit, QPushButton, QRadioButton, QSlider, QVBoxLayout, QWidget


def main(directory, mode):
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    localized = mode == "codex-popup-localized"
    is_codex_popup = localized or mode in ("codex-popup", "codex-popup-anonymous", "codex-popup-labels")
    window = QWidget()
    window.setWindowTitle("ThoughtSprite integration fixture")
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    window.setGeometry(110, 110, 500, 360)
    layout = QVBoxLayout(window)
    if mode == "picker":
        model = QPushButton("Select model, GPT-5")
        layout.addWidget(model)
        effort = QPushButton("Reasoning effort: Extended")
        layout.addWidget(effort)
        popup = QGroupBox("Thinking time")
        popup_layout = QVBoxLayout(popup)
        standard = QRadioButton("Standard")
        extended = QRadioButton("Extended")
        extended.setChecked(True)
        popup_layout.addWidget(standard)
        popup_layout.addWidget(extended)
        layout.addWidget(popup)
        popup.hide()
    elif mode == "slider":
        effort = QSlider(Qt.Orientation.Horizontal)
        effort.setAccessibleName("Reasoning effort")
        effort.setRange(1, 6)
        effort.setValue(2)
        layout.addWidget(effort)
    private = QLineEdit("private smoke-test text")
    private.setAccessibleName("private smoke-test label")
    layout.addWidget(private)
    layout.addStretch()
    unrelated = QPushButton("Explain reasoning effort in a private chat")
    layout.addWidget(unrelated)
    unrelated_choice = QRadioButton("Heavy")
    unrelated_choice.setChecked(True)
    layout.addWidget(unrelated_choice)
    if mode == "modern":
        top = QRadioButton("High")
        top.setChecked(True)
        layout.insertWidget(0, top)
        summary = QPushButton("Choose an option")
        summary.setAccessibleName("High ›")
        layout.addWidget(summary)
        effort = QSlider(Qt.Orientation.Horizontal)
        effort.setAccessibleName("Thinking")
        effort.setRange(1, 4)
        effort.setValue(3)
        layout.addWidget(effort)
    elif is_codex_popup:
        # A composer popover overlays the window without moving its launcher.
        window.resize(720, 460)
        layout.insertWidget(0, QLabel("High"))
        layout.insertWidget(2, QLabel("Ultra"))
        launcher = QPushButton("" if mode == "codex-popup-anonymous" else "选择推理强度", window)
        if localized:
            launcher.setAccessibleName("GPT-6.2 Sol 极高")
        launcher.setGeometry(151, 415, 116, 26)
        popover = QGroupBox(window)
        popover.setGeometry(11, 309, 256, 94)
        popover_layout = QVBoxLayout(popover)
        current = QLabel("Extra High" if localized else "Ultra", alignment=Qt.AlignmentFlag.AlignCenter)
        popover_layout.addWidget(current)
        if mode == "codex-popup-labels":
            model = QLabel("GPT-6.2 Sol", alignment=Qt.AlignmentFlag.AlignCenter)
            popover_layout.addWidget(model)
            decoration = QWidget()
            decoration.setFixedHeight(22)
            decoration.setStyleSheet("background: #7463fc; border-radius: 10px")
            popover_layout.addWidget(decoration)
            effort = None
        else:
            model = QPushButton("GPT-6.2 Sol ›")
            popover_layout.addWidget(model)
            effort = QSlider(Qt.Orientation.Horizontal)
            effort.setRange(1, 6)
            effort.setValue(4 if localized else 6)
            popover_layout.addWidget(effort)
        popover.hide()
        decoy = QLabel("High", window)
        decoy.setGeometry(450, 310, 54, 23)
        if mode == "codex-popup-labels":
            # Standalone labels in the same search region do not form a popover.
            body_level = QLabel("Ultra", window)
            body_level.setGeometry(250, 270, 116, 18)
            body_model = QLabel("GPT-6.2 Sol", window)
            body_model.setGeometry(250, 290, 116, 20)
        elif mode == "codex-popup-anonymous":
            unrelated_group = QGroupBox(window)
            unrelated_group.setGeometry(11, 132, 256, 94)
            unrelated_layout = QVBoxLayout(unrelated_group)
            unrelated_layout.addWidget(QLabel("High"))
            unrelated_layout.addWidget(QPushButton("GPT-6.2 Sol ›"))
            unrelated_layout.addWidget(QSlider(Qt.Orientation.Horizontal))
    elif mode == "codex-closed":
        window.resize(720, 460)
        summary = QPushButton("GPT-6.2 Sol", window)
        summary.setAccessibleName("GPT-6.2 Sol Ultra")
        summary.setGeometry(145, 414, 142, 28)
        body_high = QPushButton("GPT-6.2 Sol High", window)
        body_high.setGeometry(145, 102, 142, 28)
        body_ultra = QPushButton("GPT-6.2 Sol Ultra", window)
        body_ultra.setGeometry(145, 158, 142, 28)
        unrelated_stop = QPushButton("Stop", window)
        unrelated_stop.setGeometry(560, 101, 45, 28)
        stop_work = QPushButton("停止", window)
        stop_work.setGeometry(560, 414, 45, 28)
        stop_work.hide()
        send_work = QPushButton("发送", window)
        send_work.setGeometry(560, 414, 45, 28)
        send_work.setEnabled(False)
    window.show()
    (directory / "window").write_text(str(int(window.winId())))

    def respond():
        if (directory / "update").exists():
            (directory / "update").unlink()
            if mode == "slider":
                effort.setValue(5)
            elif mode == "modern":
                effort.setValue(4)
                summary.setAccessibleName("Extra High ›")
            window.move(window.x() + 35, window.y() + 25)
        if mode == "picker" and (directory / "open-picker").exists():
            (directory / "open-picker").unlink()
            effort.hide()
            popup.show()
        if mode == "picker" and (directory / "select-standard").exists():
            (directory / "select-standard").unlink()
            standard.setChecked(True)
        if mode == "picker" and (directory / "close-picker").exists():
            (directory / "close-picker").unlink()
            popup.hide()
            effort.setText("Thinking time")
            effort.show()
        if mode == "picker" and (directory / "report-longer").exists():
            (directory / "report-longer").unlink()
            effort.setText("Thinking time: Longer")
        if mode == "modern" and (directory / "hide-summary").exists():
            (directory / "hide-summary").unlink()
            summary.hide()
        if is_codex_popup and (directory / "open-popover").exists():
            (directory / "open-popover").unlink()
            popover.show()
            popover.raise_()
        if is_codex_popup and (directory / "select-high").exists():
            (directory / "select-high").unlink()
            current.setText("High")
            if effort is not None:
                effort.setValue(3)
        if is_codex_popup and (directory / "close-popover").exists():
            (directory / "close-popover").unlink()
            popover.hide()
            if localized and current.text() != "Extra High":
                launcher.setAccessibleName(f"GPT-6.2 Sol {current.text()}")
        if mode == "codex-closed" and (directory / "change-conversation").exists():
            (directory / "change-conversation").unlink()
            summary.hide()
            window.setWindowTitle("ThoughtSprite second conversation fixture")
        if mode == "codex-closed":
            for marker, visible in (("work-start", True), ("work-stop", False)):
                if (directory / marker).exists():
                    (directory / marker).unlink()
                    stop_work.setVisible(visible)
                    send_work.setVisible(not visible)
        requested_effort = directory / "effort.txt"
        if mode == "codex-closed" and requested_effort.exists():
            label = requested_effort.read_text(encoding="utf-8")
            if label:
                requested_effort.unlink()
                summary.setAccessibleName(f"GPT-6.2 Sol {label}")
                summary.show()
        if (directory / "minimize").exists():
            (directory / "minimize").unlink()
            window.showMinimized()
        if (directory / "close-ui").exists():
            (directory / "close-ui").unlink()
            window.close()
            window.destroy()
        if (directory / "open-ui").exists():
            (directory / "open-ui").unlink()
            window.showNormal()
            (directory / "window").write_text(str(int(window.winId())))
        if (directory / "quit").exists():
            app.quit()

    timer = QTimer(interval=30)
    timer.timeout.connect(respond)
    timer.start()
    QTimer.singleShot(40000 if mode == "codex-closed" else 20000, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), sys.argv[2].removeprefix("--") if len(sys.argv) > 2 else "slider"))
