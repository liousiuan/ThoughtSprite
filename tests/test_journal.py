import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QSettings

from src.avatar.lines import LINES, MOODS
from src.avatar.personality import PROFILES
from src.services.journal import Journal, Presence, greeting


def test_five_distinct_libraries_and_time_windows():
    assert LINES.keys() == PROFILES.keys()
    assert all(lines.keys() == MOODS.keys() for lines in LINES.values())
    assert len({lines["done"] for lines in LINES.values()}) == 5
    assert [greeting(hour, False) for hour in (0, 6, 11, 18, 23)] == [
        "late", "morning", "hello", "evening", "late"]
    assert greeting(11, True) == "return"


def test_profiles_stay_separate_and_survive_restart(tmp_path):
    store = QSettings(str(tmp_path / "profiles.ini"), QSettings.Format.IniFormat)
    j = Journal(store)
    record = j.edit("claude")
    record.nickname = "小茶"
    record.pets += 1
    for day in ("2026-04-02", "2026-04-02", "2026-04-07"):
        record.visit(day)
    j.edit("grok").tasks += 2
    j.save()
    reopened = Journal(store)
    assert reopened.get("claude") == record
    assert record.days == 2
    assert record.first == "2026-04-02"
    assert reopened.get("grok").tasks == 2
    assert not reopened.get("grok").nickname
    reopened.clear("claude")
    assert not reopened.get("claude").pets
    assert reopened.get("grok").tasks == 2


def test_journal_ignores_corrupt_values(tmp_path):
    store = QSettings(str(tmp_path / "profiles.ini"), QSettings.Format.IniFormat)
    store.setValue("journal/chatgpt", '{"seconds":-20,"pets":"1","last":"unknown"}')
    assert Journal(store).get("chatgpt").seconds == 0
    store.setValue("journal/claude", "oops")
    assert Journal(store).get("claude").days == 0


def test_elapsed_excludes_hidden_lock_sleep_and_character_switch():
    p = Presence()
    assert p.sample("claude", 1, 0) == (0, None)
    assert p.sample("claude", 2, 0) == (1, None)
    assert p.sample("claude", 3, 300) == (0, None)
    assert p.sample("claude", 4, 0) == (0, "wake")
    assert p.sample("claude", 5, 0) == (1, None)
    assert p.sample(None, 6, 0) == (0, None)
    assert p.sample("claude", 7, 0) == (0, None)
    assert p.sample("grok", 8, 0) == (0, None)
    assert p.sample("grok", 8000, 0) == (0, None)
    p.continuous = 7199.
    assert p.sample("grok", 8001, 0) == (1, "rest")
    assert p.sample("grok", 8002, 0) == (1, None)


def test_dialogue_on_windows(tmp_path):
    subprocess.run([sys.executable, "-c",
                    "import runpy,sys;runpy.run_path(sys.argv[1])['_desktop'](sys.argv[2])",
                    str(Path(__file__).resolve()), str(tmp_path / "dialogue.ini")], check=True, timeout=35)


def _desktop(path):
    sys.coinit_flags = 0
    from dataclasses import replace
    from PySide6.QtWidgets import QApplication
    from src.core.application import Application
    from src.core.state import Evidence
    from src.services.codex_work import WorkSnapshot, WorkTurn
    from src.services.settings import Settings
    from src.ui import companion_dialogue

    # Both the actor and the dialogue must see the same active desktop.
    from src.services import companion_input
    companion_input.idle_seconds = companion_dialogue.idle_seconds = lambda: 0
    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(path, QSettings.Format.IniFormat))
    controller = Application(app, settings, track=False)
    d = controller.dialogue
    o = controller.overlay
    try:
        controller.manual(4)
        entries = [a for a in o.actions.actions() if not a.isSeparator()]
        assert [a.text() for a in entries[:3]] == ["聊一句", "精灵档案", "一起专注"]
        assert len(entries) == 9
        assert len(entries[3].menu().actions()) == 6
        assert entries[-1].menu().actions()[0].isCheckable()
        d.open_profile()
        window = controller.windows["settings"]
        assert window.stack.currentIndex() == window.profile_index
        app.processEvents()
        d.started -= 10
        d.tick()
        assert d.panel.isVisible() and d.record.greeting, (d.blocked(), o.stage.trip, o.stage.current_pose())
        d.dismiss()
        d.tick()
        assert not d.panel.isVisible()
        for name in PROFILES:
            controller.select_character(name)
            d.request_chat()
            d.tick()
            assert d.panel.isVisible() and d.panel.details.text() in LINES[name]["chat"]
            anchor = o.stage.avatar_rect().toAlignedRect()
            anchor.moveTopLeft(o.stage.mapToGlobal(anchor.topLeft()))
            assert not d.panel.geometry().intersects(anchor)
            assert o.stage.level == 4
            d.dismiss()
            o.stage.petted.emit()
            o.stage.petted.emit()
            assert d.record.pets == 1
        d.rename("星星")
        assert window.identity_label.text() == "星星"
        controller.request = replace(controller.request, activity=True)
        work = WorkSnapshot(ended=tuple(WorkTurn("thread", str(i), "private", state=state)
                                       for i,state in enumerate(("finished", "interrupted", "failed", "finished"))))
        for _ in range(2):
            controller.observed(controller.request, Evidence(), [], "", work=work)
        assert d.record.tasks == 2
        assert len(o.codex_panel.notices) == 4
        assert o.codex_panel.notice[1].response == LINES["gemini"]["done"]
        d.request_chat()
        d.tick()
        assert not d.panel.isVisible()
        o.codex_panel.reset()
        settings.set("dialogue", False)
        settings.set("journal_enabled", False)
        d.completed()
        d.last_pet.clear()
        d.pet()
        d.tick()
        assert d.record.tasks == 2 and d.record.pets == 1 and not d.panel.isVisible()
        d.journal.save()
        assert "private" not in settings.store.value("journal/gemini")
        assert "thread" not in settings.store.value("journal/gemini")
        d.clear()
        assert not d.record.nickname and d.journal.get("grok").pets == 1
    finally:
        controller.close()
