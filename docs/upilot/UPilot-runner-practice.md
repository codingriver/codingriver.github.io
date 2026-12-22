---
title: "Flow Runner 实战：运行并读懂 UPilot 现有测试套件"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# Flow Runner 实战：运行并读懂 UPilot 现有测试套件

<!-- series-nav:start -->

> **UPilot 工程实践 · 第六卷**　**Flow 测试套件与综合工程实战**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 从 UPilot 现有套件读起，在同一商店工程完成编写、UI 回归与 CI。
>
> - **25　Flow Runner 与现有回归 · 扫描、选择、运行和读报告（当前篇）**
> - [26　从 Case 到业务回归套件](UPilot-suite-practice.md) · 用数据组织复用和反例
> - [27　uGUI 与 UI Toolkit 运行时回归](UPilot-runtime-ui-practice.md) · 验证手势和商店结果
> - [28　UI Toolkit 与 IMGUI 编辑器回归](UPilot-editor-ui-practice.md) · 验证窗口输入和保存
> - [29　背包和商店综合交付](UPilot-shop-practice.md) · 复现并定位业务缺陷
> - [30　Flow CI 与工程交付](UPilot-flow-ci.md) · 保留报告和续查原任务
>
> **阅读建议**　按 **25 → 30** 依次完成。只想验证现有套件时读 **25、27、28**。
>
> [上一篇](UPilot-plugin-architecture.md) · [下一篇](UPilot-suite-practice.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

Flow Runner 的来源、Case 和测试项各有用途。一个文件可以声明多个 Case，一个 Case 又可以在 Suite 中被多行输入引用。统计覆盖能力前，先从共享测试包的真实目录核对。

## 壹、 找到测试来源

| 基线统计 | 计划文件 | Case 定义 | 测试项 |
| --- | ---: | ---: | ---: |
| `Tests/Flow/Cases` 的 JSON/YAML | 51 | 123 | 134 |
| `Tests/Flow/Suites` 的 JSON/YAML | 18 | 56 | 58 |
| 共计 | 69 | 179 | 192 |

公开提交 `3a948379` 还有 38 份 StepGroup、16 份 Job 和 3 个 C# 来源声明。此表来自静态文件。实际 Runner 根据目录、类型、编译环境、依赖与筛选显示来源。原生 NUnit 和 Python 回归另行发现。[Flow 测试入口](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/UPILOT_FLOW_TEST.md) · [测试源码](https://github.com/codingriver/upilot/tree/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Flow)

在 UPilot 仓库测试工程中，打开 **UPilot → Flow Runner**，根目录选择 `Packages/io.github.codingriver.upilot.tests/Tests/Flow`。普通安装可改选教学工程的 `Assets/UPilotLessons/Flow`。新增、移动或删除文件后点 **扫描用例**，已知源原地修改后用 **刷新**。在 Case 和 Suite 视图中核对测试项、来源与组。

![Flow Runner 的现有套件树，左侧为测试项与分组，右侧为用例详情](image/UPilot-runner-practice/runner.png)

## 贰、 运行最小冒烟

| 测试项 | 观察内容 |
| --- | --- |
| `scene-loaded/default` | 共享测试场景加载与实际 SceneAsset |
| `case_inputs` | 参数进入生产动作及独立输出断言 |
| `file_workspace` | StepGroup、Prepare、文件回读和原工作区释放 |
| `console_query` | 本 Case 的日志标记，命中和零匹配 |

`scene-loaded/default` 位于 `Cases/Core/framework-smoke.flow.json`，其余三项位于 `Suites/NativeSmoke.flow.yaml`。选择“冒烟”，仅执行高亮测试项。MCP 可用 `unity_flow_validate` 按 `selectionIds` 只校验选中的行。返回 `started=false` 表示尚未运行。需要执行时提交已校验的完整计划，保存 Operation 和 Run 身份。

2026-12-18 在 Unity 6000.3.30f1 定向提交了 `case_inputs`、`file_workspace` 和 `console_query`，用时约 **5.5 秒**。该轮业务结果成功、清理 Verified、报告 Written。场景项完成了来源校验。截图中的 Runner 扫描数与表里的静态文件计数来自不同范围。

## 叁、 跟踪原测试项

暂停是调度状态，当前 Action 可以继续收尾。等原 Run 出现已提交的 Paused 边界再单步。单步命令只允许一个 Action occurrence，原期限继续推进。结束后从测试项定位 Case、执行节点、首个失败断言、Finally、Cleanup 和报告。

> **Agent 规则模板**　核对扫描目录和来源类型，记录选择的测试项 ID。按请求校验或执行，保留原任务。报告执行、通过、失败、跳过、清理与证据。
