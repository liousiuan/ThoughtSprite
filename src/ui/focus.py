"""One shared focus session for the desktop, tray and settings page."""
from datetime import datetime
from time import monotonic

from PySide6.QtCore import QObject, QTimer, Signal

from src.services.focus import FocusClock


class Focus(QObject):
    changed = Signal()

    def __init__(self, controller):
        super().__init__(controller)
        self.controller = controller
        self.settings = controller.settings
        self.overlay = controller.overlay
        self.clock = FocusClock(self.settings.store)
        self.timer = QTimer(self, interval=250)
        self.timer.timeout.connect(self.tick)
        self.saved = monotonic()
        self.menus = []
        for parent in (self.overlay.actions, controller.tray.menu):
            menu = parent.addMenu("一起专注")
            if parent is self.overlay.actions:
                parent.insertAction(self.overlay.activity_separator, menu.menuAction())
            menu.addAction("番茄钟与工作统计", self.open)
            actions = []
            for minutes in (25,45,60):
                actions.append(menu.addAction(f"专注 {minutes} 分钟", lambda checked=False, m=minutes: self.start(m)))
            toggle = menu.addAction("暂停", self.toggle)
            stop = menu.addAction("提前结束", self.end)
            self.menus.append((menu,actions,toggle,stop))
        self.previous = None
        preview = self.menus[0][0].addMenu("动作预览")
        for pose, title in (("study","伏案专注"),("tea","捧杯休息"),("trophy","完成庆祝")):
            preview.addAction(title,lambda checked=False,key=pose:self.preview(key))
        self.refresh()

    def preview(self,key):
        self.overlay.exploration.finish()
        stage = self.overlay.stage
        if stage.companion and not self.overlay.awakening.busy:
            stage.preview_companion(key)
        else:
            self.overlay.say("请开启待机动画与灵动陪伴，关闭轻量模式")

    def open(self):
        w = self.controller.show_settings()
        w.tabs.button(w.focus_index).click()

    def start(self, minutes):
        if self.clock.start(minutes*60, self.settings["break_minutes"]*60, monotonic()):
            self.overlay.exploration.finish()
            self.refresh()

    def toggle(self):
        if self.clock.phase not in ("study","tea"):
            return
        if self.clock.paused:
            self.clock.last = monotonic()
            self.clock.paused = False
        else:
            self.tick()
            if self.clock.phase in ("study","tea"):
                self.clock.paused = True
        self.refresh()

    def end(self):
        self.tick()
        self.clock.stop()
        self.refresh()

    def task_done(self):
        if self.settings["journal_enabled"]:
            self.clock.row(datetime.now().date())[2] += 1
            self.clock.save()
            self.changed.emit()

    def tick(self):
        now = monotonic()
        self.clock.advance(now, datetime.now(), bool(self.controller.tracker and self.controller.tracker.locked))
        self.refresh()

    def refresh(self):
        c = self.clock
        signature = c.phase,c.paused,c.caption
        if signature == self.previous:
            return
        if (self.previous is None or self.previous[:2] != signature[:2] or monotonic()-self.saved >= 15):
            self.clock.save()
            self.saved = monotonic()
        self.previous = signature
        active = c.phase != "idle"
        if active and not c.paused:
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()
        for menu,actions,toggle,stop in self.menus:
            menu.setTitle(f"一起专注 · {c.caption}" if active else "一起专注")
            for action in actions:
                action.setVisible(not active)
            toggle.setText("继续" if c.paused else "暂停")
            toggle.setVisible(c.phase in ("study","tea"))
            stop.setVisible(active)
            stop.setText("提前结束" if c.phase == "study" else "跳过休息")
        stage = self.overlay.stage
        stage.focus = c if active else None
        stage.update()
        self.changed.emit()

    def close(self):
        if not self.clock.paused and self.clock.phase != "idle":
            self.tick()
        self.timer.stop()
        self.clock.save()
