import ctypes as ct
from ctypes import wintypes as wt
from time import monotonic

from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtWidgets import QLabel, QMenu, QVBoxLayout, QWidget

from src.adapters.window_detector import (
    USER, api, class_name_of, foreground_window, get_long, monitor_for_window, monitor_info,
)
from src.avatar.stage import AvatarStage, REACTION_LABELS
from src.avatar.personality import SPECIAL
from src.avatar.ambience import LABELS
from src.services.awakening import Awakening, AwakeningPhase
from src.services.companion_input import keyboard_notifications
from src.ui.ascent_trail import AscentTrail
from src.ui.awakening_panel import AwakeningPanel
from src.ui.codex_work_panel import CodexWorkPanel
from src.ui.desktop_cleanup import adjacent_position
from src.ui.exploration import Exploration

SET_LONG = "SetWindowLongPtrW" if ct.sizeof(ct.c_void_p) == 8 else "SetWindowLongW"
set_long = api(USER, SET_LONG, ct.c_ssize_t, wt.HWND, ct.c_int, ct.c_ssize_t)
set_position = api(USER, "SetWindowPos", wt.BOOL, wt.HWND, wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.UINT)


def layout_origin(client, work, size, anchor):
    width, height = size
    left, top, right, bottom = client
    x = right - width - 12
    if anchor == "right" and right + width + 8 <= work[2]:
        x = right + 8
    elif anchor == "left":
        x = left - width - 8 if left - width - 8 >= work[0] else left + 12
    y = bottom - height - 12
    return QPoint(x, y)


def bounded_layout(client, work, size, anchor, offset):
    width, height = size
    point = layout_origin(client, work, size, anchor)
    x, y = point.x(), point.y()
    x = max(work[0], min(work[2] - width, x + offset[0]))
    y = max(work[1], min(work[3] - height, y + offset[1]))
    return int(x), int(y)


def flight_geometry(origin, area, height_fraction, artwork_top=0):
    width, height = min(origin.width(), area.width()), min(origin.height(), area.height())
    x = min(max(origin.x(), area.left()), area.right() - width + 1)
    y = min(max(origin.y(), area.top()), area.bottom() - height + 1)
    # Transparent headroom can extend above the work area while the sprite stays visible.
    top = min(y, area.top() + 27 - round(artwork_top))
    return QRect(x, round(y + (top - y) * height_fraction), width, height)


def ease(t):
    return t * t * t * (10 + t * (-15 + 6 * t))


class AvatarOverlay(QWidget):
    touch_response = Signal(str)
    resumed = Signal()
    cleanup_requested = Signal()
    dismissed = Signal()

    def __init__(self, app, registry, settings, *, optimization=None):
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus
        super().__init__(None, flags)
        self.app, self.settings = app, settings
        self.fullscreen_quiet = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.stage = AvatarStage(registry, settings)
        self.listening = False
        self.stage.activity_changed.connect(self.sync_listener)
        self.stage.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.caption = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.caption.setTextFormat(Qt.TextFormat.PlainText)
        self.caption.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.caption.setStyleSheet("background: #da15122e; color: #eee8ff; border-radius: 11px; padding: 4px 9px;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.stage, 1)
        layout.addWidget(self.caption, 0, Qt.AlignmentFlag.AlignHCenter)
        self.drag = None
        self.dragging = False
        self.pressed_at = 0.0
        self.pending_tap = False
        self.tap_delay = QTimer(self, singleShot=True)
        self.tap_delay.timeout.connect(self.play_tap)
        self.touch_press = None
        self.double_press = False
        self.flight_origin = None
        self.flight_screen = None
        self.hover_status = None
        self.economy_applied = False
        self.optimization_note = None
        self.awakening = Awakening(self, operation=optimization)
        self.awakening.frame.connect(self.apply_awakening)
        self.awakening.result.connect(self.show_optimization_result)
        self.awakening.finished.connect(self.finish_awakening)
        self.awakening_panel = AwakeningPanel(self)
        self.ascent_trail = AscentTrail(self)
        self.followed_target = None
        self.follow_locked = False
        self.follow_background = False
        self.followed = False
        self.next_action = 0
        self.last_placement = None
        self.last_anchor = None
        self.stack = None
        self.setWindowTitle("ThoughtSprite Overlay")
        self.bubble = QLabel(self, alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.bubble.setTextFormat(Qt.TextFormat.PlainText)
        self.bubble.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.bubble.setStyleSheet("background: #f3181432; color: #fff7ff; border: 1px solid #7662ac; border-radius: 11px; padding: 5px 8px;")
        self.bubble.hide()
        self.bubble_timer = QTimer(self, singleShot=True)
        self.bubble_timer.timeout.connect(self.bubble.hide)
        self.actions = QMenu(self)
        self.actions.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.actions.setStyleSheet("""
            QMenu { background: #1c1e3a; border: 1px solid #494769; padding: 5px; }
            QMenu::item { padding: 7px 30px 7px 20px; border-radius: 5px; }
            QMenu::item:selected { background: #484072; color: #fff; }
            QMenu::separator { height: 1px; margin: 5px 10px; background: #39395a; }
        """)
        self.activity_separator = self.actions.addSeparator()
        reactions = self.actions.addMenu("表演动作")
        for action, title in REACTION_LABELS.items():
            reactions.addAction(title, lambda _checked=False, animation=action: self.stage.play_reaction(animation))
        self.demos = self.actions.addMenu("日常互动")
        for pose, label in (("typing", "敲键盘"), ("read", "阅读"), ("sleep", "抱枕入睡 → 伸懒腰"),
                            ("pout", "鼓腮抱臂"), ("carry", "被拎起来"), ("heart", "双手比心"), ("right", "触翼")):
            self.demos.addAction(label, lambda checked=False, key=pose: self.stage.preview_companion(key))
        self.edge_demo = self.demos.actions()[-1]
        self.demos.addSeparator()
        self.special_demos = [self.demos.addAction(key, lambda checked=False, name=key: self.stage.preview_companion(name))
                              for key in SPECIAL]
        self.actions.aboutToShow.connect(self.sync_demos)
        self.env_menu = self.actions.addMenu("环境感知")
        for name, title in LABELS.items():
            self.env_menu.addAction(title, lambda checked=False, key=name: self.stage.preview_companion(key))
        self.codex_panel = CodexWorkPanel(self)
        self.exploration = Exploration(self)
        self.actions.addSeparator()
        self.actions.addAction("星翼觉醒 · 加速", self.begin_awakening)
        tools = self.actions.addMenu("桌面工具")
        light_mode = tools.addAction("轻量模式")
        light_mode.setCheckable(True)
        light_mode.toggled.connect(lambda checked: self.settings.set("low_power", checked))
        self.actions.aboutToShow.connect(lambda: light_mode.setChecked(self.settings["low_power"]))
        tools.addAction("清理桌面文件…").triggered.connect(lambda: self.cleanup_requested.emit())

    def sync_demos(self):
        actor = self.stage.companion
        self.demos.menuAction().setVisible(actor is not None)
        self.env_menu.menuAction().setVisible(actor is not None)
        if actor:
            feature = actor.profile.feature if self.stage.level < 5 else "羽翼"
            self.edge_demo.setText(f"轻触{feature}")
            for action, title in zip(self.special_demos, actor.profile.activities):
                action.setText(title)

    def sync_listener(self):
        enabled = self.stage.companion is not None and self.settings["sync_typing"]
        if enabled != self.listening:
            if keyboard_notifications(int(self.winId()) if enabled else None):
                self.listening = enabled
            elif enabled:
                self.say("键盘活动检测不可用")

    def nativeEvent(self, event_type, message):
        msg = wt.MSG.from_address(int(message))
        if msg.message == 0x0218 and msg.wParam in (7, 18):
            self.resumed.emit()
        if getattr(self, "listening", False) and msg.message == 0x00FF:
            if self.stage.companion is not None:
                self.stage.companion.pulse(monotonic())
        return super().nativeEvent(event_type, message)

    def configure(self):
        interactive = self.settings["interactive"] or self.settings["editing"]
        if not self.touch_enabled() or self.settings["low_power"] or not self.settings["idle"] or not self.settings["companion"]:
            self.cancel_touch()
        if not self.settings["interactive"] or self.settings["editing"]:
            self.awakening.cancel_charge()
        if not interactive:
            self.drag = None
            self.dragging = False
        hwnd = int(self.winId())
        style = get_long(hwnd, -20) | 0x08000000 | 0x80
        set_long(hwnd, -20, style & ~0x20 if interactive else style | 0x20)
        self.setWindowOpacity(self.settings["opacity"] / 100)
        cursor = Qt.CursorShape.OpenHandCursor if interactive else Qt.CursorShape.ArrowCursor
        self.setCursor(Qt.CursorShape.ClosedHandCursor if self.dragging else cursor)
        if not self.settings["awakening_reduce_idle"] and self.economy_applied:
            self.stage.timer.setInterval(33)
            self.economy_applied = False
        self.stage.refresh_animation()

    def update_state(self, state):
        self.stage.set_level(state.level)
        tags = []
        if self.settings["show_level"]:
            tags.append(f"Lv.{state.level}  {self.stage.registry[state.level].name}")
        if self.settings["show_model"] and state.model:
            tags.append(state.model)
        if self.settings["editing"]:
            tags.append("拖动 · 滚轮缩放")
        self.caption.setText("  ·  ".join(tags))
        self.caption.setVisible(bool(tags) and self.exploration.phase != "out")

    def follow(self, target, *, locked=False, background=False):
        self.followed_target = target
        self.follow_locked = locked
        self.follow_background = background
        self.followed = True
        foreground = foreground_window()
        if self.fullscreen_quiet and not locked and self.settings["enabled"]:
            self.hide()
            self.stack = None
            return
        if locked or not self.settings["enabled"] or not (target or background or self.settings["standalone_desktop"]):
            self.hide()
            self.stack = None
            if target is None and not (background or self.settings["standalone_desktop"]):
                self.last_placement = None
                self.last_anchor = None
            return
        if self.flight_origin is not None:
            return
        if target is None:
            cached_screen, cached_anchor = None, None
            if self.last_anchor:
                screen_name, cached_anchor = self.last_anchor
                cached_screen = next((screen for screen in self.app.screens() if screen.name() == screen_name), None)
            screen = cached_screen or self.screen() or self.app.primaryScreen()
            area = screen.availableGeometry()
            available = area.left(), area.top(), area.right() + 1, area.bottom() + 1
            anchor_rect = cached_anchor if cached_screen is not None else available
        else:
            info = monitor_info(monitor_for_window(target.hwnd, 2))
            if info is None:
                return
            screen = next((item for item in self.app.screens() if item.name().casefold() == info.device.casefold()),
                          self.app.primaryScreen())
            origin = screen.geometry().topLeft()
            ratio = screen.devicePixelRatio()

            def logical(rect):
                return (round(origin.x() + (rect[0] - info.screen.left) / ratio),
                        round(origin.y() + (rect[1] - info.screen.top) / ratio),
                        round(origin.x() + (rect[2] - info.screen.left) / ratio),
                        round(origin.y() + (rect[3] - info.screen.top) / ratio))

            available = logical((info.work.left, info.work.top, info.work.right, info.work.bottom))
            identity = target.hwnd, target.pid
            if target.visible:
                self.last_placement = identity, target.rect
            stored = self.last_placement[1] if self.last_placement and self.last_placement[0] == identity else None
            anchor_rect = logical(stored) if stored else available
            self.last_anchor = screen.name(), anchor_rect
        height = min(self.settings["size"] + 24, available[3] - available[1])
        width = min(round(height * .83), available[2] - available[0])
        offset = self.settings["offset_x"], self.settings["offset_y"]
        location = bounded_layout(anchor_rect, available, (width, height), self.settings["anchor"], offset)
        # Retain the unclamped anchor for saving a rebound after dragging past a screen edge.
        self.exploration.origin = layout_origin(anchor_rect, available, (width,height), self.settings["anchor"])
        if self.windowHandle() and self.windowHandle().screen() != screen:
            self.windowHandle().setScreen(screen)
        geometry = self.exploration.layout(QRect(*location, width, height), QRect(
            available[0], available[1], available[2]-available[0], available[3]-available[1]))
        if self.isMinimized():
            self.setWindowState(Qt.WindowState.WindowNoState)
        if self.geometry() != geometry:
            self.setGeometry(geometry)
        if not self.isVisible():
            self.show()
            self.configure()
        topmost = self.settings["always_on_top"] or bool(target and target.active)
        stack = topmost, foreground
        if self.stack != stack:
            hwnd = int(self.winId())
            flags = 0x0013  # SWP_NOACTIVATE | SWP_NOSIZE | SWP_NOMOVE
            set_position(hwnd, -1 if topmost else -2, 0, 0, 0, 0, flags)
            if not topmost:
                desktop = class_name_of(foreground) in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
                # Inserting after a topmost foreground window would promote us
                # straight back into the topmost band.
                if not foreground or not get_long(foreground, -20) & 0x8:
                    set_position(hwnd, 0 if desktop or not foreground else foreground, 0, 0, 0, 0, flags)
            self.stack = stack

    def touch_enabled(self):
        return (self.stage.companion is not None and self.settings["touch"]
                and self.settings["interactive"] and not self.settings["editing"])

    def cancel_touch(self):
        self.tap_delay.stop()
        self.touch_press = None
        self.double_press = False
        if self.stage.companion:
            self.stage.companion.touch.drop(monotonic())

    def mouseDoubleClickEvent(self, event):
        if self.touch_enabled() and event.button() == Qt.MouseButton.LeftButton:
            self.mousePressEvent(event)
            self.double_press = self.touch_press is not None
        else:
            super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if (self.settings["interactive"] or self.settings["editing"]) and event.button() == Qt.MouseButton.LeftButton:
            if self.awakening.busy:
                event.accept()
                return
            if self.exploration.phase == "coast":
                self.exploration.pin()
            self.exploration.sample = None
            self.exploration.track(event.globalPosition())
            self.drag = (event.globalPosition(), self.settings["offset_x"], self.settings["offset_y"])
            self.dragging = False
            self.pressed_at = monotonic()
            self.tap_delay.stop()
            self.double_press = False
            self.touch_press = (self.stage.touch_zone(event.position() - self.stage.pos().toPointF())
                                if self.touch_enabled() else None)
            self.begin_awakening()
            event.accept()
            return
        super().mousePressEvent(event)

    def move_gesture(self, position):
        if self.flight_origin is not None:
            return
        start, x, y = self.drag
        delta = position - start
        if not self.dragging and delta.manhattanLength() < self.app.startDragDistance():
            return
        first_move = not self.dragging
        if first_move and self.exploration.phase:
            self.exploration.pin()
            x,y = self.settings["offset_x"], self.settings["offset_y"]
            self.drag = start,x,y
        self.exploration.track(position)
        self.dragging = True
        if self.touch_press and self.awakening.phase == AwakeningPhase.CHARGING:
            self.awakening.reset()
        else:
            self.awakening.cancel_charge()
        if self.touch_press and self.touch_enabled():
            self.stage.reaction.stop()
            self.stage.companion.touch.carry(monotonic(), delta.x())
            if first_move:
                self.stage.tick()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.settings.set("offset_x", x + round(delta.x()))
        self.settings.set("offset_y", y + round(delta.y()))

    def mouseMoveEvent(self, event):
        if self.drag and event.buttons() & Qt.MouseButton.LeftButton:
            self.move_gesture(event.globalPosition())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.drag is None or event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        self.move_gesture(event.globalPosition())
        tap = (self.flight_origin is None and not self.dragging and self.settings["interactive"]
               and monotonic() - self.pressed_at <= .18)
        if self.touch_press and self.dragging and self.stage.companion:
            self.stage.companion.touch.drop(monotonic())
        if self.touch_press and tap and self.awakening.phase == AwakeningPhase.CHARGING:
            self.awakening.reset()
            if self.touch_enabled():
                self.stage.reaction.stop()
                touch = self.stage.companion.touch
                if not touch.tap(self.touch_press, monotonic(), self.double_press):
                    self.tap_delay.start(min(260, self.app.doubleClickInterval()))
                elif touch.action:
                    self.touch_response.emit(touch.action)
            tap = False
        self.touch_press = None
        self.double_press = False
        wait_for_return = tap and self.awakening.phase == AwakeningPhase.CHARGING
        self.pending_tap = wait_for_return
        self.awakening.release()
        if tap and not wait_for_return and self.awakening.phase == AwakeningPhase.IDLE:
            self.play_tap()
        self.drag = None
        if self.dragging:
            self.exploration.release()
        self.dragging = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        event.accept()

    def hideEvent(self, event):
        self.exploration.finish()
        self.cancel_touch()
        self.drag = None
        self.dragging = False
        self.pending_tap = False
        self.awakening.reset()
        self.finish_awakening(refollow=False)
        self.bubble_timer.stop()
        self.bubble.hide()
        self.actions.hide()
        if self.fullscreen_quiet:
            self.codex_panel.pause()
        else:
            self.codex_panel.reset()
        self.dismissed.emit()
        super().hideEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.UngrabMouse and getattr(self, "drag", None) is not None:
            self.cancel_touch()
            self.awakening.cancel_charge()
            self.drag = None
            self.dragging = False
        return super().event(event)

    def begin_awakening(self):
        if self.isVisible() and self.settings["interactive"] and not self.settings["editing"]:
            self.awakening.press(self.settings["awakening_clean"], self.settings["awakening_measure"])

    def play_tap(self):
        choices = tuple(REACTION_LABELS)
        self.stage.play_reaction(choices[self.next_action])
        self.next_action = (self.next_action + 1) % len(choices)

    def apply_awakening(self, frame):
        if self.touch_press and frame.phase == AwakeningPhase.CHARGING and frame.time < .18:
            return
        self.stage.set_awakening(None if frame.phase == AwakeningPhase.IDLE else frame)
        if frame.phase == AwakeningPhase.AWAKENING and self.flight_origin is None:
            self.flight_origin = QRect(self.geometry())
            self.flight_screen = self.screen()
            self.optimization_note = None
            self.hover_status = None
            self.dismissed.emit()
            set_position(int(self.winId()), -1, 0, 0, 0, 0, 0x0013)
        if self.flight_origin is None:
            return
        if self.flight_screen not in self.app.screens():
            if frame.phase != AwakeningPhase.IDLE:
                self.awakening.reset()
                self.finish_awakening()
            return
        area = self.flight_screen.availableGeometry()
        fraction = 1.0
        if frame.phase == AwakeningPhase.AWAKENING:
            fraction = ease(.44 * frame.progress)
        elif frame.phase == AwakeningPhase.ASCENDING:
            fraction = ease(.44 + .56 * frame.progress)
            if self.optimization_note is None:
                self.optimization_note = self.optimize_idle()
        elif frame.phase == AwakeningPhase.RETURNING:
            fraction = 1 - ease(frame.progress)
            self.awakening_panel.hide()
            self.bubble.hide()
        elif frame.phase == AwakeningPhase.IDLE:
            fraction = 0.0
        artwork_top = self.stage.y() + self.stage.flight_art_top()
        position = flight_geometry(self.flight_origin, area, fraction, artwork_top)
        if position != self.geometry():
            self.setGeometry(position)
        self.update_ascent_trail(frame, area)
        if frame.phase == AwakeningPhase.OPTIMIZING and self.hover_status != frame.phase:
            self.present_optimization("正在优化", ("正在检查已启用的项目…",))
        self.hover_status = frame.phase

    def update_ascent_trail(self, frame, area):
        phase = frame.phase
        if phase not in {AwakeningPhase.ASCENDING, AwakeningPhase.OPTIMIZING}:
            self.ascent_trail.hide()
            return
        if phase == AwakeningPhase.ASCENDING:
            strength = min(1., frame.progress * 3) * (1 - .26 * ease(frame.progress))
        else:
            strength = .74 * (1 - ease(frame.progress))
        strength *= min(1., max(0., self.settings["intensity"] / 100))
        origin = self.stage.mapToGlobal(self.stage.anchor().toPoint() + QPoint(0, 10))
        travel = self.flight_origin.y() - self.y()
        self.ascent_trail.paint_at(origin, area.bottom(), min(220, travel * .70), strength, frame.time,
                                  self.settings["particles"] and not self.settings["low_power"])

    def optimize_idle(self):
        if not self.settings["awakening_reduce_idle"]:
            return ""
        if self.settings["low_power"] or not self.settings["idle"]:
            return "精灵待机动画已暂停"
        previous = self.stage.timer.interval()
        self.stage.timer.setInterval(50)
        self.economy_applied = True
        if previous == 50:
            return "精灵已处于节能待机"
        return f"精灵待机重绘间隔 {previous} → 50 ms"

    def present_optimization(self, title, lines):
        if not self.isVisible() or self.flight_screen not in self.app.screens():
            return
        anchor = self.stage.avatar_rect().toAlignedRect()
        anchor.moveTopLeft(self.stage.mapToGlobal(anchor.topLeft()))
        if not self.awakening_panel.present(anchor, self.flight_screen.availableGeometry(), title, lines):
            self.say(title + ("\n" + lines[0] if lines else ""), 2000)
            self.bubble.move(self.bubble.x(), max(0, self.height() - self.bubble.height()))

    def show_optimization_result(self, result):
        if self.flight_origin is not None:
            lines = (*result.lines, self.optimization_note) if self.optimization_note else result.lines
            title = "星翼觉醒完成" if result.success and self.optimization_note else result.title
            self.present_optimization(title, lines)

    def finish_awakening(self, refollow=True):
        moved = self.flight_origin is not None
        self.flight_origin = None
        self.flight_screen = None
        self.hover_status = None
        self.awakening_panel.hide()
        self.ascent_trail.hide()
        if moved:
            self.stack = None
            if refollow and self.followed:
                self.follow(self.followed_target, locked=self.follow_locked, background=self.follow_background)
        if self.pending_tap:
            self.pending_tap = False
            if self.isVisible() and self.settings["interactive"]:
                self.play_tap()

    def contextMenuEvent(self, event):
        if self.settings["interactive"] and not self.awakening.busy:
            self.sync_demos()
            anchor = self.stage.avatar_rect().toAlignedRect()
            anchor.moveTopLeft(self.stage.mapToGlobal(anchor.topLeft()))
            screen = self.app.screenAt(event.globalPos()) or self.screen()
            point = adjacent_position(anchor, screen.availableGeometry(), self.actions.sizeHint())
            self.actions.popup(point if point is not None else event.globalPos())
            event.accept()
            return
        super().contextMenuEvent(event)

    def say(self, message, duration=2400):
        self.bubble.setText(message)
        self.bubble.setMaximumWidth(max(98, self.width() - 12))
        self.bubble.adjustSize()
        self.bubble.move((self.width() - self.bubble.width()) // 2, 2)
        self.bubble.show()
        self.bubble.raise_()
        self.bubble_timer.start(duration)

    def wheelEvent(self, event):
        if self.settings["editing"]:
            opacity = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            key, step, low, high = ("opacity", 5, 20, 100) if opacity else ("size", 12, 150, 620)
            direction = 1 if event.angleDelta().y() > 0 else -1
            self.settings.set(key, max(low, min(high, self.settings[key] + direction * step)))
            event.accept()
