"""Short, non-activating speech bubbles and the current companion's journal."""
from datetime import date, datetime
from time import monotonic

from PySide6.QtCore import QAbstractAnimation, QEvent, QObject, QTimer, Signal

from src.avatar.characters import CHARACTER_OPTIONS
from src.avatar.lines import MOODS
from src.avatar.personality import PROFILES
from src.services.companion_input import idle_seconds
from src.services.journal import Journal, Presence, greeting
from src.ui.awakening_panel import AwakeningPanel


class Dialogue(QObject):
    changed = Signal()

    def __init__(self, controller, live=True):
        super().__init__(controller)
        self.controller = controller
        self.overlay = controller.overlay
        self.settings = controller.settings
        self.journal = Journal(self.settings.store)
        self.panel = AwakeningPanel(self.overlay, title="精灵对话")
        self.timer = QTimer(self, interval=500)
        self.timer.timeout.connect(self.tick)
        self.live = live
        self.overlay.dismissed.connect(self.dismiss)
        self.overlay.stage.petted.connect(self.pet)
        self.overlay.touch_response.connect(self.respond)
        cards = self.overlay.codex_panel
        cards.dialogue_panel = self.panel
        for popup in (cards.panel, self.overlay.actions, self.overlay.bubble):
            popup.installEventFilter(self)
        self.overlay.installEventFilter(self)
        for label, callback in (("聊一句", self.request_chat), ("精灵档案", self.open_profile)):
            action = self.overlay.actions.addAction(label, callback)
            self.overlay.actions.insertAction(self.overlay.activity_separator, action)
        self.next_save = 0.
        self.session_greetings = {}
        self.last_pet = {}
        self.chats = {}
        self.reset()

    def eventFilter(self, watched, event):
        if watched is self.overlay:
            if event.type() in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.MouseButtonPress):
                self.panel.hide()
        elif event.type() == QEvent.Type.Show:
            self.panel.hide()
        return False

    @property
    def name(self):
        return self.overlay.stage.registry.character

    @property
    def record(self):
        return self.journal.get(self.name)

    @property
    def display_name(self):
        return self.record.nickname or CHARACTER_OPTIONS[self.name]

    def reset(self):
        self.dismiss()
        self.presence = Presence()
        self.mood_until = self.next_touch = 0.
        self.started = monotonic()
        self.returning = False
        self.next_chat = self.started + self.interval()
        if self.live and (self.settings["journal_enabled"] or self.settings["dialogue"]):
            self.timer.start()
        else:
            self.timer.stop()
        self.journal.save()
        self.changed.emit()

    def interval(self):
        return {"quiet": 0, "normal": 1800, "lively": 600}.get(self.settings["dialogue_rate"], 1800)

    def open_profile(self):
        window = self.controller.show_settings()
        window.tabs.button(window.profile_index).click()

    def rename(self, text):
        self.journal.edit(self.name).nickname = text.strip()[:12]
        self.journal.save()
        self.dismiss()
        self.changed.emit()

    def clear(self):
        self.journal.clear(self.name)
        self.chats.pop(self.name, None)
        self.last_pet.pop(self.name, None)
        self.reset()

    def dismiss(self):
        self.panel.hide()
        self.pending = None
        self.until = 0.

    def mood(self):
        actor = self.overlay.stage.companion
        if actor and actor.resting:
            return "熟睡"
        focus = self.overlay.stage.focus
        if focus and not focus.paused:
            return {"study":"专注","trophy":"欣喜","tea":"放松"}[focus.phase]
        if monotonic() < self.mood_until:
            return self.emotion
        if actor and actor.pose in ("think", "typing", "read"):
            return "专注"
        return "悠闲"

    def pet(self):
        now = monotonic()
        if now - self.last_pet.get(self.name, -100) >= 2:
            if self.settings["journal_enabled"]:
                self.journal.edit(self.name).pets += 1
            self.respond("pet")
        self.last_pet[self.name] = now

    def respond(self, event):
        if event not in ("pet", "pout", "heart"):
            return
        now = monotonic()
        self.emotion, self.mood_until = MOODS[event], now + 10
        if self.settings["dialogue"] and now >= self.next_touch:
            # Let a double-click replace the first cheek tap.
            self.overlay.codex_panel.defer_empty_card(now + 6)
            self.pending = (event, now + .28, now + 5)
        self.changed.emit()

    def completed(self):
        if self.settings["journal_enabled"]:
            self.journal.edit(self.name).tasks += 1
        self.emotion, self.mood_until = MOODS["done"], monotonic() + 10
        self.changed.emit()
        if self.settings["dialogue"] and self.interval():
            return self.journal.line(self.name, "done", 0)
        return ""

    def request_chat(self):
        # An explicit request is also available when automatic speech is off.
        now = monotonic()
        self.overlay.codex_panel.defer_empty_card(now + 6)
        self.pending = ("manual", now, now + 8)
        if not self.timer.isActive():
            self.timer.start()

    def blocked(self, *, starting=True):
        o = self.overlay
        cards = o.codex_panel
        cleanup = self.controller.cleanup
        return (not o.isVisible() or o.fullscreen_quiet or o.awakening.busy or o.drag is not None or o.stage.trip
                or o.actions.isVisible() or o.bubble.isVisible()
                or cards.notice is not None or (starting and cards.progress_panel.isVisible())
                or cleanup.dialog is not None
                or cleanup.spell.timer.isActive() or cleanup.poll.isActive())

    def speak(self, event, now):
        o = self.overlay
        name = self.name
        actor = o.stage.companion
        if self.blocked() or (self.panel.isVisible() and event != "manual"):
            return False
        if event not in ("manual", "pet", "pout", "heart") and (
                not actor or actor.pose or actor.demo or actor.ambience.active or actor.touch.action
                or o.stage.thinking or o.stage.reaction.state() == QAbstractAnimation.State.Running):
            return False
        key = "chat" if event == "manual" else event
        index = self.chats.get(name, self.record.chats)
        line = self.journal.line(name, key, index)
        anchor = o.stage.avatar_rect().toAlignedRect()
        anchor.moveTopLeft(o.stage.mapToGlobal(anchor.topLeft()))
        area = (o.app.screenAt(anchor.center()) or o.screen()).availableGeometry()
        color = PROFILES[name].accent
        self.panel.heading.setStyleSheet(f"color: {color}; font-size: 14px; font-weight: 600")
        title = f"{self.display_name}  ·  {MOODS[key]}"
        if not self.panel.present(anchor.adjusted(-5, -6, 5, 6), area, title, (line,)):
            return False
        self.until = now + 4.8
        self.started = now
        self.emotion, self.mood_until = MOODS[key], now + 12
        self.next_touch = now + (20 if self.settings["dialogue_rate"] == "quiet" else 6)
        self.next_chat = now + self.interval()
        if key == "chat":
            self.chats[name] = index + 1
            if self.settings["journal_enabled"]:
                self.journal.edit(name).chats = index + 1
        if (actor and not actor.pose and not actor.touch.action and not o.stage.thinking
                and not actor.ambience.active and o.stage.reaction.state() != QAbstractAnimation.State.Running):
            gesture = {"morning":"wave", "hello":"wave", "return":"wave", "evening":"bow",
                       "chat":"cheer", "late":"think", "rest":"wave", "wake":"wave"}.get(key)
            if gesture:
                o.stage.play_reaction(gesture)
        self.changed.emit()
        return True

    def tick(self):
        now, local = monotonic(), datetime.now()
        today = local.date().isoformat()
        visible = self.overlay.isVisible() and not self.overlay.fullscreen_quiet
        name = self.name
        idle = idle_seconds()
        delta, event = self.presence.sample(name if visible else None, now, idle)
        if visible and idle < 300 and self.settings["journal_enabled"]:
            entry = self.journal.edit(name)
            if entry.last and today > entry.last:
                self.returning = (local.date() - date.fromisoformat(entry.last)).days >= 3
            entry.visit(today)
            entry.seconds += delta
        if now >= self.next_save:
            self.journal.save()
            self.next_save = now + 30
        if self.panel.isVisible() and (now >= self.until or self.blocked(starting=False)):
            self.panel.hide()
        if self.pending and now >= self.pending[2]:
            self.pending = None
        if self.pending and now >= self.pending[1]:
            if self.speak(self.pending[0], now):
                self.pending = None
        elif not self.pending and not self.overlay.stage.focus and self.settings["dialogue"] and visible and idle < 300:
            if event and self.interval():
                self.pending = (event, now + 2, now + 25)
            elif (now - self.started >= 4 and self.session_greetings.get(name) != today
                  and self.record.greeting != today):
                if self.speak(greeting(local.hour, self.returning), now):
                    self.session_greetings[name] = today
                    self.returning = False
                    if self.settings["journal_enabled"]:
                        self.journal.edit(name).greeting = today
                        self.journal.save()
            elif self.interval() and now >= self.next_chat and 8 < idle < 55:
                self.speak("chat", now)
        if not self.pending and not self.panel.isVisible() and not (
                self.live and (self.settings["journal_enabled"] or self.settings["dialogue"])):
            self.timer.stop()

    def close(self):
        self.timer.stop()
        self.dismiss()
        self.journal.save()
