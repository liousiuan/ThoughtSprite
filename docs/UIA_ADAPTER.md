# ChatGPT UI Automation 实机验证

使用普通用户权限运行，权限级别与 ChatGPT 桌面客户端一致。打开 Windows 版 ChatGPT 中带有推理选择器的页面，保持其可见。Work 或桌面 Codex 中请展开 **选择推理强度**。ChatGPT Classic 可分别检查主窗口和快捷聊天窗口。

```powershell
.\.venv\Scripts\python.exe scripts\detect_chatgpt_windows.py
.\.venv\Scripts\python.exe scripts\inspect_chatgpt_uia.py --watch 60
```

多窗口时给 `--hwnd` 传入检测工具输出的句柄，支持十进制和 `0x` 十六进制。`--watch` 期间即使窗口最小化，工具也会继续等待可见窗口。思考档位打开后，手动选择两到三个不同档位，再关闭菜单，比较每次输出的 `evidence`、`controls` 和 `events`。验证不需要发送聊天消息。前台操作请在用户客户端完成。

| 字段 | 用途 |
|---|---|
| `automation_id`, `name`, `type` | 匹配的限定控件元数据 |
| `client_dip_rect` | 相对客户区的左、上、宽、高，单位为设备无关像素 |
| `value`, `minimum`, `maximum`, `small_change` | 仅在可读取相关模式时出现 |
| `position` | 证据中的零基索引及离散档位总数 |
| `events` | 当前窗口的结构订阅状态，可结合值变更验证实际事件 |

Work/Codex 诊断中的 `composer_model_effort` 来自输入区按钮的复合名称，例如真机读取的 `GPT-6.2 Sol Ultra`，其中包含模型和当前档位。**选择推理强度** 浮层也可提供 `reasoning_panel_value` 和 `reasoning_panel_model`。入口按钮、紧邻的滑块或浮层所属控件组用于限定读取范围。若只有滑块序号，Work/Codex 不按整数位置猜档位，因为用户可以隐藏某些档位。

Work/Codex 按 `Light`、`Medium`、`High`、`Extra High`、`Max`、`Ultra` 依次映射至 Lv.1～Lv.6。真机的中文按钮依次公开「轻度」「中」「高」「极高」「Max」「Ultra」。浮层可读时优先使用浮层当前档位，关闭后使用输入区按钮。`relevant_controls` 保留相关控件的原始标签，`display` 输出应用到角色的标准档位和等级。 [OpenAI Work 和 Codex 说明](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)

发现可稳定识别的 AutomationId 后，可以用 `--effort-id` 和 `--model-id` 追加诊断规则。这两个参数都可重复。设置的 **配置 UIA 控件标识** 接受相同的标识。桌面 Codex 的复合名称规则使用控件角色、输入区位置和名称格式，因此可适应控件的运行时标识变化。

遇到界面变体时，可从终端运行 `scripts/probe_effort_control.py --delay 8`，在倒计时结束前切回 ChatGPT 并将光标放到档位按钮或滑块上。探针只在官方客户端处于前台时检查指针处的交互控件与有限的上级元素，输出可用于补充识别规则的相关元数据。

查询限制在目标窗口的模型选择器、输入区思考滑块和存在相关选项的菜单。档位来源包括按钮标题、RangeValue、Value、SelectionItem、Toggle 和 Chromium ARIA 状态。已确认的选项会订阅选择事件，弹出菜单可短暂加快复查；主窗口可见时，即使展示窗口取得焦点，仍可继续读取。日志只包含相关公开控件元数据。菜单关闭后如果没有当前读数，按状态规则显示历史值或未知。

同一窗口里的焦点和选择通知会触发复查。收到目标主窗口的标题变更通知时，精灵会清空旧档位和过期读数并重新读取选择器。此流程仅利用通知本身。可访问性根节点在每次读取时重新取得，暂时无法访问窗口时会继续低频复查。

## 局部视觉校准

在设置中主动启用视觉匹配，再打开诊断面板。根据按钮坐标设置顶部或底部基准，填入一个完整包含档位按钮的区域。区域宽度 36～220 DIP、高度 14～64 DIP，需在指定边缘以内 180 DIP。点击 **延迟 4 秒取样** 并切回 ChatGPT。用同一个区域分别校准至少两个档位。窗口大小、主题或控件横向位置变化导致匹配失败时可以重新校准，退出应用会释放样本。

采集要求目标位于前台、未最小化，且采样点均落在同一顶层 HWND。模板采用局部归一化对比度和最近/次近距离差过滤结果。控件消失、画面改版或置信度不足时以未知处理，界面可显示该窗口上一次已确认读数。
