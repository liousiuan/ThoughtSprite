import re
from datetime import date, timedelta

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton,
    QGridLayout, QInputDialog, QProgressBar, QScrollArea, QSlider, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from src.adapters.uia_rules import safe_id
from src.avatar.characters import CHARACTER_OPTIONS
from src.avatar.stage import AvatarStage
from src.avatar.personality import PROFILES


def label(text, role="Muted"):
    widget = QLabel(text)
    widget.setObjectName(role)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


def button(text, callback, role=""):
    widget = QPushButton(text)
    widget.setObjectName(role)
    widget.clicked.connect(callback)
    return widget


def card():
    widget = QFrame(objectName="Card")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(18, 15, 18, 16)
    layout.setSpacing(9)
    return widget, layout


def level_slider():
    widget = QSlider(Qt.Orientation.Horizontal)
    widget.setRange(1, 6)
    widget.setTickInterval(1)
    widget.setAccessibleName("角色形态等级")
    return widget


class SettingsWindow(QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.settings = controller.settings
        self.registry = controller.registry
        self.controls = {}
        self.setWindowTitle("ThoughtSprite Desktop · 设置")
        self.resize(1030, 665)
        self.setMinimumSize(880, 610)
        root = QWidget(objectName="Panel")
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        side = QFrame(objectName="Sidebar")
        side.setFixedWidth(186)
        navigation = QVBoxLayout(side)
        navigation.setContentsMargins(16, 25, 16, 21)
        navigation.setSpacing(4)
        navigation.addWidget(label("ThoughtSprite", "Brand"))
        navigation.addWidget(label("桌面精灵"))
        navigation.addSpacing(18)
        self.tabs = QButtonGroup(self, exclusive=True)
        self.stack = QStackedWidget()
        for index, (title, build) in enumerate((("通用", self.general), ("外观", self.appearance),
                                               ("动画", self.animation), ("环境感知", self.environment),
                                               ("星翼觉醒", self.awakening),
                                               ("识别", self.recognition), ("精灵档案", self.profile),
                                               ("一起专注", self.focus_page))):
            nav = QPushButton(title, objectName="Nav", checkable=True)
            self.tabs.addButton(nav, index)
            navigation.addWidget(nav)
            panel = QScrollArea(widgetResizable=True)
            inner = QWidget(objectName="ScrollBody")
            page = QVBoxLayout(inner)
            page.setContentsMargins(18, 14, 18, 17)
            page.setSpacing(11)
            build(page)
            page.addStretch()
            panel.setWidget(inner)
            self.stack.addWidget(panel)
        self.tabs.idClicked.connect(self.stack.setCurrentIndex)
        self.tabs.button(0).setChecked(True)
        navigation.addStretch()
        navigation.addWidget(button("沉浸式展示  ↗", controller.show_showcase))
        layout.addWidget(side)

        content = QVBoxLayout()
        content.setContentsMargins(23, 23, 23, 23)
        content.setSpacing(14)
        content.addWidget(label("设置", "Title"))
        self.status = label("等待 ChatGPT 桌面客户端")
        self.status.setWordWrap(True)
        content.addWidget(self.status)
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(self.stack, 3)
        body.addWidget(self.preview(), 2)
        content.addLayout(body, 1)
        layout.addLayout(content, 1)
        self.settings.changed.connect(self.sync_control)

    def add_check(self, parent, text, key, callback=None):
        widget = QCheckBox(text, checked=self.settings[key])
        widget.toggled.connect(callback or (lambda state: self.settings.set(key, state)))
        parent.addWidget(widget)
        self.controls[key] = widget

    def add_slider(self, layout, text, key, minimum, maximum, suffix="%"):
        title = QHBoxLayout()
        title.addWidget(label(text, "Section"))
        current = label(f"{self.settings[key]}{suffix}")
        title.addStretch()
        title.addWidget(current)
        layout.addLayout(title)
        widget = QSlider(Qt.Orientation.Horizontal)
        widget.setRange(minimum, maximum)
        widget.setValue(self.settings[key])
        widget.setAccessibleName(text)
        widget.valueChanged.connect(lambda value: current.setText(f"{value}{suffix}"))
        widget.valueChanged.connect(lambda value: self.settings.set(key, value))
        layout.addWidget(widget)
        self.controls[key] = widget, current, suffix

    def general(self, layout):
        layout.addWidget(label("桌面精灵", "Section"))
        self.add_check(layout, "显示桌面角色", "enabled")
        self.add_check(layout, "自动连接 ChatGPT", "auto_connect")
        self.add_check(layout, "自动跟随思考强度", "auto_effort")
        self.add_check(layout, "允许拖拽和点击角色", "interactive")
        self.add_check(layout, "编辑角色位置", "editing")
        self.add_check(layout, "未打开 ChatGPT 时显示精灵", "standalone_desktop")
        self.add_check(layout, "始终置顶", "always_on_top")
        self.add_check(layout, "随 ChatGPT 启动", "chatgpt_startup", self.chatgpt_startup)
        self.controls["chatgpt_startup"].setToolTip("打开官方 ChatGPT 桌面窗口时启动桌面精灵。")
        self.add_check(layout, "登录 Windows 后自动启动", "startup", self.startup)

    def appearance(self, layout):
        characters = QComboBox()
        characters.setAccessibleName("角色形象")
        for key, name in CHARACTER_OPTIONS.items():
            characters.addItem(name, key)
        characters.setCurrentIndex(characters.findData(self.settings["character"]))
        characters.currentIndexChanged.connect(lambda _index: self.controller.select_character(characters.currentData()))
        self.controls["character"] = characters
        layout.addWidget(label("角色形象", "Section"))
        layout.addWidget(characters)
        self.personality = label("")
        self.personality.setWordWrap(True)
        layout.addWidget(self.personality)
        self.describe_character()
        self.add_slider(layout, "角色高度", "size", 150, 620, " px")
        self.add_slider(layout, "透明度", "opacity", 20, 100)
        combo = QComboBox()
        for text, key in (("右侧 / 右下角", "right"), ("窗口内右下角", "inside"), ("左侧 / 左下角", "left")):
            combo.addItem(text, key)
        combo.setCurrentIndex(combo.findData(self.settings["anchor"]))
        combo.currentIndexChanged.connect(lambda _index: self.settings.set("anchor", combo.currentData()))
        self.controls["anchor"] = combo
        layout.addWidget(label("显示位置", "Section"))
        layout.addWidget(combo)
        self.add_check(layout, "显示角色等级", "show_level")
        self.add_check(layout, "显示已识别模型", "show_model")
        layout.addWidget(button("恢复默认位置", self.reset_position))

    def describe_character(self):
        profile = PROFILES.get(self.registry.character)
        if profile:
            self.personality.setText(f"{profile.nature}　｜　{'、'.join(profile.activities)}")

    def animation(self, layout):
        self.add_check(layout, "Codex 工作时播放思考动作", "codex_gestures")
        self.add_check(layout, "Codex 悬停任务卡片和结束提醒", "codex_task_feedback")
        self.add_check(layout, "待机动画", "idle")
        self.add_check(layout, "灵动陪伴（视线与自主待机）", "companion")
        layout.addWidget(label("自主移动", "Section"))
        roaming = QComboBox()
        for title, key in (("固定位置", "fixed"), ("局部活动", "local"), ("自由探索 · 巡游、坐姿与探头", "free")):
            roaming.addItem(title, key)
        roaming.setAccessibleName("自主移动")
        roaming.setCurrentIndex(roaming.findData(self.settings["roaming"]))
        roaming.currentIndexChanged.connect(lambda _: self.settings.set("roaming", roaming.currentData()))
        layout.addWidget(roaming)
        self.controls["roaming"] = roaming
        self.add_check(layout, "物理拖拽 · 松手惯性与边缘回弹", "physics")
        self.add_check(layout, "角色个性与专属待机动作", "personality")
        self.add_check(layout, "触碰互动（摸头、戳脸、局部轻颤、比心与拖拽）", "touch")
        self.add_check(layout, "同步打字（只感知键盘活动频率）", "sync_typing")
        self.add_check(layout, "自动入睡与唤醒", "auto_sleep")
        self.add_check(layout, "进化动画", "evolve")
        self.add_check(layout, "星光粒子", "particles")
        self.add_check(layout, "轻量模式", "low_power")
        self.add_slider(layout, "动画速度", "speed", 50, 160)
        self.add_slider(layout, "特效强度", "intensity", 0, 100)

    def profile(self, layout):
        self.profile_index = self.stack.count()
        dialogue = self.controller.dialogue
        top = QHBoxLayout()
        self.identity_label = label("", "Brand")
        top.addWidget(self.identity_label, 1)
        top.addWidget(button("改昵称", self.rename_companion))
        top.addWidget(button("聊一句", dialogue.request_chat, "Primary"))
        layout.addLayout(top)
        self.nature_label = label("")
        layout.addWidget(self.nature_label)
        grid = QGridLayout()
        self.metrics = []
        for i, title in enumerate(("陪伴天数", "活跃陪伴", "摸头次数", "Codex 完成")):
            tile = QFrame()
            tile.setStyleSheet("QFrame {background: #222646; border-radius: 9px;}")
            box = QVBoxLayout(tile)
            box.setContentsMargins(13, 9, 13, 10)
            box.setSpacing(3)
            box.addWidget(label(title))
            value = label("", "Section")
            box.addWidget(value)
            self.metrics.append(value)
            grid.addWidget(tile, i // 2, i % 2)
        layout.addLayout(grid)
        self.met_label = label("")
        layout.addWidget(self.met_label)
        self.add_check(layout, "开启自动对话与触摸回应", "dialogue")
        rate = QComboBox()
        for title, key in (("安静 · 问候和触摸回应", "quiet"), ("日常 · 闲聊间隔至少 30 分钟", "normal"),
                           ("活泼 · 闲聊间隔至少 10 分钟", "lively")):
            rate.addItem(title, key)
        rate.setAccessibleName("主动对话频率")
        rate.setCurrentIndex(rate.findData(self.settings["dialogue_rate"]))
        rate.currentIndexChanged.connect(lambda _: self.settings.set("dialogue_rate", rate.currentData()))
        layout.addWidget(rate)
        self.controls["dialogue_rate"] = rate
        self.add_check(layout, "在本机记录陪伴统计", "journal_enabled")
        note = label("精灵隐藏或电脑空闲满 5 分钟后暂停计时。关闭统计会保留已有记录。")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(button("清空当前精灵的档案", self.clear_profile))
        self.profile_timer = QTimer(self, interval=1000)
        self.profile_timer.timeout.connect(self.update_profile)
        self.stack.currentChanged.connect(self.update_profile)
        dialogue.changed.connect(self.update_profile)
        self.update_profile()

    def update_profile(self):
        if self.isVisible() and self.stack.currentIndex() == self.profile_index:
            if not self.profile_timer.isActive():
                self.profile_timer.start()
        else:
            self.profile_timer.stop()
        dialogue = self.controller.dialogue
        record = dialogue.record
        profile = PROFILES[dialogue.name]
        self.identity_label.setText(dialogue.display_name)
        self.identity_label.setStyleSheet(f"color: {profile.accent}")
        self.nature_label.setText(f"{CHARACTER_OPTIONS[dialogue.name]}    /    {profile.nature}    /    {dialogue.mood()}")
        minutes = int(record.seconds // 60)
        duration = f"{minutes // 60} 小时 {minutes % 60} 分" if minutes >= 60 else f"{minutes} 分 {int(record.seconds % 60)} 秒"
        for widget, value in zip(self.metrics, (f"{record.days} 天", duration, f"{record.pets} 次", f"{record.tasks} 项")):
            widget.setText(value)
        self.met_label.setText(f"初次记录    {record.first or '暂无'}      最近陪伴    {record.last or '暂无'}")
        self.controls["dialogue_rate"].setEnabled(self.settings["dialogue"])

    def showEvent(self, event):
        super().showEvent(event)
        self.update_profile()
        self.update_focus()

    def focus_page(self, layout):
        self.focus_index = self.stack.count()
        focus = self.controller.focus
        title = QHBoxLayout()
        self.countdown = label("", "Brand")
        title.addWidget(self.countdown,1)
        self.go = button("开始专注", self.start_or_pause, "Primary")
        self.stop = button("结束", focus.end)
        title.addWidget(self.go)
        title.addWidget(self.stop)
        layout.addLayout(title)
        self.progress = QProgressBar(textVisible=False)
        self.progress.setFixedHeight(6)
        self.progress.setRange(0,1000)
        self.progress.setStyleSheet("QProgressBar {background:#34385c;border:none;border-radius:3px} QProgressBar::chunk {background:#baa6ff;border-radius:3px}")
        layout.addWidget(self.progress)
        options = QWidget()
        self.options = options
        row = QHBoxLayout(options)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(6)
        self.length = QSpinBox(minimum=1,maximum=180,suffix=" 分")
        self.length.setAccessibleName("自定义专注分钟数")
        self.length.setValue(self.settings["focus_minutes"])
        self.length.valueChanged.connect(lambda n: self.settings.set("focus_minutes",n))
        for n in (25,45,60):
            row.addWidget(button(str(n),lambda checked=False,m=n:self.length.setValue(m)))
        row.addWidget(self.length)
        row.addWidget(label("休息"))
        rest = QSpinBox(minimum=0,maximum=60,suffix=" 分")
        rest.setAccessibleName("休息分钟数，零为跳过")
        rest.setValue(self.settings["break_minutes"])
        rest.valueChanged.connect(lambda n:self.settings.set("break_minutes",n))
        row.addWidget(rest)
        layout.addWidget(options)
        self.totals = label("", "Section")
        self.totals.setWordWrap(True)
        layout.addWidget(self.totals)
        self.week_line = label("")
        self.week_line.setWordWrap(True)
        layout.addWidget(self.week_line)
        grid = QGridLayout()
        self.bars = []
        for i,text in enumerate(("日期","近七日专注","轮次","Codex 完成")):
            grid.addWidget(label(text),0,i)
        grid.setColumnStretch(1,1)
        for i in range(7):
            bar = QProgressBar(textVisible=True)
            bar.setFixedHeight(21)
            bar.setStyleSheet("QProgressBar {background:#252a4c;border:none;color:white;text-align:center;border-radius:5px} QProgressBar::chunk {background:#6957a6;border-radius:5px}")
            widgets = (label(""),bar,label(""),label(""))
            for j,w in enumerate(widgets):
                grid.addWidget(w,i+1,j)
            self.bars.append(widgets)
        layout.addLayout(grid)
        note = label("提前结束仅保留实际专注时长。休息设为 0 可跳过。Codex 只统计启用档案记录后收到的成功完成事件。")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(button("清空工作统计", self.clear_focus))
        focus.changed.connect(self.update_focus)
        self.stack.currentChanged.connect(self.update_focus)
        self.update_focus()

    def start_or_pause(self):
        focus = self.controller.focus
        if focus.clock.phase == "idle":
            focus.start(self.length.value())
        else:
            focus.toggle()

    def clear_focus(self):
        clock = self.controller.focus.clock
        if QMessageBox.question(self,"清空工作统计","清空所有日期的番茄钟及工作统计？精灵档案不受影响。",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            clock.days.clear()
            clock.save()
            self.update_focus()

    def update_focus(self):
        c = self.controller.focus.clock
        idle = c.phase == "idle"
        self.countdown.setText("番茄钟" if idle else c.caption)
        self.options.setEnabled(idle)
        self.go.setVisible(c.phase != "trophy")
        self.go.setText("开始专注" if idle else "继续" if c.paused else "暂停")
        self.stop.setEnabled(not idle)
        self.stop.setText("跳过休息" if c.phase in ("tea","trophy") else "结束")
        self.progress.setValue(0 if idle else round(1000*(1-c.left/c.total)))
        today = date.today()
        dates = [today-timedelta(days=i) for i in range(7)]
        week = [c.stats(d) for d in dates]
        maximum = max(60, max(row[0] for row in week))
        def span(seconds):
            m,s = divmod(int(seconds),60)
            return f"{m//60}时{m%60}分" if m>=60 else f"{m}分{s:02}秒"
        self.totals.setText(f"今日  {span(week[0][0])}    ·    完成 {week[0][1]} 轮    ·    连续 {c.streak(today)} 天")
        self.week_line.setText(f"七日合计  {span(sum(v[0] for v in week))}    /    累计专注  {span(sum(v[0] for v in c.days.values()))}")
        for day,(seconds,rounds,tasks),(tag,bar,count,work) in zip(dates,week,self.bars):
            tag.setText("今天" if day==today else day.strftime("%m/%d"))
            bar.setRange(0,int(maximum))
            bar.setValue(int(seconds))
            bar.setFormat(span(seconds))
            count.setText(str(rounds))
            work.setText(str(tasks))

    def rename_companion(self):
        dialogue = self.controller.dialogue
        name, ok = QInputDialog.getText(self, "精灵昵称", "最多 12 个字符，留空恢复默认", text=dialogue.record.nickname)
        if ok:
            dialogue.rename(name)

    def clear_profile(self):
        dialogue = self.controller.dialogue
        if QMessageBox.question(self, "清空档案", f"清空 {CHARACTER_OPTIONS[dialogue.name]} 的昵称和陪伴记录？",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            dialogue.clear()

    def environment(self, layout):
        self.add_check(layout, "启用环境感知", "environment")
        monitor = getattr(self.controller, "environment", None)
        self.environment_status = label(monitor.status if monitor else "等待读数")
        self.environment_status.setWordWrap(True)
        layout.addWidget(self.environment_status)
        self.add_check(layout, "电量低至 20% 或接通电源", "env_power")
        self.add_check(layout, "CPU 使用率持续 15 秒达到 85%", "env_cpu")
        self.add_check(layout, "网络断开与恢复", "env_network")
        self.add_check(layout, "跟随播放音量律动", "env_audio")
        self.add_check(layout, "深夜提醒休息（23 时至次日 6 时）", "env_night")
        self.add_check(layout, "电脑唤醒时打招呼", "env_resume")
        layout.addWidget(label("显示策略", "Section"))
        self.add_check(layout, "同屏全屏时自动隐藏（独立开关）", "env_fullscreen")
        note = label("需要开启待机动画和灵动陪伴，并关闭轻量模式。仅读取系统播放音量峰值，不录音。视频和游戏也可能触发律动。右键精灵可预览。")
        note.setWordWrap(True)
        layout.addWidget(note)

    def awakening(self, layout):
        layout.addWidget(label("优化项目", "Section"))
        self.add_check(layout, "减少精灵的待机重绘", "awakening_reduce_idle")
        self.add_check(layout, "整理精灵自己的旧临时文件", "awakening_clean")
        self.add_check(layout, "测量系统内存和磁盘可用量", "awakening_measure")
        note = label("长按精灵约 0.8 秒启动星翼觉醒。可用量显示任务开始和结束时的系统读数。")
        note.setWordWrap(True)
        layout.addWidget(note)

    def recognition(self, layout):
        title = label("公开接口未提供桌面档位读取。UI Automation 规则需要在实际客户端上核验。")
        title.setWordWrap(True)
        layout.addWidget(title)
        self.add_check(layout, "Windows UI Automation", "uia")
        self.add_check(layout, "启用局部视觉匹配（需校准）", "vision")
        layout.addWidget(button("编辑档位映射", self.edit_mapping))
        layout.addWidget(button("配置 UIA 控件标识", self.edit_selectors))
        layout.addWidget(button("选择 ChatGPT 窗口", self.controller.pick_target))
        layout.addWidget(button("重新连接", self.controller.reconnect))
        layout.addWidget(button("打开诊断面板", self.controller.show_diagnostics))

    def preview(self):
        container, layout = card()
        self.preview_stage = AvatarStage(self.registry, self.settings, sky=True)
        self.preview_stage.setMinimumSize(215, 230)
        layout.addWidget(label("角色预览", "Section"))
        layout.addWidget(self.preview_stage, 1)
        self.preview_name = label(f"Lv.1   {self.registry[1].name}", "Section")
        layout.addWidget(self.preview_name)
        slider = level_slider()
        slider.valueChanged.connect(self.set_preview)
        layout.addWidget(slider)
        thumbnails = QHBoxLayout()
        thumbnails.setSpacing(3)
        self.forms = QButtonGroup(self, exclusive=True)
        for level in range(1, 7):
            tile = QPushButton(checkable=True)
            tile.setIconSize(QSize(31, 36))
            tile.setFixedSize(36, 43)
            tile.setStyleSheet("padding: 1px;")
            self.forms.addButton(tile, level)
            thumbnails.addWidget(tile)
        self.forms.idClicked.connect(slider.setValue)
        self.set_registry(self.registry)
        layout.addLayout(thumbnails)
        layout.addWidget(button("将预览设为手动形态", lambda: self.controller.manual(slider.value()), "Primary"))
        return container

    def set_registry(self, registry):
        self.registry = registry
        self.describe_character()
        self.preview_stage.set_registry(registry)
        for level in range(1, 7):
            form = registry[level]
            tile = self.forms.button(level)
            tile.setIcon(QIcon(form.image))
            tile.setAccessibleName(form.name)
            tile.setToolTip(f"Lv.{level} {form.name}")
        self.set_preview(self.preview_stage.level)

    def set_preview(self, level):
        self.forms.button(level).setChecked(True)
        self.preview_name.setText(f"Lv.{level}   {self.registry[level].name}")
        self.preview_stage.set_level(level)

    def update_status(self, state, target, *, codex_background=False):
        if codex_background:
            connection = "Codex 正在后台运行"
        else:
            connection = "ChatGPT 已连接" if target and target.visible else ("ChatGPT 已隐藏" if target else "等待 ChatGPT 连接")
        choice = ""
        if state.effort:
            suffix = f" → Lv.{state.level}" if state.mapped else " · 未映射"
            choice = f" · {state.effort}{suffix}"
        self.status.setText(f"{connection}   /   {state.source}{choice}")

    def sync_control(self, key):
        widget = self.controls.get(key)
        value = self.settings[key]
        if isinstance(widget, tuple):
            slider, current, suffix = widget
            with QSignalBlocker(slider):
                slider.setValue(value)
                current.setText(f"{value}{suffix}")
        elif isinstance(widget, QCheckBox):
            with QSignalBlocker(widget):
                widget.setChecked(value)
        elif isinstance(widget, QComboBox):
            with QSignalBlocker(widget):
                widget.setCurrentIndex(widget.findData(value))
        self.preview_stage.refresh_animation()

    def startup(self, enabled):
        try:
            self.settings.set_startup(enabled)
        except OSError:
            self.sync_control("startup")
            QMessageBox.warning(self, "开机启动", "无法更新 Windows 开机启动项。")

    def chatgpt_startup(self, enabled):
        try:
            self.settings.set_chatgpt_startup(enabled)
        except OSError:
            self.sync_control("chatgpt_startup")
            QMessageBox.warning(self, "随 ChatGPT 启动", "无法更新随 ChatGPT 启动的设置。")

    def reset_position(self):
        for key, value in (("anchor", "right"), ("offset_x", 0), ("offset_y", 0), ("size", 340)):
            self.settings.set(key, value)

    def edit_mapping(self):
        overrides = self.settings["mapping"]
        text, ok = QInputDialog.getMultiLineText(self, "角色等级映射",
                                                "只填写需要覆盖的项目。每行输入「档位 = 等级」或「模型|档位 = 等级」，等级为 1～6。",
                                                "\n".join(f"{key} = {value}" for key, value in overrides.items()))
        if ok:
            mapping = {}
            for line in text.splitlines():
                if not line.strip():
                    continue
                validate = re.fullmatch(r"([^=]{1,100})\s*=\s*([1-6])\s*", line)
                if not validate:
                    QMessageBox.warning(self, "映射格式", "每行必须包含一个有效的档位键和 1～6 级。")
                    return
                mapping[validate[1].strip()] = int(validate[2])
            self.settings.set("mapping", mapping)

    def edit_selectors(self):
        effort, ok = QInputDialog.getText(self, "思考档位控件", "输入诊断核实的 AutomationId，以逗号分隔。",
                                         text=", ".join(self.settings["effort_ids"]))
        if not ok:
            return
        model, ok = QInputDialog.getText(self, "模型控件", "输入诊断核实的 AutomationId，以逗号分隔。",
                                        text=", ".join(self.settings["model_ids"]))
        if ok:
            for key, raw in (("effort_ids", effort), ("model_ids", model)):
                entries = [item.strip() for item in raw.split(",") if item.strip()]
                if any(not safe_id(item) for item in entries):
                    QMessageBox.warning(self, "无效标识", "控件标识只接受英文字母、数字、下划线、句点、冒号和连字符。")
                    return
            self.settings.set("effort_ids", [item.strip() for item in effort.split(",") if item.strip()])
            self.settings.set("model_ids", [item.strip() for item in model.split(",") if item.strip()])
