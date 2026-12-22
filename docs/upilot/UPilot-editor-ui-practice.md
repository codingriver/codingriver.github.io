---
title: "编辑器自动化实战：UI Toolkit 与 IMGUI 工具回归"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# 编辑器自动化实战：UI Toolkit 与 IMGUI 工具回归

<!-- series-nav:start -->

> **UPilot 工程实践 · 第六卷**　**Flow 测试套件与综合工程实战**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 从 UPilot 现有套件读起，在同一商店工程完成编写、UI 回归与 CI。
>
> - [25　Flow Runner 与现有回归](UPilot-runner-practice.md) · 扫描、选择、运行和读报告
> - [26　从 Case 到业务回归套件](UPilot-suite-practice.md) · 用数据组织复用和反例
> - [27　uGUI 与 UI Toolkit 运行时回归](UPilot-runtime-ui-practice.md) · 验证手势和商店结果
> - **28　UI Toolkit 与 IMGUI 编辑器回归 · 验证窗口输入和保存（当前篇）**
> - [29　背包和商店综合交付](UPilot-shop-practice.md) · 复现并定位业务缺陷
> - [30　Flow CI 与工程交付](UPilot-flow-ci.md) · 保留报告和续查原任务
>
> **阅读建议**　按 **25 → 30** 依次完成。只想验证现有套件时读 **25、27、28**。
>
> [上一篇](UPilot-runtime-ui-practice.md) · [下一篇](UPilot-shop-practice.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

编辑器表单的保存结果涉及控件事件、前台焦点和业务逻辑。UPilot 的两个编辑器套件提供了可以逐层查证的例子。

## 壹、 查现有套件的输入路径

| 套件 | 常规用例 | 专项用例 |
| --- | --- | --- |
| UIToolkit Editor | 表单、字段、指针、跨窗口、截图 | 官方菜单、组合输入、显式焦点、失败截图 |
| IMGUI Editor | 通用保存、原生表单 | 指针滚动、焦点键盘 |

从共享测试包的两个 Editor 套件中选择一项。完整 UITK 编辑器验收使用 Unity 6000.3、UI Test Framework 6.3 和 Input System 1.19。公开高级菜单 Sample 另有 6.4 宿主要求。强焦点用例使用可见的独立实验桌面。[UIToolkit Editor 套件](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Flow/Suites/UIToolkit/UIToolkit-Editor.flow.json) · [IMGUI Editor 套件](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Flow/Suites/IMGUI/IMGUI-Editor.flow.json) · [覆盖表](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/UI-Automation-Coverage.md)

本次在 Unity 6000.3.30f1 定向运行两个套件各自的 `form/default`。UITK 用时约 15.1 秒，IMGUI 用时约 22.0 秒。两轮业务通过，清理和证据已核验。

## 贰、 区分赋值、事件和保存

在教学工程打开 **UPilot Lessons → Open Shop**。UITK 控件名为 `order`、`quantity`、`sell`、`receipt`。IMGUI 对照窗口打开 **Open IMGUI Shop**，用窗口和 `shop-order` 或 `shop-quantity` 选择原接收者。两个窗口都显示库存、金币和订单条数。订单 `T7`、3 件操作两次，结果应保持为 7、112、1。测试逐键输入时，另查键事件与焦点；只验证表单提交时可用直接赋值路径。

做一次受控错例。使用新的订单，件数超过库存，读回 `Insufficient stock`。若需要截图，用 EditorWindow 实例与域身份采集，从原证据路径核对宽高和像素来源。收尾时检查本次创建的窗口与测试项清理。

## 叁、 回到官方报告

查看 IMGUI 原生表单的下拉、Generate 与 Reset 三类回读。它们共同验证选项与生成结果。键盘专项另有显式聚焦与快捷键回执。UITK 的失败截图专项同时检查业务断言错误、原 Step 和附件。按环境把基础表单回归和官方驱动专项放入各自的计划。

> **Agent 规则模板**　按需求选择窗口、驱动和焦点层级。为保存结果增加独立断言，失败附上同一运行的窗口证据。资源释放按原测试项验证。
