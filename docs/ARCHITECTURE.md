# 架构

```mermaid
flowchart LR
    Windows[Windows 前台窗口与 WinEvent] --> Tracker[ChatGPTWindowDetector / WindowTracker]
    Tracker --> Overlay[AvatarOverlay]
    Tracker --> Worker[独立 MTA 工作线程]
    Worker --> UIA[ReasoningEffortDetector]
    Worker --> Vision[可选局部视觉匹配]
    UIA --> State[StateManager]
    Vision --> State
    State --> Overlay
    State --> Showcase[ShowcaseWindow]
    Tray[托盘与设置] --> State
    Settings[QSettings] --> Tray
    Registry[六个角色形态、动作图集及锚点] --> Overlay
    Registry --> Showcase
```

`window_detector.py` 使用只读的进程查询句柄获取 Windows 包家族和可执行文件名。窗口类、所有者、样式、DWM 矩形及 DPI 用于分层与定位。`WindowTracker` 监听前台变化、创建/销毁、最小化和位置变化，并以低频复查补足缺失通知。系统锁屏通知注册到悬浮窗口的原生句柄。工具只访问窗口元数据。

`effort_worker.py` 在独立线程维护 MTA 中的 UI Automation 订阅，合并短时间内的事件，忽略过期目标的返回结果。没有公开档位时可回退到用户校准的视觉匹配。视觉采集直接复制小矩形，像素与样本都留在进程内存中。`StateManager` 保存每个窗口本次运行最后一次读数并解析映射，手动模式直接使用用户选定的等级。

`AvatarOverlay` 使用 Qt 透明工具窗和 Win32 非激活样式。位置按当前显示器的原生工作区转换为 Qt 坐标，最小化时保留最近的位置参考。显示层级随前台窗口更新。`AvatarStage` 用 0.6.0 的图集绘制独立姿势，按锚点对齐。展翼过渡增加局部翼尖形变与分层光效，透明的拖尾窗口和结果面板都采用鼠标穿透。

`Awakening` 以 16 ms 精确定时器驱动状态，使用单调时钟计时。状态依次为 `Idle → Charging → Awakening → Ascending → Optimizing → Completed → Returning → Idle`。拖拽或未达阈值的松手会从蓄力平滑回到待机。精灵窗口沿触发时的显示器工作区升降，后台优化通过独立线程执行，双方都到位后显示结果。待机使用独立计时器，设置可降低重绘频率。

优化服务只读取当前物理内存与用户卷的真实数值，并按用户设置清理符合条件的应用自有临时文件。Windows 原生句柄用于核验本地路径、文件类型、文件头和占用状态，同一句柄完成检查及清理。手动选中文件并确认的桌面清理仍使用原先的独立路径。

启用 **随 ChatGPT 启动** 后，由当前用户的 Windows `Run` 注册项启动后台助手。助手在当前 Windows 会话内复用只读窗口检测，识别官方桌面窗口后启动精灵。助手和 Qt 主程序使用独立的单实例机制，同一 ChatGPT 会话只触发一次。 [Microsoft Run 注册项说明](https://learn.microsoft.com/en-us/windows/win32/setupapi/run-and-runonce-registry-keys)

桌面清理在用户开启点选期间读取桌面鼠标位置，以 UI Automation 命中的图标与资源管理器单选项交叉确认。独立对话框按精灵窗口位置和显示器可用区域确定位置，并展示文件的完整路径。收到明确确认并复核文件身份后，通过 Qt 的 Windows 回收站接口处理单个文件。 [Qt QFile 回收站接口](https://doc.qt.io/qt-6/qfile.html#moveToTrash)

Windows 窗口发现、识别、角色素材和渲染属于独立模块。`EffortAdapter` 描述只读状态读取接口，`StateManager` 和角色配置可直接用于其他平台桥接。
