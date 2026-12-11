# 官方接口与兼容性

核查日期 2026-12-01。

OpenAI 的 Plugins / MCP Apps 把工具界面嵌入对话旁的隔离容器。公开的桥接面没有 Windows 客户端模型选择、思考档位订阅和系统原生悬浮窗能力。Responses API 的 `reasoning.effort` 属于单次 API 请求参数。项目因此采用 Windows 可访问性和窗口 API。[OpenAI 插件界面文档](https://developers.openai.com/plugins/build/chatgpt-ui) · [OpenAI API 推理指南](https://developers.openai.com/api/docs/guides/reasoning)

OpenAI 目前记录了支持 Chat、Work、Codex 的新桌面版，同时保留 ChatGPT Classic。模型和档位说明中写明不同平台和账户会收到不同控件。发布说明里的标签只作为视觉映射候选。[新版桌面迁移说明](https://help.openai.com/en/articles/20001276-moving-to-the-new-chatgpt-desktop-app) · [Classic Windows 版文档](https://help.openai.com/en/articles/9982051-using-the-chatgpt-windows-app) · [ChatGPT 发布说明](https://help.openai.com/en/articles/6825453-chatgpt-release-notes)

官方 Chat 文档描述了由档位标题和思考滑块组成的新版选择器。0.2.0 支持该布局对应的 Windows 可访问性模式、旧版独立档位菜单以及模型与档位放在同一个弹出菜单的布局。原生 Windows 测试覆盖了这些控件组合，对真实客户端的兼容性仍需用户切换档位验证。[GPT-6 和其他 ChatGPT 模型](https://help.openai.com/en/articles/20001354-gpt-6-and-other-models-in-chatgpt)

用户提供的桌面截图显示 **选择推理强度** 浮层。0.3.0 增加针对该布局的标题、模型和滑块关联识别。Work/Codex 的 `Max` 和 `Ultra` 可能由账户或设置隐藏，识别优先使用公开的档位标签，避免将滑块端点等同于固定档位。[ChatGPT Work 和 Codex](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)

0.3.1 在真实桌面 Codex 窗口确认输入区按钮关闭浮层后暴露的无障碍名称为 `GPT-6.2 Sol Ultra`，增加该格式的模型和档位解析。实机识别到 `Ultra`，连续变更覆盖由使用相同名称格式的原生测试窗口提供。

0.3.2 根据用户截图及官方可用推理档位列表修正 Work/Codex 的角色映射。`Max` 位于 `Ultra` 前一档，分别对应 Lv.5 和 Lv.6。客户端可按模型或设置隐藏档位，角色映射按已识别的档位保留固定等级。 [OpenAI Work 和 Codex 说明](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)

| 环境 | 核查结果 |
|---|---|
| Windows 10 22H2 x64 | 已构建并运行测试套件 |
| 新版 ChatGPT，`OpenAI.Codex_2p2nqsd0c76g0`，26.1117.4957.0 | 已实测包家族、OpenAI 签名、`ChatGPT.exe` 和 `Chrome_WidgetWin_1`，识别到最小化及可见的最大化主窗口。主窗口接受 UIA 结构订阅，尚无已确认的 Chat 档位 |
| ChatGPT Classic | 已提供包家族候选和快捷窗口识别，当前环境未安装验证 |
| Windows 11 / ARM64 | 待独立实测；可使用目标架构的 Python 与 Qt 重新构建 |
| 多屏或混合 DPI | 负坐标工作区与不同 DPI 区域换算已有测试；实体多显示器切换待验证 |

界面角色分类依据原生样式、所有者和尺寸。同一顶层窗口内部的 Chat、Work、Codex 和内嵌设置页可能无法单凭 Win32 元数据区分。只有命中专用 UIA 规则后，才能确认选择的思考档位。可通过 `scripts/detect_chatgpt_windows.py` 核对目标并在设置中手动固定窗口。
