---
title: "Unity UI 工程自动化：UGUI 布局与 Prefab 编辑"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# Unity UI 工程自动化：UGUI 布局与 Prefab 编辑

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
> - **09　UGUI 布局与 Prefab 编辑 · 核对预览、保存和回读（当前篇）**
> - [10　Unity UI 自动化架构](UPilot-ui-architecture.md) · 匹配控件、驱动与焦点
>
> **阅读建议**　工程巡检读 **06**，代码交付读 **07**，动态调试看 **08**，UI 工程读 **09 → 10**。
>
> [上一篇](UPilot-dynamic-execution.md) · [下一篇](UPilot-ui-architecture.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

同样是把三张商品卡排开，可以让中心等距，也可以让边缘间距相同。等宽卡片上的两种结果相同，窄卡片和宽卡片混排时就会不同。自动化布局从可检查的坐标与目标定义开始。

## 壹、 定义参考空间

UGUI Layout 是可选的 Editor 工作台。先查 `unity_ugui_catalog`，核对插件开关及 UGUI 或 TMP 依赖。用 `unity_ugui_inspect` 确认 RectTransform 的父级、四个角和布局驱动。对齐前说明参考容器，拉伸锚点、Pivot 和投影后尺寸对结果各有影响。

假设三张卡片宽度是 100、180、120，总跨度为 460。留给两个空隙的宽度是 60，每个 30。以左缘为零，三张卡片左边依次是 0、130、340，中心则是 50、220、400。将预览的投影边缘和这些值比较，并确认父容器的局部坐标。

## 贰、 冻结计划后验证结果

1. 以明确的目标 ID 和操作参数调用 `unity_ugui_preview`。对照变更和警告。
2. 使用原计划 ID、令牌、固定请求 ID 和当前服务身份应用一次。目标或文档发生变化时重新检查当前事实。
3. 回读实际的矩形和 Prefab 文档状态。Undo 只覆盖其登记的编辑器对象变更，文件保存和 PNG 输出有各自的验证语义。

Prefab Stage 的 Auto Save 会影响编辑结果。可按 `editOnly` 要求禁止隐式保存，或按 `respectStage` 接受当前 Auto Save 行为。关闭或重新加载有未保存工作时，先明确保存、丢弃或取消。PlayMode 变化有独立基线、捕获和回写计划，退出 PlayMode 不触发回写。

## 叁、 把布局用例纳入 Flow

公开源码中的 `upilot.ugui.resolve_targets` 在稳定 EditMode 中按一个场景标识与精确层级列表解析目标。结果 `/targetIds` 按请求的顺序发布。把它绑定到预览，接下来的 Apply 使用本次预览的输出，最后用 `upilot.ugui.assert_rect` 读回矩形。运行前用编译目录确认解析 Step 与可用插件，参照 UGUI 套件中的布局、重名和缺失三个用例。[目标解析 Step](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Optional/UGUILayout.Flow/UGUILayoutResolveTargetsStep.cs) · [UGUI 套件](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Flow/Suites/UGUI/UGUI.flow.json)

```text
场景身份与精确层级 → 目标 ID → 预览 → 提交 → 矩形断言与截图证据
```

若目标被替换或同名路径有歧义，报告原选择的诊断并保留零写入预期。下次运行会重新解析该项目的对象，避免复用上次 PlayMode 产生的 ID。

> **Agent 规则模板**　说明参考空间、目标位置和持久化策略。先读对象再预览，核对原计划后一次提交。回读实际值并分别报告 Undo、文档保存和截图证据。
