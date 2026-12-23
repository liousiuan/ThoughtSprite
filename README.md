# ThoughtSprite Desktop

一只住在 Windows 桌面上的精灵。写代码时，它可以显示 Codex 的任务进度，也可以陪你计时专注。关掉 ChatGPT 和 Codex 后，只要 ThoughtSprite 还在运行，精灵就能继续陪伴你。

**v0.9.13 · Windows x64**　[下载安装包（MSI）](https://github.com/liousiuan/ThoughtSprite/releases/download/v0.9.13/ThoughtSpriteDesktop-0.9.13-windows-x64.msi) · [下载便携版（ZIP）](https://github.com/liousiuan/ThoughtSprite/releases/download/v0.9.13/ThoughtSpriteDesktop-0.9.13-windows-x64.zip) · [发行说明与校验值](https://github.com/liousiuan/ThoughtSprite/releases/tag/v0.9.13)

![银霜龙族从左到右的六个形态：萌芽、初识、凝思、觉醒、超越、神谕](docs/screenshots/forms-0913.png)

## 安装与首次使用

升级前请先从系统托盘退出旧版。两个版本都包含 Python 运行环境，选一个即可。

| 版本 | 使用方法 |
| --- | --- |
| MSI 安装版 | 双击安装到当前 Windows 用户，在开始菜单搜索 **ThoughtSprite Desktop**。卸载时从 Windows 设置的应用列表中移除。 |
| ZIP 便携版 | 完整解压，打开 `ThoughtSpriteDesktop` 文件夹，双击 `ThoughtSpriteDesktop.exe`。请保留旁边的 `_internal` 文件夹。 |

发行文件未做代码签名。请从本仓库的 [Releases](https://github.com/liousiuan/ThoughtSprite/releases) 下载，可以用 `Get-FileHash .\文件名 -Algorithm SHA256` 对照发布页的 `SHA256SUMS.txt`。

第一次启动后，**右键精灵**就能打开互动菜单。想调整外观或恢复鼠标互动，请右键任务栏通知区域的 ThoughtSprite 图标。如果没看到图标，先展开托盘折叠区。

- 从 **角色形象** 选择 ChatGPT、Claude、Grok、DeepSeek 或 Gemini。每位角色都有六种形态。打开 **角色展示** 可以先预览，选择 **切换角色形态** 会锁定桌面上的等级。
- 拖动精灵可以保存位置。打开托盘的 **编辑角色位置** 后，滚轮调整大小，按住 `Ctrl` 滚动调整透明度。完成后退出编辑模式。
- 想让精灵随思考档位变化，请开启 **自动跟随模式**。识别不到时，打开 **诊断 → 启用并重新识别思考档位**，再回到客户端切换档位。[查看档位映射与诊断](#识别状态)

## 从 v0.9.3 升级后可以试什么

### 聊一句，或让精灵出去走走

![新版右键菜单，右侧依次演示巡游、坐姿、探头和悬空](docs/screenshots/menu-0913.png)

**聊一句** 会触发一条角色台词。打开 **精灵档案** 可以改昵称、查看陪伴天数和摸头次数，也能把主动对话调成安静、日常或活泼。五个角色分别保存档案。台词由本地事件触发，无需模型 API。[档案记录范围](docs/COMPANION-094.md)

选择 **自由探索**，让精灵绕一小圈、去任务栏坐坐，或者从屏幕边缘探头。选择 **回到原位** 可以提前结束。默认位置固定，想让它空闲时自己出发，可在 **设置 → 动画 → 自主移动** 选择局部活动或自由探索。这里也能关闭拖动后的滑行与回弹。[探索和拖拽](docs/COMPANION-095.md)

### 开始一轮专注

![精灵伏案书写，完成后举起星杯，再捧杯休息。脚下显示倒计时和进度环](docs/screenshots/focus-0913.png)

右键精灵或托盘图标，选择 **一起专注 → 专注 25 分钟**。也可选 45 或 60 分钟。在 **设置 → 一起专注** 自定义时长、设置休息时间或查看近七天统计。

专注期间精灵会暂停自主探索和主动闲聊，Codex 任务提醒照常显示。提前结束会保留实际专注时长。锁屏或退出后，未完成的计时需要手动继续。[计时与统计规则](docs/COMPANION-096.md)

### 同时查看精灵对话和 Codex 进度

![演示数据：精灵右侧显示一句对话，下方显示两项 Codex 任务的最新进度](docs/screenshots/codex-0913.png)

鼠标停在精灵身上，工作卡会优先显示在脚下，避开已有的对话气泡。下方空间不足时会另找位置。任务较多可以滚动，点击带链接的任务或结束提醒即可回到对应的 Codex 对话。图中使用演示任务。

精灵从本机 Codex Desktop 的会话索引和运行记录读取任务状态。没有可读记录时，会参考可见输入区的按钮。看到「最近一次检测为工作中」表示仍在等待确认。只有读到明确的结束事件才会弹出结束提醒，多条提醒依次显示，每条约 7 秒。可在 **设置 → 动画** 分别关闭自动思考和任务卡片。

### 看看银霜龙族的新动作

![上排为一级萌芽，下排为二级初识，展示待机、眨眼、思考、挥手、打字、鼓腮、飞行和喝茶](docs/screenshots/actions-0913.png)

ChatGPT 的一级和二级重新绘制了立绘和配套动作。移动鼠标可以看到视线跟随，靠近脸部时的小幅抖动会被忽略，高等级的转头更轻。轻点精灵轮换跳跃、转圈和鞠躬，也能用 **表演动作** 直接选择。

## 更多互动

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

右键精灵打开 **日常互动** 或 **环境感知**，可以直接预览对应动作。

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

### 其他四位角色的六级形态

| Claude | Grok |
| --- | --- |
| [![Claude 的六级形态](assets/concepts/ai-characters/claude-levels.png)](assets/concepts/ai-characters/claude-levels.png) | [![Grok 的六级形态](assets/concepts/ai-characters/grok-levels.png)](assets/concepts/ai-characters/grok-levels.png) |
| [Lv.4 六种动作](assets/concepts/ai-characters/claude-actions.png) | [Lv.4 六种动作](assets/concepts/ai-characters/grok-actions.png) |
| **DeepSeek** | **Gemini** |
| [![DeepSeek 的六级形态](assets/concepts/ai-characters/deepseek-levels.png)](assets/concepts/ai-characters/deepseek-levels.png) | [![Gemini 的六级形态](assets/concepts/ai-characters/gemini-levels.png)](assets/concepts/ai-characters/gemini-levels.png) |
| [Lv.4 六种动作](assets/concepts/ai-characters/deepseek-actions.png) | [Lv.4 六种动作](assets/concepts/ai-characters/gemini-actions.png) |

其余等级的动作图按角色与等级命名，见 [全等级动作图目录](assets/concepts/ai-characters/level-actions)。

## 星翼觉醒

按住精灵约 0.8 秒，或右键选择 **星翼觉醒 · 加速**。精灵会展翼升空，显示结果后自动降落。以下三项操作在 **设置 → 星翼觉醒** 中分别配置。

- **减少精灵的待机重绘** 默认开启。触发后，将本次运行中精灵的待机重绘间隔从 33 ms 调整为 50 ms。待机悬浮仍可播放。已开启轻量模式时，待机动画本来就已暂停，这项操作没有额外收益。
- **整理精灵自己的旧临时文件** 默认关闭。只处理本地应用数据目录下 ThoughtSprite 专用临时目录中，存在至少七天、带符合规则的文件名和应用文件头的闲置临时文件。面板显示实际清理的文件和字节数。
- **测量系统内存和磁盘可用量** 默认开启。面板显示操作前后 Windows 实测读数。其他应用和系统活动也会影响这些读数。

精灵独立常驻时也可以触发觉醒。 [星翼觉醒动态预览](assets/previews/starwing-awakening.webp)

## 桌面文件清理

清理桌面文件时，右键精灵，选 **桌面工具 → 清理桌面文件…**，再左键点击桌面上的单个文件。精灵旁会打开独立的 **「是这个文件吗？」** 弹窗。核对完整路径并点 **移到回收站** 后，精灵会画出法阵，星光飞向文件，命中时再次核验文件身份并尝试移入回收站。取消、超时或文件发生变化都会结束操作。此功能只处理 Windows 桌面上的普通文件。 [施法预览](assets/previews/cleanup-spell.webp) · [Qt 回收站接口](https://doc.qt.io/qt-6/qfile.html#moveToTrash)

## 思考档位与自动跟随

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

Windows 10 22H2 x64 上已验证构建、启动和原生测试窗口。已在官方桌面客户端实测读取关闭浮层后的 `GPT-6.2 Sol Ultra`。设置保存在当前用户的 `HKCU\Software\ThoughtSprite\Desktop`。随 ChatGPT 启动和登录 Windows 后自动启动都默认关闭，可以分别设置。移动发行目录后，重新关闭并开启对应的启动选项以更新路径。卸载前可在设置关闭两个启动选项，然后退出托盘程序并卸载 MSI 或移除便携版目录。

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

构建脚本输出 `dist/ThoughtSpriteDesktop/` 和带版本号的 ZIP。要额外生成当前用户的 MSI，将 WiX Toolset 3.14 的二进制文件解压到 `build/wix314/`，再运行以下命令。

```powershell
.\.venv\Scripts\python.exe scripts\build_msi.py --wix build\wix314
```

角色配置在 `assets/characters/frost_dragon/character.json`。前两级使用 `silver-1.png` 和 `silver-2.png` 以及相应的动作图集。早期的 `scripts/process_characters.py` 使用旧版参考图，重新裁切时请指定独立输出目录。发行版允许在 EXE 旁放置完整的 `assets/characters/frost_dragon/` 覆盖内置素材。

- [动作图集与生成提示](docs/MOTION_ART.md)
- [架构](docs/ARCHITECTURE.md)
- [UI Automation 诊断与实机验证](docs/UIA_ADAPTER.md)
- [官方接口核查和客户端兼容性](docs/FEASIBILITY.md)
- [测试报告与已知限制](docs/TEST_REPORT.md)
- [Live2D 升级方案](docs/ROADMAP.md)
