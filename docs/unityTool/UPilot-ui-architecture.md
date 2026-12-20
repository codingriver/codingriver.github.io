---
title: "Unity UI 自动化架构：控件定位、输入与焦点"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# Unity UI 自动化架构：控件定位、输入与焦点

<!-- series-nav:start -->

> **UPilot 工程实践 · 第二卷**　**Unity 工程自动化能力**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 按日常开发任务选择编辑器能力，理解写入、回读和输入的边界。
>
> - [06　工程分析与编辑](UPilot-project-analysis.md) · 从工程清单定位依赖
> - [07　Unity AI 编程与验证](UPilot-ai-programming.md) · 关联编译与测试结果
> - [08　动态执行与工程调试](UPilot-dynamic-execution.md) · 选择反射或临时诊断
> - [09　UGUI 布局与 Prefab 编辑](UPilot-ugui-layout.md) · 核对预览、保存和回读
> - **10　Unity UI 自动化架构 · 匹配控件、驱动与焦点（当前篇）**
>
> **阅读建议**　工程巡检读 **06**，代码交付读 **07**，动态调试看 **08**，UI 工程读 **09 → 10**。
>
> [上一篇](UPilot-ugui-layout.md) · [下一篇](UPilot-ui-tracer.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

按钮能被查询到、能接收指针、能触发业务结果，是三个可分别验证的状态。选驱动前先确定测试要覆盖其中哪一层。

## 壹、 按界面与接收者选驱动

| 界面 | 定位 | 需要检查的条件 |
| --- | --- | --- |
| uGUI Runtime | 场景与精确对象层级 | 有效 Canvas、EventSystem、射线命中、Display 0 |
| TMP Runtime | 精确输入对象 | 对应适配器、字体与可交互状态 |
| UI Toolkit Runtime | UIDocument 和唯一元素名 | 活动 Panel 与控件连接，区分屏幕和 RenderTexture |
| UI Toolkit Editor | 精确 EditorWindow 与选择器 | 元素生命周期、事件宿主、必要的测试 Provider |
| IMGUI Editor | 窗口和控件匹配条件 | 当前 GUI 布局、输入与回读所在的帧 |

外部窗口焦点、Unity 视图焦点、控件接收焦点构成三个检查点。根据当前 Step 目录的 `metadata.focus` 决定需要哪几层。视觉标记可以辅助观察位置，结果仍应该由接收者给出。

## 贰、 选输入策略时写清覆盖

公开源码的 Runtime UI 支持 `keyboard`、`focus_set`、`set`。文本替换和追加是另外的模式。逐键过滤需要组件键事件，普通表单可以整串写入再独立回读。Runtime 组件事件无法给出桌面输入法覆盖。对延迟提交的 TextField，分别检查编辑文本与已提交值。[运行时 UI 契约](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/skills/upilot-flow/references/flow-runtime-ui.md)

| 验证目标 | 状态或动作 |
| --- | --- |
| 确认出现和可交互 | `wait`、`assert` |
| 填写和使用 | `input`、`click` |
| 双击、拖拽、长按 | `double_click`、`drag`、`long_press` |
| 滚轮和滑动路径 | `scroll`、`swipe` |
| 把目标放到视口内 | `scroll_to` 后验证视口和目标可用性 |

完整手势范围取决于当前后端。TMP 适配器主要提供点击、输入和受支持的状态观察。uGUI 与 UI Toolkit 的拖放和滚动限制可对照各自的公开测试套件。[UI 能力覆盖表](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/UI-Automation-Coverage.md)

## 叁、 遮挡和错误接收者

测试故意把遮挡层放在商品按钮之前。先观察按钮存在和可见，再尝试原定点击。失败动作可记录 `checkpointJson.clickFailure`。比较 `admission` 与 `latest` 的帧、坐标、阶段和命中。`noHit` 和 `occluded` 分别表示无命中与被其他对象遮挡。点击派发之后用库存、交易记录或独立 UI 状态判断业务效果。第 27 篇直接拆解两个运行时套件的同一组动作。[点击证据源码](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Core/RuntimeUiClickEvidence.cs)

> **Agent 规则模板**　先从正式目录匹配已编译的驱动、目标和焦点需求。报告控件状态、实际接收者与业务断言。部分派发或结果未知时保留当前动作证据。
