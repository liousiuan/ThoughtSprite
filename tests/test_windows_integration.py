import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest

from src.adapters.uia_detector import ReasoningEffortDetector
from src.adapters.window_detector import PACKAGE, ChatGPTWindowDetector, foreground_window
from src.core.state import Source, StateManager, mapped_level


def wait_for(function):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        result = function()
        if result:
            return result
        time.sleep(0.1)
    pytest.fail("Native fixture did not reach the requested state within five seconds")


def test_native_window_uia_events_and_minimization(tmp_path):
    detector = ChatGPTWindowDetector()
    detector.candidates()
    if detector.last_error:
        pytest.skip(f"Interactive desktop unavailable ({detector.last_error})")
    script = Path(__file__).with_name("windows_fixture.py")
    with subprocess.Popen([sys.executable, str(script), str(tmp_path)]) as fixture:
        uia = None
        try:
            handle_file = tmp_path / "window"
            hwnd = int(wait_for(lambda: handle_file.read_text() if handle_file.exists() else ""))
            target = wait_for(lambda: detector.read(hwnd))
            assert target.visible and target.dpi >= 96
            assert not PACKAGE.fullmatch(target.package)
            assert detector.choose((hwnd, target.pid)) == target
            assert detector.choose((hwnd, target.pid + 1), allow_discovery=False) is None
            assert all(item.hwnd != hwnd for item in detector.candidates())
            event = threading.Event()
            sys.coinit_flags = 0
            uia = ReasoningEffortDetector(event.set)
            evidence = uia.read(target)
            assert evidence.source == Source.UIA and evidence.position == (1, 6)
            assert len(uia.nodes) == 1 and uia.nodes[0]["type"] == "Slider"
            assert uia.event_mode and uia.watched
            event.clear()
            (tmp_path / "update").touch()
            assert event.wait(3), "Real UI Automation event did not reach the callback"
            moved = wait_for(lambda: item if (item := detector.read(hwnd)) and item.rect != target.rect else None)
            assert uia.read(moved).position == (4, 6)
            uia.close()
            assert uia.read(moved).position == (4, 6) and uia.event_mode
            (tmp_path / "minimize").touch()
            wait_for(lambda: not detector.read(hwnd).visible)
        finally:
            if uia:
                uia.close()
            (tmp_path / "quit").touch()
            fixture.wait(timeout=5)


def test_native_picker_updates_avatar_from_popup_and_closed_button(tmp_path):
    detector = ChatGPTWindowDetector()
    detector.candidates()
    if detector.last_error:
        pytest.skip(f"Interactive desktop unavailable ({detector.last_error})")
    script = Path(__file__).with_name("windows_fixture.py")
    with subprocess.Popen([sys.executable, str(script), str(tmp_path), "--picker"]) as fixture:
        uia = None
        try:
            handle_file = tmp_path / "window"
            hwnd = int(wait_for(lambda: handle_file.read_text() if handle_file.exists() else ""))
            target = wait_for(lambda: detector.read(hwnd))
            identity = target.hwnd, target.pid
            model = "GPT-5"
            manager = StateManager()
            settings = {"auto_effort": True, "manual_level": 1, "mapping": {"GPT-5|standard": 2, "GPT-5|longer": 5}}
            sys.coinit_flags = 0
            event = threading.Event()
            uia = ReasoningEffortDetector(event.set)

            def verify(effort, level):
                def read_expected():
                    evidence = uia.read(target)
                    return evidence if evidence.effort.casefold() == effort else None

                evidence = wait_for(read_expected)
                assert evidence.source == Source.UIA
                assert evidence.model == model
                manager.remember(identity, evidence)
                assert manager.display(identity, evidence, settings).level == level
                assert not any(node.get("name") in {"Heavy", "private smoke-test label", "private smoke-test text"}
                               for node in uia.nodes)

            verify("extended", 4)
            (tmp_path / "open-picker").touch()
            wait_for(lambda: uia.read(target).effort.casefold() == "extended" and any(
                node.get("name") == "Thinking time" for node in uia.nodes))
            # Qt's native radio provider can change the selection without a UIA event.
            # Repeat the read as the worker does during polling.
            (tmp_path / "select-standard").touch()
            verify("standard", 2)
            (tmp_path / "close-picker").touch()
            wait_for(lambda: not uia.read(target).effort and any(
                node.get("name") == "Thinking time" and node.get("type") == "Button" for node in uia.nodes))
            cached = manager.display(identity, uia.read(target), settings)
            assert cached.source == Source.LAST and cached.level == 2
            (tmp_path / "report-longer").touch()
            verify("longer", 5)
        finally:
            if uia:
                uia.close()
            (tmp_path / "quit").touch()
            fixture.wait(timeout=5)


def test_native_modern_reasoning_slider_detects_four_dedicated_positions(tmp_path):
    detector = ChatGPTWindowDetector()
    detector.candidates()
    if detector.last_error:
        pytest.skip(f"Interactive desktop unavailable ({detector.last_error})")
    script = Path(__file__).with_name("windows_fixture.py")
    with subprocess.Popen([sys.executable, str(script), str(tmp_path), "--modern"]) as fixture:
        uia = None
        try:
            handle_file = tmp_path / "window"
            hwnd = int(wait_for(lambda: handle_file.read_text() if handle_file.exists() else ""))
            target = wait_for(lambda: detector.read(hwnd))
            sys.coinit_flags = 0
            event = threading.Event()
            uia = ReasoningEffortDetector(event.set)
            evidence = uia.read(target)
            assert evidence.source == Source.UIA
            assert mapped_level(evidence, {}) == 4
            assert not any(node.get("type") == "RadioButton" and node.get("name") == "High" for node in uia.nodes)
            event.clear()
            (tmp_path / "update").touch()
            assert event.wait(3), "Reasoning slider did not notify the native UIA listener"
            moved = wait_for(lambda: item if (item := detector.read(hwnd)) and item.rect != target.rect else None)
            changed = uia.read(moved)
            assert changed.source == Source.UIA
            assert mapped_level(changed, {}) == 5
            (tmp_path / "hide-summary").touch()
            wait_for(lambda: uia.read(moved).position == (3, 4))
        finally:
            if uia:
                uia.close()
            (tmp_path / "quit").touch()
            fixture.wait(timeout=5)


def test_application_updates_overlay_from_pinned_uia_worker(tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from src.core.application import Application
    from src.services.settings import Settings

    detector = ChatGPTWindowDetector()
    detector.candidates()
    if detector.last_error:
        pytest.skip(f"Interactive desktop unavailable ({detector.last_error})")
    script = Path(__file__).with_name("windows_fixture.py")
    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(str(tmp_path / "application.ini"), QSettings.Format.IniFormat))
    settings.set("auto_connect", False)
    settings.set("enabled", False)
    settings.set("auto_effort", False)
    settings.set("uia", False)
    sys.coinit_flags = 0
    with subprocess.Popen([sys.executable, str(script), str(tmp_path), "--modern"]) as fixture:
        controller = None
        try:
            handle_file = tmp_path / "window"
            hwnd = int(wait_for(lambda: handle_file.read_text() if handle_file.exists() else ""))
            target = wait_for(lambda: detector.read(hwnd))
            controller = Application(app, settings)
            controller.tracker.pinned = target.hwnd, target.pid
            controller.tracker.refresh()
            assert controller.request.identity is None
            controller.enable_effort_tracking()

            def stage_has_level(level):
                app.processEvents()
                return controller.evidence.source == Source.UIA and controller.overlay.stage.level == level

            wait_for(lambda: stage_has_level(4))
            (tmp_path / "update").touch()
            wait_for(lambda: stage_has_level(5))
        finally:
            if controller:
                app.aboutToQuit.disconnect(controller.close)
                controller.close()
            (tmp_path / "quit").touch()
            fixture.wait(timeout=5)


@pytest.mark.parametrize("mode", ("codex-popup", "codex-popup-anonymous", "codex-popup-labels", "codex-popup-localized", "codex-closed"))
def test_application_follows_desktop_reasoning_controls(tmp_path, mode):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from src.core.application import Application
    from src.services.settings import Settings

    detector = ChatGPTWindowDetector()
    detector.candidates()
    if detector.last_error:
        pytest.skip(f"Interactive desktop unavailable ({detector.last_error})")
    script = Path(__file__).with_name("windows_fixture.py")
    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(str(tmp_path / "application.ini"), QSettings.Format.IniFormat))
    settings.set("auto_connect", False)
    settings.set("enabled", False)
    sys.coinit_flags = 0
    with subprocess.Popen([sys.executable, str(script), str(tmp_path), f"--{mode}"]) as fixture:
        controller = None
        try:
            handle_file = tmp_path / "window"
            hwnd = int(wait_for(lambda: handle_file.read_text() if handle_file.exists() else ""))
            target = wait_for(lambda: detector.read(hwnd))
            controller = Application(app, settings)
            controller.tracker.pinned = target.hwnd, target.pid
            controller.tracker.refresh()

            def wait_stage(source, level, effort, model="", raw_effort=None):
                def matches():
                    app.processEvents()
                    display = controller.state.display(controller.identity, controller.evidence, controller.settings)
                    return ((display.source, controller.overlay.stage.level, display.effort, display.model) == (
                        source, level, effort, model) and (raw_effort is None or controller.evidence.effort == raw_effort))

                wait_for(matches)

            if mode == "codex-closed":
                # The composer exposes the full label even when the menu has never opened.
                wait_stage(Source.UIA, 6, "Ultra", "GPT-6.2 Sol")
                levels = (("轻度", "Light"), ("中", "Medium"), ("高", "High"), ("极高", "Extra High"), ("Max", "Max"), ("Ultra", "Ultra"))
                for level, (label, display_label) in enumerate(levels, 1):
                    temporary = tmp_path / "new-effort.txt"
                    temporary.write_text(label, encoding="utf-8")
                    temporary.replace(tmp_path / "effort.txt")
                    wait_stage(Source.UIA, level, display_label, "GPT-6.2 Sol", label)
                original_identity = controller.identity
                (tmp_path / "change-conversation").touch()
                wait_stage(Source.UNKNOWN, 1, "")
                assert controller.identity == original_identity and original_identity not in controller.state.last
                (tmp_path / "effort.txt").write_text("Max", encoding="utf-8")
                wait_stage(Source.UIA, 5, "Max", "GPT-6.2 Sol")
                return

            if mode == "codex-popup-localized":
                wait_stage(Source.UIA, 4, "Extra High", "GPT-6.2 Sol", "极高")
                (tmp_path / "open-popover").touch()
                wait_stage(Source.UIA, 4, "Extra High", "GPT-6.2 Sol", "Extra High")
                (tmp_path / "select-high").touch()
                wait_stage(Source.UIA, 3, "High", "GPT-6.2 Sol")
                (tmp_path / "close-popover").touch()
                wait_stage(Source.UIA, 3, "High", "GPT-6.2 Sol")
                return

            def has_initial_read():
                app.processEvents()
                if mode != "codex-popup-anonymous":
                    return any(node.get("name") == "选择推理强度" for node in controller.nodes)
                return controller.status.startswith("UIA ")

            # Neither free text nor an unrelated body section with the same controls provides a reading.
            wait_for(has_initial_read)
            wait_stage(Source.UNKNOWN, 1, "")
            (tmp_path / "open-popover").touch()
            wait_stage(Source.UIA, 6, "Ultra", "GPT-6.2 Sol")
            (tmp_path / "select-high").touch()
            wait_stage(Source.UIA, 3, "High", "GPT-6.2 Sol")
            (tmp_path / "close-popover").touch()
            wait_stage(Source.LAST, 3, "High", "GPT-6.2 Sol")
        finally:
            if controller:
                app.aboutToQuit.disconnect(controller.close)
                controller.close()
            (tmp_path / "quit").touch()
            fixture.wait(timeout=5)


def test_codex_composer_controls_thinking_with_manual_level_and_tray_toggle(tmp_path, monkeypatch):
    from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
    from PySide6.QtGui import QCursor, QDesktopServices, QTextDocument
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    from src.core.application import Application
    from src.services.codex_work import CodexWorkReader
    from src.services.settings import Settings
    from src.ui.codex_work_panel import NOTICE_GAP, NOTICE_SECONDS
    from test_codex_work import WorkFixture

    sys.coinit_flags = 0
    app = QApplication.instance() or QApplication([])
    cursor = QCursor.pos()
    work = WorkFixture(tmp_path)
    first_id = "00000000-0000-4000-8000-000000000001"
    second_id = "00000000-0000-4000-8000-000000000002"
    third_id = "00000000-0000-4000-8000-000000000003"
    rollout = work.thread(first_id, updated_at=3)
    second = work.thread(second_id, title="资料整理", updated_at=2)
    third = work.thread(third_id, title="检查构建", updated_at=1)
    opened = []
    accepted = True

    def accept_url(url):
        opened.append(url.toString())
        return accepted

    monkeypatch.setattr(QDesktopServices, "openUrl", accept_url)
    monkeypatch.setattr("src.services.effort_worker.CodexWorkReader", lambda: CodexWorkReader(tmp_path))
    settings = Settings(QSettings(str(tmp_path / "gesture.ini"), QSettings.Format.IniFormat))
    settings.set("auto_connect", False)
    settings.set("auto_effort", False)
    settings.set("manual_level", 2)
    script = Path(__file__).with_name("windows_fixture.py")
    with subprocess.Popen([sys.executable, str(script), str(tmp_path), "--codex-closed"]) as fixture:
        controller = None
        other_window = None
        try:
            handle_file = tmp_path / "window"
            hwnd = int(wait_for(lambda: handle_file.read_text() if handle_file.exists() else ""))
            target = wait_for(lambda: ChatGPTWindowDetector().read(hwnd))
            monkeypatch.setattr("src.services.window_tracker.is_codex_process",
                                lambda pid: pid == target.pid and fixture.poll() is None)
            controller = Application(app, settings)
            native_read = controller.tracker.detector.read

            def read_packaged_fixture(*args, **kwargs):
                window = native_read(*args, **kwargs)
                if window and window.hwnd == hwnd:
                    return replace(window, package="OpenAI.Codex_2p2nqsd0c76g0")
                return window

            controller.tracker.detector.read = read_packaged_fixture
            controller.tracker.pinned = target.hwnd, target.pid
            controller.tracker.refresh()
            assert controller.request.activity and not controller.request.uia
            controller.tray.level_label.trigger()
            assert controller.overlay.caption.isHidden()
            controller.tray.level_label.trigger()
            assert not controller.overlay.caption.isHidden()

            def thought_matches(active):
                app.processEvents()
                return (controller.status.startswith("UIA ") and controller.overlay.stage.thinking == active
                        and controller.overlay.stage.thought.currentValue() == float(active))

            wait_for(lambda: thought_matches(False))
            (tmp_path / "work-start").touch()
            wait_for(lambda: thought_matches(True))
            assert controller.overlay.stage.current_pose()[0] == (("think", 1.),)
            assert controller.overlay.stage.level == 2
            for form in controller.registry.forms.values():
                assert {"think", "wave", "cheer"} <= form.poses.keys()
            (tmp_path / "work-stop").touch()
            wait_for(lambda: thought_matches(False))
            assert controller.overlay.codex_panel.notice is None

            (tmp_path / "work-start").touch()
            wait_for(lambda: thought_matches(True))
            (tmp_path / "minimize").touch()

            def minimized():
                app.processEvents()
                return not controller.target.visible and controller.status.startswith("Codex 窗口不可见")

            wait_for(minimized)
            assert controller.overlay.stage.thinking and controller.overlay.isVisible()
            assert controller.overlay.codex_panel.notice is None

            work.append(rollout, type="task_started", turn_id="flight-test")
            work.append(rollout, "response_item", type="message", role="assistant", phase="commentary",
                        content=[{"text": "正在检查桌面精灵"}])
            work.append(second, type="task_started", turn_id="second")
            work.append(second, "response_item", type="message", role="assistant", phase="commentary",
                        content=[{"text": "正在整理资料"}])
            work.append(third, type="task_started", turn_id="third")
            panel = controller.overlay.codex_panel
            other_window = QWidget()
            other_window.setGeometry(60, 60, 320, 240)
            other_window.show()
            other_window.activateWindow()
            app.processEvents()
            foreground = foreground_window()
            stage = controller.overlay.stage
            art = stage.avatar_rect().toAlignedRect()
            QCursor.setPos(stage.mapToGlobal(art.center()))

            def card_shows(widget, heading, *lines):
                app.processEvents()
                text = widget.details.text()
                if widget.details.textFormat() == Qt.TextFormat.RichText:
                    document = QTextDocument()
                    document.setHtml(text)
                    text = document.toPlainText()
                return (widget.isVisible() and widget.heading.text() == heading and all(line in text for line in lines))

            progress = panel.progress_panel
            wait_for(lambda: card_shows(progress, "Codex 正在处理 3 项任务",
                                        "窗口最小化测试\n正在检查桌面精灵", "资料整理\n正在整理资料",
                                        "检查构建\n等待 Codex 发布进度"))
            QCursor.setPos(progress.geometry().center())
            work.append(second, "response_item", type="message", role="assistant", phase="commentary",
                        content=[{"text": "已分类，正在核对"}])
            wait_for(lambda: card_shows(progress, "Codex 正在处理 3 项任务",
                                        "窗口最小化测试\n正在检查桌面精灵", "资料整理\n已分类，正在核对"))
            assert foreground_window() == foreground
            art.moveTopLeft(stage.mapToGlobal(art.topLeft()))
            assert not progress.geometry().intersects(art)
            details = progress.details
            document = QTextDocument()
            document.setDocumentMargin(0)
            document.setDefaultFont(details.font())
            document.setHtml(details.text())
            document.setTextWidth(details.width())
            hits = [y for y in range(details.height())
                    if document.documentLayout().anchorAt(QPointF(8, y)) == second_id]
            assert hits
            QTest.mouseClick(details, Qt.MouseButton.LeftButton, pos=QPoint(8, hits[len(hits) // 2]))
            assert opened == [f"codex://threads/{second_id}"]
            assert not progress.isVisible()
            other_target = ChatGPTWindowDetector().read(int(other_window.winId()))
            monkeypatch.setattr(controller.tracker.detector, "choose", lambda *_args, **_kwargs: other_target)
            controller.tracker.refresh()
            assert controller.target.hwnd == other_target.hwnd and controller.request.activity
            clock = [time.monotonic()]
            monkeypatch.setattr("src.ui.codex_work_panel.monotonic", lambda: clock[0])
            work.append(rollout, type="task_complete", turn_id="flight-test", completed_at=int(time.time()))
            wait_for(lambda: card_shows(panel.panel, "工作已结束", "窗口最小化测试"))
            assert controller.overlay.stage.thinking
            notice = panel.notice_shown

            work.append(second, type="task_complete", turn_id="second", completed_at=int(time.time()))
            work.append(third, type="turn_aborted", turn_id="third")
            controller.worker.changed.set()
            wait_for(lambda: card_shows(panel.panel, "工作已结束", "窗口最小化测试") and len(panel.notices) == 3)
            assert panel.notice_shown == notice
            assert not controller.overlay.stage.thinking and not ChatGPTWindowDetector().read(hwnd).visible
            assert foreground_window() == foreground
            assert len(controller.announced_work) == 3

            accepted = False
            QTest.mouseClick(panel.panel.heading, Qt.MouseButton.LeftButton)
            assert opened[-1] == f"codex://threads/{first_id}"
            assert panel.panel.isVisible() and len(panel.notices) == 3
            accepted = True
            QTest.mouseClick(panel.panel.heading, Qt.MouseButton.LeftButton)
            assert opened[-1] == f"codex://threads/{first_id}"
            assert not panel.panel.isVisible() and len(panel.notices) == 2
            # A direct link may activate a different window in the same desktop app.
            other_target = replace(other_target, package="OpenAI.Codex_2p2nqsd0c76g0")
            controller.tracker.refresh()
            assert controller.codex_identity == (other_target.hwnd, other_target.pid)
            assert len(panel.notices) == 2
            clock[0] += NOTICE_GAP + .01
            wait_for(lambda: card_shows(panel.panel, "工作已结束", "资料整理"))
            QTest.mousePress(panel.panel, Qt.MouseButton.LeftButton)
            clock[0] += NOTICE_SECONDS + .01
            panel.update()
            assert not panel.panel.isVisible()
            clock[0] += NOTICE_GAP + .01
            wait_for(lambda: card_shows(panel.panel, "工作已中断", "检查构建"))
            click_count = len(opened)
            QTest.mouseRelease(panel.panel, Qt.MouseButton.LeftButton)
            assert len(opened) == click_count
            QTest.mouseClick(panel.panel.details, Qt.MouseButton.LeftButton)
            assert opened[-1] == f"codex://threads/{third_id}"

            settings.set("codex_task_feedback", False)
            assert not panel.panel.isVisible() and not panel.notices
        finally:
            QCursor.setPos(cursor)
            if controller:
                app.aboutToQuit.disconnect(controller.close)
                controller.close()
            if other_window:
                other_window.close()
            (tmp_path / "quit").touch()
            fixture.wait(timeout=5)


def test_codex_overlay_stays_after_window_closes_until_process_exits(tmp_path, monkeypatch):
    from PySide6.QtCore import QRect, QSettings
    from PySide6.QtWidgets import QApplication

    from src.adapters.window_detector import CODEX_PACKAGE
    from src.core.application import Application
    from src.services.codex_work import CodexWorkReader
    from src.services.settings import Settings
    from test_codex_work import WorkFixture

    sys.coinit_flags = 0
    app = QApplication.instance() or QApplication([])
    work = WorkFixture(tmp_path)
    rollout = work.thread("00000000-0000-4000-8000-000000000004", title="后台任务")
    settings = Settings(QSettings(str(tmp_path / "background.ini"), QSettings.Format.IniFormat))
    monkeypatch.setattr("src.services.effort_worker.CodexWorkReader", lambda: CodexWorkReader(tmp_path))
    script = Path(__file__).with_name("windows_fixture.py")
    with subprocess.Popen([sys.executable, str(script), str(tmp_path), "--codex-closed"]) as fixture:
        controller = None
        try:
            handle_file = tmp_path / "window"
            hwnd = int(wait_for(lambda: handle_file.read_text() if handle_file.exists() else ""))
            detector = ChatGPTWindowDetector()
            process = wait_for(lambda: detector.read(hwnd)).pid

            def fixture_pid():
                return process if fixture.poll() is None else None

            def fixture_window(*_args, **_kwargs):
                handle = handle_file.read_text().strip()
                target = detector.read(int(handle)) if handle else None
                if target and target.visible:
                    return replace(target, package=CODEX_PACKAGE)
                return None

            monkeypatch.setattr("src.services.window_tracker.find_codex_process", fixture_pid)
            monkeypatch.setattr("src.services.window_tracker.is_codex_process", lambda pid: pid == fixture_pid())
            controller = Application(app, settings)
            monkeypatch.setattr(controller.tracker.detector, "choose", fixture_window)
            controller.tracker.refresh()
            work.append(rollout, type="task_started", turn_id="working")

            def ready():
                app.processEvents()
                return controller.overlay.stage.level == 6 and controller.overlay.stage.thinking

            wait_for(ready)
            overlay = controller.overlay
            before = QRect(overlay.geometry())
            (tmp_path / "close-ui").touch()

            def in_background():
                app.processEvents()
                return controller.target is None and controller.status.startswith("Codex 正在后台运行")

            wait_for(in_background)
            assert detector.read(hwnd) is None and fixture.poll() is None
            assert overlay.isVisible() and overlay.geometry() == before
            assert settings["standalone_desktop"] and controller.request.activity and not controller.request.uia
            assert overlay.stage.level == 6 and overlay.stage.thinking
            controller.select_character("deepseek")
            assert overlay.stage.registry.name == "DeepSeek"
            assert overlay.geometry() == before and overlay.stage.level == 6 and overlay.stage.thinking
            assert settings["auto_effort"] and controller.request.activity

            work.append(rollout, "response_item", type="message", role="assistant", phase="commentary",
                        content=[{"text": "关窗后继续工作"}])

            def current_progress():
                app.processEvents()
                return bool(controller.codex_work) and controller.codex_work[0].progress == "关窗后继续工作"

            wait_for(current_progress)
            work.append(rollout, type="task_complete", turn_id="working", completed_at=int(time.time()))

            def notice():
                app.processEvents()
                return overlay.codex_panel.panel.isVisible() and overlay.codex_panel.panel.heading.text() == "工作已结束"

            wait_for(notice)
            assert not overlay.stage.thinking
            settings.set("codex_gestures", False)
            settings.set("codex_task_feedback", False)
            assert overlay.isVisible() and not controller.request.activity

            (tmp_path / "open-ui").touch()

            def connected_again():
                app.processEvents()
                return controller.target and controller.target.visible

            wait_for(connected_again)
            (tmp_path / "close-ui").touch()
            wait_for(in_background)
            (tmp_path / "quit").touch()
            fixture.wait(timeout=5)

            def detached():
                app.processEvents()
                return controller.tracker.codex_pid is None

            wait_for(detached)
            assert overlay.isVisible() and overlay.geometry() == before
            settings.set("standalone_desktop", False)
            assert not overlay.isVisible()
        finally:
            if controller:
                app.aboutToQuit.disconnect(controller.close)
                controller.close()
            (tmp_path / "quit").touch()
            fixture.wait(timeout=5)


def test_character_selection_preserves_level_and_updates_the_running_avatar(tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from src.avatar.characters import CHARACTER_OPTIONS
    from src.core.application import Application
    from src.services.settings import Settings

    app = QApplication.instance() or QApplication([])
    path = str(tmp_path / "character.ini")
    settings = Settings(QSettings(path, QSettings.Format.IniFormat))
    controller = Application(app, settings, track=False)
    try:
        assert settings["character"] == "chatgpt"
        assert controller.tray.characters["chatgpt"].isChecked()
        controller.manual(4)
        settings_window = controller.show_settings()
        showcase = controller.show_showcase()
        settings_window.forms.button(5).click()
        showcase.modes.button(1).click()
        showcase.slider.setValue(6)
        stage = controller.overlay.stage
        controller.composer_working = True
        controller.refresh_display()
        stage.thought.setCurrentTime(stage.thought.duration())
        combo = settings_window.controls["character"]
        assert [combo.itemText(i) for i in range(combo.count())] == list(CHARACTER_OPTIONS.values())
        combo.setCurrentIndex(combo.findData("claude"))
        assert stage.registry.name == "Claude" and stage.level == 4
        assert next(stage.sprite_frames())[0].cacheKey() == stage.registry[4].poses["think"].image.cacheKey()
        assert settings_window.preview_stage.registry is stage.registry and settings_window.preview_stage.level == 5
        assert showcase.stage.registry is stage.registry and showcase.stage.level == 6
        assert "Claude" in showcase.windowTitle()
        assert controller.tray.characters["claude"].isChecked()
        for key in ("grok", "deepseek", "gemini"):
            controller.tray.characters[key].trigger()
            assert combo.currentData() == key and settings["character"] == key
            assert stage.registry.name == CHARACTER_OPTIONS[key] and stage.level == 4 and stage.thinking
        assert not settings["auto_effort"] and settings["manual_level"] == 4
    finally:
        app.aboutToQuit.disconnect(controller.close)
        controller.close()

    reopened = Application(app, Settings(QSettings(path, QSettings.Format.IniFormat)), track=False)
    try:
        assert reopened.registry.name == "Gemini" and reopened.overlay.stage.level == 4
    finally:
        app.aboutToQuit.disconnect(reopened.close)
        reopened.close()


def test_qt_rapid_transition_keeps_latest_form(tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from src.avatar.characters import CharacterRegistry
    from src.avatar.stage import AvatarStage
    from src.services.settings import ROOT, Settings

    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(str(tmp_path / "local.ini"), QSettings.Format.IniFormat))
    registry = CharacterRegistry(ROOT / "assets/characters/frost_dragon")
    widget = AvatarStage(registry, settings, sky=True)
    widget.show()
    app.processEvents()
    widget.set_level(6)
    widget.transition.setCurrentTime(240)
    assert set(widget.weights()) == {1, 6}
    widget.set_level(3)
    widget.transition.setCurrentTime(720)
    assert widget.weights() == {3: 1.0}
    widget.hide()
    assert not widget.timer.isActive()


def test_codex_progress_below_avatar_and_clear_of_dialogue():
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QApplication, QWidget
    from src.ui.awakening_panel import AwakeningPanel

    app = QApplication.instance() or QApplication([])
    owner = QWidget()
    panel = AwakeningPanel(owner, scrollable=True)
    area = QRect(0, 0, 1080, 600)
    avatar = QRect(450, 210, 180, 180)
    dialogue = QRect(644, 245, 258, 105)
    try:
        assert panel.present(avatar, area, "Codex", ("任务进度",) * 30, below=True, avoid=[dialogue])
        app.processEvents()
        assert panel.y() > avatar.bottom()
        assert abs(panel.geometry().center().x() - avatar.center().x()) <= 1
        assert panel.scroll.verticalScrollBar().maximum() > 0
        avatar.moveBottom(590)
        dialogue.moveBottom(590)
        assert panel.present(avatar, area, "Codex", ("工作中",), below=True, avoid=[dialogue])
        assert area.contains(panel.geometry())
        assert not any(panel.geometry().intersects(r) for r in (avatar, dialogue))
    finally:
        panel.close()
        owner.close()


def test_codex_progress_panel_scrolls_inside_small_work_area():
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtWidgets import QApplication, QWidget

    from src.ui.awakening_panel import AwakeningPanel

    app = QApplication.instance() or QApplication([])
    owner = QWidget()
    panel = AwakeningPanel(owner, scrollable=True)
    area = QRect(0, 0, 610, 330)
    avatar = QRect(430, 120, 150, 150)
    lines = tuple(f"任务 {index}\n正在逐项核对结果和记录下一步。 " * 3 for index in range(16))
    try:
        assert panel.present(avatar, area, "Codex 正在处理 16 项任务", lines)
        app.processEvents()
        assert area.contains(panel.geometry()) and not panel.geometry().intersects(avatar)
        assert panel.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
        bar = panel.scroll.verticalScrollBar()
        assert bar.maximum() > 0
        bar.setValue(bar.maximum() // 2)
        previous = bar.value()
        assert previous > 0
        assert panel.present(avatar, area, "Codex 正在处理 16 项任务", (*lines[:-1], lines[-1] + "有新进度"))
        app.processEvents()
        assert bar.value() == previous
    finally:
        panel.close()
        owner.close()


def test_overlay_tracks_a_native_window_without_stealing_focus(tmp_path):
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import QApplication, QWidget

    from src.adapters.window_detector import foreground_window, get_long
    from src.avatar.characters import CharacterRegistry
    from src.services.settings import ROOT, Settings
    from src.services.window_tracker import WindowTracker
    from src.ui.overlay_window import AvatarOverlay

    if not foreground_window():
        pytest.skip("Interactive desktop has no foreground window")
    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(str(tmp_path / "overlay.ini"), QSettings.Format.IniFormat))
    settings.set("interactive", False)
    registry = CharacterRegistry(ROOT / "assets/characters/frost_dragon")
    widget = QWidget()
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    widget.setGeometry(140, 140, 500, 490)
    widget.show()
    app.processEvents()
    overlay = AvatarOverlay(app, registry, settings)
    hwnd = int(overlay.winId())
    tracker = WindowTracker(app, hwnd)
    tracker.auto_connect = False

    def update(target):
        # Simulate this fixture being the active window while the user's actual focus stays put.
        overlay.follow(replace(target, active=True) if target else None)

    tracker.changed.connect(update)
    try:
        target = tracker.detector.read(int(widget.winId()))
        tracker.pinned = target.hwnd, target.pid
        before = foreground_window()
        tracker.refresh()
        app.processEvents()
        assert overlay.isVisible() and foreground_window() == before
        assert get_long(hwnd, -20) & 0x08000020 == 0x08000020
        settings.set("interactive", True)
        overlay.configure()
        assert get_long(hwnd, -20) & 0x08000020 == 0x08000000
        settings.set("interactive", False)
        settings.set("editing", True)
        overlay.configure()
        assert not get_long(hwnd, -20) & 0x20
        position = overlay.pos()
        widget.move(widget.x() + 50, widget.y() + 40)
        app.processEvents()
        tracker.refresh()
        assert overlay.pos() != position
        widget.showMinimized()
        app.processEvents()
        tracker.refresh()
        assert overlay.isVisible()
        assert tracker.target and not tracker.target.visible
        widget.close()
        app.processEvents()
        tracker.refresh()
        assert overlay.isVisible() and get_long(hwnd, -20) & 0x8
        settings.set("always_on_top", False)
        overlay.follow(None)
        assert not get_long(hwnd, -20) & 0x8
        settings.set("standalone_desktop", False)
        overlay.follow(None)
        assert not overlay.isVisible()
        assert not overlay.stage.timer.isActive()
    finally:
        tracker.close()
        overlay.close()
        widget.close()


def test_overlay_click_reacts_and_drag_changes_saved_position(tmp_path):
    from PySide6.QtCore import QAbstractAnimation, QEvent, QPointF, QSettings, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from src.avatar.characters import CharacterRegistry
    from src.services.settings import ROOT, Settings
    from src.ui.overlay_window import AvatarOverlay

    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(str(tmp_path / "interaction.ini"), QSettings.Format.IniFormat))
    settings.set("idle", False)
    overlay = AvatarOverlay(app, CharacterRegistry(ROOT / "assets/characters/frost_dragon"), settings)
    overlay.resize(300, 360)
    overlay.show()
    app.processEvents()
    left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    point = QPointF(150, 220)

    def send(kind, pos, button, buttons):
        QApplication.sendEvent(overlay, QMouseEvent(kind, pos, overlay.mapToGlobal(pos), button, buttons,
                                                    Qt.KeyboardModifier.NoModifier))

    try:
        send(QEvent.Type.MouseButtonPress, point, left, left)
        send(QEvent.Type.MouseButtonRelease, point + QPointF(1, 0), left, none)
        QTest.qWait(320)
        assert overlay.stage.reaction.state() == QAbstractAnimation.State.Running
        assert overlay.stage.action == "jump"
        overlay.stage.reaction.setCurrentTime(320)
        pose, lift = overlay.stage.current_pose()
        assert pose == (("jump-tuck", 1.0),) and lift > .07
        assert next(overlay.stage.sprite_frames())[0].cacheKey() == overlay.stage.registry[1].poses["jump-tuck"].image.cacheKey()
        assert not overlay.stage.grab().isNull()
        assert settings["offset_x"] == settings["offset_y"] == 0
        overlay.stage.reaction.stop()
        send(QEvent.Type.MouseButtonPress, point, left, left)
        send(QEvent.Type.MouseMove, point + QPointF(44, -31), none, left)
        send(QEvent.Type.MouseButtonRelease, point + QPointF(44, -31), left, none)
        assert (settings["offset_x"], settings["offset_y"]) == (44, -31)
        assert overlay.stage.reaction.state() == QAbstractAnimation.State.Stopped
        QTest.qWait(320)
        for action, frame in (("spin", "turn-back"), ("bow", "bow")):
            send(QEvent.Type.MouseButtonPress, point, left, left)
            send(QEvent.Type.MouseButtonRelease, point, left, none)
            QTest.qWait(320)
            assert overlay.stage.action == action
            overlay.stage.reaction.setCurrentTime(420)
            assert overlay.stage.current_pose() == (((frame, 1.),), 0.)
            assert next(overlay.stage.sprite_frames())[0].cacheKey() == overlay.stage.registry[1].poses[frame].image.cacheKey()
    finally:
        overlay.close()


@pytest.mark.parametrize("level", (1, 6))
def test_awakening_ascends_shows_result_beside_sprite_and_returns(tmp_path, monkeypatch, level):
    from threading import Event

    from PySide6.QtCore import QEvent, QPointF, QRect, QSettings, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from src.avatar.characters import CharacterRegistry
    from src.services import awakening
    from src.services.optimization import OptimizationResult
    from src.services.settings import ROOT, Settings
    from src.ui.overlay_window import AvatarOverlay, flight_geometry

    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(str(tmp_path / "awakening.ini"), QSettings.Format.IniFormat))
    settings.set("idle", True)
    calls, clock = [], [40.]
    worker_release = Event()
    monkeypatch.setattr(awakening, "monotonic", lambda: clock[0])

    def optimize(clean, measure):
        calls.append((clean, measure))
        worker_release.wait(3)
        return OptimizationResult("测试结果", ("Qt 测试 · 已处理 2 个样本",), True)

    overlay = AvatarOverlay(app, CharacterRegistry(ROOT / "assets/characters/frost_dragon"), settings,
                            optimization=optimize)
    area = app.primaryScreen().availableGeometry()
    origin = QRect(area.right() - 320, area.bottom() - 380, 270, 330)
    overlay.setGeometry(origin)
    overlay.stage.set_level(level, animate=False)
    overlay.show()
    engine = overlay.awakening
    Phase = awakening.AwakeningPhase

    def advance(seconds):
        clock[0] += seconds
        engine._tick()

    def pointer(kind, down):
        point = QPointF(overlay.width() / 2, overlay.height() * .57)
        button = Qt.MouseButton.LeftButton
        event = QMouseEvent(kind, point, overlay.mapToGlobal(point), button,
                            button if down else Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(overlay, event)

    try:
        app.processEvents()
        overlay.begin_awakening()
        advance(.4)
        engine.release()
        advance(.30)
        assert engine.phase == Phase.IDLE and not calls
        assert overlay.geometry() == origin

        pointer(QEvent.Type.MouseButtonPress, down=True)
        assert engine.phase == Phase.CHARGING
        advance(.81)
        assert engine.phase == Phase.AWAKENING
        pointer(QEvent.Type.MouseButtonRelease, down=False)
        advance(.4)
        assert overlay.y() < origin.y()
        advance(.42)
        assert engine.phase == Phase.ASCENDING
        advance(.92)
        assert engine.phase == Phase.OPTIMIZING
        artwork = overlay.stage.avatar_rect().toAlignedRect()
        artwork.moveTopLeft(overlay.stage.mapToGlobal(artwork.topLeft()))
        assert area.contains(artwork)
        assert abs(artwork.top() - (area.top() + 27)) <= 1
        assert overlay.awakening_panel.isVisible()
        assert not overlay.awakening_panel.frameGeometry().intersects(artwork)
        assert overlay.awakening_panel.windowFlags() & Qt.WindowType.WindowTransparentForInput
        assert not overlay.stage.grab().isNull()
        assert not engine.press(False, False)
        worker_release.set()
        QTest.qWait(50)
        advance(.03)
        assert engine.phase == Phase.COMPLETED
        assert calls == [(False, True)]
        assert "Qt 测试" in overlay.awakening_panel.details.text()
        advance(2.03)
        assert engine.phase == Phase.RETURNING and not overlay.awakening_panel.isVisible()
        advance(.95)
        assert engine.phase == Phase.IDLE
        assert overlay.geometry() == origin
        assert overlay.stage.timer.isActive() and overlay.stage.timer.interval() == 50
        negative = QRect(-1440, 80, 1440, 900)
        assert negative.contains(flight_geometry(QRect(-345, 510, 290, 340), negative, 1))
    finally:
        worker_release.set()
        overlay.close()
