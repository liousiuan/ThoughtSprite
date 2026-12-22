# ThoughtSprite Desktop

ThoughtSprite 是一个 Windows 桌面精灵。角色默认常驻桌面并置顶，只要 ThoughtSprite 仍在运行，退出 ChatGPT 或 Codex 后也可以继续互动。

- **五种桌面形象**。默认是 ChatGPT，也可选择 Claude、Grok、DeepSeek 和 Gemini。每种形象都有六个等级。
- **Codex 任务提示**。精灵会在工作时思考，悬停可查看各任务的最新进度，点击任务或结束提醒可跳转到对应对话。
- **桌面互动**。角色可以拖拽，支持点击动作、长按「星翼觉醒」和经确认后将桌面文件移入回收站。

## 运行 Windows 发行版

**[下载 ThoughtSprite 0.9.3（Windows x64 ZIP）](https://github.com/liousiuan/ThoughtSprite/releases/download/v0.9.3/ThoughtSpriteDesktop-0.9.3-windows-x64.zip)** · [查看发布说明](https://github.com/liousiuan/ThoughtSprite/releases/tag/v0.9.3)

升级前先从系统托盘退出旧版 ThoughtSprite。解压下载的 ZIP，双击其中的 `ThoughtSpriteDesktop.exe`。请保留同目录下的 `_internal`。发行版包含运行时，机器上可以没有 Python。

1. 启动后精灵会显示在桌面上。ThoughtSprite 图标位于 Windows 系统托盘，也可能在折叠区。可在 **设置 → 通用** 调整 **未打开 ChatGPT 时显示精灵** 和 **始终置顶**。
2. 从托盘打开 **角色展示**。选择 **手动预览** 后，滑块可切换萌芽、初识、凝思、觉醒、超越和神谕。
3. 从托盘的 **切换角色形态** 选择六档之一，把该形态应用到桌面悬浮窗。退出 Codex 后，精灵留在原位。Codex 在后台运行时，精灵仍会跟踪本地任务。
4. 左键轻点轮换跳跃、转圈和鞠躬，拖动会保存位置。按住精灵约 0.8 秒触发 **星翼觉醒**。提前松手会平滑取消蓄力，触发后会自动完成展翼、垂直升空、悬停反馈及降落。也可以在精灵右键菜单选择 **星翼觉醒 · 一键加速**。托盘的 **角色鼠标互动** 控制点击穿透，**编辑角色位置** 支持滚轮缩放及 `Ctrl` 加滚轮调整透明度。
5. 如需追踪档位，从托盘打开 **诊断**，点 **启用并重新识别思考档位**。回到 ChatGPT 切换两个档位，检查角色是否改变，以及诊断是否显示 **自动识别 · UI Automation**。

如需随 ChatGPT 启动，打开托盘 **打开设置 → 通用**，勾选 **随 ChatGPT 启动**。Windows 登录后，后台助手会等待官方 ChatGPT 桌面窗口出现，再启动桌面精灵。若本次已手动从托盘退出精灵，助手等到下一次 ChatGPT 桌面会话才再启动。

## 0.9.3 新体验

五位精灵的六个等级都支持以下互动。想先看看效果，可以右键精灵，选择 **环境感知 · 体验** 或 **灵动陪伴 · 体验**。下图均由程序渲染，展示 Lv.4 的动作。

### 环境感知

![五位精灵从上到下依次抱着电池、扇风、戴睡帽打哈欠](docs/screenshots/environment-093.png)

| 电脑状态 | 精灵的反应 |
| --- | --- |
| 使用电池且剩余电量不超过 20% | 抱电池提醒充电，接通电源后挥手 |
| CPU 使用率连续 15 秒达到或超过 85% | 拿出扇子扇风，提示持续高负载 |
| 网络断开或恢复 | 离线时托腮，重新联网后挥手 |
| 持续播放声音 | 随音量起伏，开启粒子后会飘出音符 |
| 本地时间 23 时至次日 6 时 | 戴睡帽打哈欠，每小时最多提醒一次 |
| 电脑从睡眠中恢复 | 挥手欢迎你回来 |

在 **设置 → 环境感知** 查看读数、逐项开关。看电影或玩游戏时，可以开启默认关闭的 **同屏全屏时自动隐藏**。退出全屏后精灵重新出现，期间收到的 Codex 完成提醒会依次弹出。

音频律动只读取默认播放设备的音量峰值，不使用麦克风，也不录音。视频和游戏声音同样会触发律动。

[查看全部 90 个环境动作](docs/screenshots/environment-all-093.png) · [环境感知使用说明](docs/COMPANION-093.md)

### 灵动陪伴

![ChatGPT 精灵从左到右依次敲键盘、阅读、入睡、伸懒腰和比心](docs/screenshots/interaction-093.png)

- **靠近和触碰**　精灵会看向附近的鼠标。来回轻扫头发可以摸头，点脸颊会鼓腮，双击会比心。
- **一起打字**　连续输入时，精灵跟着敲键盘。程序只感知键盘活动的时间和频率，不读取键码或输入文字。
- **休息和唤醒**　空闲时精灵会阅读、伸懒腰，约五分钟后抱枕入睡。移动鼠标或按键即可唤醒。

在 **设置 → 动画** 开启待机动画和灵动陪伴，关闭轻量模式。触碰互动、同步打字、自动入睡和角色个性都能单独调整。

### 五种性格与专属待机动作

![从左到右分别是 ChatGPT、Claude、Grok、DeepSeek 和 Gemini 的两组待机动作](docs/screenshots/personalities-093.png)

| ChatGPT | Claude | Grok | DeepSeek | Gemini |
| --- | --- | --- | --- | --- |
| 温柔神秘 | 文静好学 | 活泼调皮 | 乖巧细心 | 好奇爱玩 |
| 凝聚星光 | 品红茶 | 搞怪眨眼 | 拥抱小鲸鱼 | 追逐流星 |
| 整理羽翼 | 羽毛笔写作 | 举起战斧 | 吹泡泡 | 召唤星云 |

[查看各形象的触碰区域和待机时机](docs/COMPANION-092.md)

## 角色形象

1. 在 **设置 → 外观 → 角色形象** 中选择，或右键点 ThoughtSprite 托盘图标，再打开 **角色形象** 菜单。选择会立即生效并自动保存。
2. **角色形象** 决定人物，**切换角色形态** 用于手动锁定人物的等级。想让人物继续按 ChatGPT 或 Codex 的档位进化，请保持 **自动跟随模式**。
3. 右键点精灵可播放动作。左键轻点轮换跳跃、转圈和鞠躬，长按约 0.8 秒触发星翼觉醒。Claude、Grok、DeepSeek 和 Gemini 的每个等级都拥有专属的挥手、跳跃、托腮思考、转圈、鞠躬和星翼觉醒动作图。

### 新形象图集

| Claude | Grok |
| --- | --- |
| [![Claude 的六级形态](assets/concepts/ai-characters/claude-levels.png)](assets/concepts/ai-characters/claude-levels.png) | [![Grok 的六级形态](assets/concepts/ai-characters/grok-levels.png)](assets/concepts/ai-characters/grok-levels.png) |
| [Lv.4 六种动作](assets/concepts/ai-characters/claude-actions.png) | [Lv.4 六种动作](assets/concepts/ai-characters/grok-actions.png) |
| **DeepSeek** | **Gemini** |
| [![DeepSeek 的六级形态](assets/concepts/ai-characters/deepseek-levels.png)](assets/concepts/ai-characters/deepseek-levels.png) | [![Gemini 的六级形态](assets/concepts/ai-characters/gemini-levels.png)](assets/concepts/ai-characters/gemini-levels.png) |
| [Lv.4 六种动作](assets/concepts/ai-characters/deepseek-actions.png) | [Lv.4 六种动作](assets/concepts/ai-characters/gemini-actions.png) |

其余等级的动作图按角色与等级命名，见 [全等级动作图目录](assets/concepts/ai-characters/level-actions)。

## 实机截图

截图来自 Windows 上运行的 ThoughtSprite 0.7.8。任务卡片和结束提醒使用演示数据。

### 桌面精灵

![桌面上的 ThoughtSprite 精灵，当前形态为 Lv.5 超越](docs/screenshots/desktop-sprite.png)

### Codex 任务卡片

![悬停精灵后显示两项 Codex 任务的标题和最新进度](docs/screenshots/codex-tasks.png)

### 任务结束提醒

![精灵旁的工作已结束提醒，提示点击查看对应对话](docs/screenshots/codex-completion.png)

### 六种等级的动作预览

| Lv.1 萌芽 · 挥手 | Lv.2 初识 · 跳跃 |
| --- | --- |
| ![Lv.1 萌芽笑着挥手](docs/screenshots/lv1-wave.png) | ![Lv.2 初识腾空屈膝](docs/screenshots/lv2-jump.png) |
| **Lv.3 凝思 · 托腮思考** | **Lv.4 觉醒 · 转圈** |
| ![Lv.3 凝思托腮思考](docs/screenshots/lv3-think.png) | ![Lv.4 觉醒转身露出背面](docs/screenshots/lv4-spin.png) |
| **Lv.5 超越 · 鞠躬** | **Lv.6 神谕 · 星翼觉醒** |
| ![Lv.5 超越低头鞠躬](docs/screenshots/lv5-bow.png) | ![Lv.6 神谕展开星翼升空](docs/screenshots/lv6-ascend.png) |

## 角色动作和等级标签

精灵右键菜单可直接播放挥手、庆祝和托腮思考。精灵会根据 Codex Desktop 的本地任务状态播放思考动作，最小化窗口后仍会继续跟踪。悬停在角色身上会在旁边列出每项任务的标题和 Codex 最近发布的进度消息。可滚动列表，点击任一任务跳到对应的对话。多个任务结束或中断后，提醒按顺序弹出，每条显示约 7 秒。点击提醒会打开对应对话并进入下一条提醒。 [Codex 桌面对话链接](https://learn.chatgpt.com/docs/app/commands#chats)

任务信息取自本机 Codex Desktop 的会话索引和运行记录。若任务没有可读的本地记录，精灵会用可见的输入区按钮判断工作状态，最小化后保留上一次判断。结束弹窗需要明确的本地结束事件。可在 **设置 → 动画** 分别关闭自动思考和任务卡片提醒。**托盘 → 显示等级标签** 可立即控制精灵下方的等级显示，也可在 **设置 → 外观** 调整。

## 星翼觉醒

在 **设置 → 星翼觉醒** 可以分别配置三项操作。

- **减少精灵的待机重绘** 默认开启。触发后，将本次运行中精灵的待机重绘间隔从 33 ms 调整为 50 ms。待机悬浮仍可播放。已开启轻量模式时，待机动画本来就已暂停，这项操作没有额外收益。
- **整理精灵自己的旧临时文件** 默认关闭。只处理本地应用数据目录下 ThoughtSprite 专用临时目录中，存在至少七天、带符合规则的文件名和应用文件头的闲置临时文件。面板显示实际清理的文件和字节数。
- **测量系统内存和磁盘可用量** 默认开启。面板显示操作前后 Windows 实测读数。其他应用和系统活动也会影响这些读数。

精灵独立常驻时也可以触发觉醒。 [星翼觉醒动态预览](assets/previews/starwing-awakening.webp)

## 桌面文件清理与档位

清理桌面文件时，右键精灵，选 **清理桌面文件…**，再左键点击桌面上的单个文件。精灵旁会打开独立的 **「是这个文件吗？」** 弹窗。核对完整路径并点 **移到回收站** 后，精灵会画出法阵，星光飞向文件，命中时再次核验文件身份并尝试移入回收站。取消、超时或文件发生变化都会结束操作。此功能只处理 Windows 桌面上的普通文件。 [施法预览](assets/previews/cleanup-spell.webp) · [Qt 回收站接口](https://doc.qt.io/qt-6/qfile.html#moveToTrash)

在 Work 或桌面 Codex 中，程序可从输入区按钮的 `GPT-6.2 Sol Ultra` 这类无障碍名称直接识别档位，浮层关闭也可以读取。若客户端仅在 **选择推理强度** 浮层打开时公开档位，关闭后会保留最后一次已确认的读数。

| Work/Codex 档位 | 默认角色 |
| --- | --- |
| Light（轻度） | Lv.1 萌芽 |
| Medium（中） | Lv.2 初识 |
| High（高） | Lv.3 凝思 |
| Extra High（极高） | Lv.4 觉醒 |
| Max | Lv.5 超越 |
| Ultra | Lv.6 神谕 |

设置顶部同时显示识别到的档位和角色等级。隐藏可选档位后，剩余档位沿用各自的默认等级。 [OpenAI Work 和 Codex 说明](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)

Windows 10 22H2 x64 上已验证构建、启动和原生测试窗口。已在官方桌面客户端实测读取关闭浮层后的 `GPT-6.2 Sol Ultra`。设置保存在当前用户的 `HKCU\Software\ThoughtSprite\Desktop`。随 ChatGPT 启动和登录 Windows 后自动启动都默认关闭，可以分别设置。移动发行目录后，重新关闭并开启对应的启动选项以更新路径。卸载前可在设置关闭两个启动选项，然后退出托盘程序并移除发行目录。

## 识别状态

| 状态 | 含义 |
|---|---|
| 自动识别 · UI Automation | 当前目标有符合规则的公开档位选择 |
| 上一次已确认状态 | 该窗口当前缺少读数，显示本次运行中此前确认的状态 |
| 视觉辅助识别 | 用户启用并校准的小区域与某档样本匹配 |
| 手动选择 | 当前是托盘或设置选定的本地形态 |
| 未知状态 | 当前没有可信档位读数，悬浮角色使用 Lv.1 |

识别优先使用有明确语义的档位标签和菜单选中状态。只有离散滑块数值时，二至六档使用预设视觉映射，例如四档按 Lv.1、Lv.3、Lv.4、Lv.5 映射。可在设置的 **档位映射** 中用 `Extended = 4`、`GPT-5|Extended = 5` 或 `#2/4 = 3` 覆盖默认值。设置窗口和独立展示窗口的预览滑块只控制本地预览。

## 源码运行与构建

在 Windows 终端中进入项目目录，使用 Python 3.12 x64。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --settings
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\build_windows.py --zip
```

构建输出为 `dist/ThoughtSpriteDesktop/`。工作区提供的是附件 PNG，原件保存在 `assets/original/reference.png`。运行 `scripts/process_characters.py` 可重新裁切、抠图并生成预览。素材配置是 `assets/characters/frost_dragon/character.json`。在发行目录，可把完整素材目录放到 EXE 旁的 `assets/characters/frost_dragon/` 覆盖内置素材。

- [默认 ChatGPT 的六形态预览](assets/previews/six-forms.png)
- [动作图集与生成提示](docs/MOTION_ART.md)
- [架构](docs/ARCHITECTURE.md)
- [UI Automation 诊断与实机验证](docs/UIA_ADAPTER.md)
- [官方接口核查和客户端兼容性](docs/FEASIBILITY.md)
- [测试报告与已知限制](docs/TEST_REPORT.md)
- [Live2D 升级方案](docs/ROADMAP.md)
