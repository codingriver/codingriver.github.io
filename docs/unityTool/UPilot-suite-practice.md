---
title: "测试套件工程化：从单个 Case 到可复用回归"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# 测试套件工程化：从单个 Case 到可复用回归

<!-- series-nav:start -->

> **UPilot 工程实践 · 第六卷**　**Flow 测试套件与综合工程实战**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 从 UPilot 现有套件读起，在同一商店工程完成编写、UI 回归与 CI。
>
> - [25　Flow Runner 与现有回归](UPilot-runner-practice.md) · 扫描、选择、运行和读报告
> - **26　从 Case 到业务回归套件 · 用数据组织复用和反例（当前篇）**
> - [27　uGUI 与 UI Toolkit 运行时回归](UPilot-runtime-ui-practice.md) · 验证手势和商店结果
> - [28　UI Toolkit 与 IMGUI 编辑器回归](UPilot-editor-ui-practice.md) · 验证窗口输入和保存
> - [29　背包和商店综合交付](UPilot-shop-practice.md) · 复现并定位业务缺陷
> - [30　Flow CI 与工程交付](UPilot-flow-ci.md) · 保留报告和续查原任务
>
> **阅读建议**　按 **25 → 30** 依次完成。只想验证现有套件时读 **25、27、28**。
>
> [上一篇](UPilot-runner-practice.md) · [下一篇](UPilot-runtime-ui-practice.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

把三条销售规则交给同一个 Case，验收人可以只选择库存不足那条，也可以在 CI 中执行常规回归。回归演进的起点是让 Case 真实执行一次业务，让 Suite 数据表达预期。

## 壹、 从仓库套件学习一种结构

| 现有来源 | 可借鉴的做法 |
| --- | --- |
| `NativeSmoke` | 原生 YAML、输入输出与类型断言 |
| `prepare-acceptance` | 冷启动、已有环境、复用步骤组和重载 |
| `control-flow-limits`、`method-wait-regression` | 循环边界、方法返回和等待 |
| `native-test-bridge` | Flow 交给 Unity 原生 Runner 的边界 |
| `prefab-guard`、`scene-asset-regression` | 计划失效、保存与依赖读回 |
| `scoped-tracer`、`round-timing` | 临时探针的所有权与重复测量 |
| `suite-finally-policy`、`Grouping` | 套件收尾、选择与分组。部分分组夹具只验证身份和筛选 |

工作区、子窗口和临时资产遵循 Fixture 的所有权。现有套件的专用 Step 与素材需要共享测试包。教学商店套件可以导入自己的实验工程。

## 贰、 新建商店回归

将 `shop-regression.flow.json` 放在扫描根。先验证第一行，再查看其余行的输入。

| 测试项 | 业务输入 | 回读预期 |
| --- | --- | --- |
| `shop/normal` | 库存 10，卖 3 个，每个 4 金币 | 库存 7、金币 112、一条回执 |
| `shop/low-stock` | 库存 2，卖 3 个 | 拒绝、库存 2、金币 100、零回执 |
| `shop/duplicate` | 使用相同订单重复提交 | 回执仍是一条，库存 7、金币 112 |
| `shop/missing-credit` | 打开实验故障，省略金币变更 | 应由金币断言捕获，单独运行 |

实际值从 `shop/read` 的输出绑定，预期值来自测试项输入。新增参数行可以复用 Case 的动作。变化只涉及流程时用 StepGroup，需要额外业务能力时再实现新 Step。第 20 篇包含两个 Step 的实现。

## 叁、 用故障行检验回归

正常行通过后选故障行，确认失败发生在 `shop/assert-coins`，检查实际值和预期。如果要把这种行为作为预期失败进行回归，另设负向夹具，声明完整的 `expectedErrorCodes` 并验证资源释放和报告。Runner 保留原始失败供排查。

> **Agent 规则模板**　同一 Case 的正常与边界输入使用独立测试项。每条预期由产品规则推导。失败先读断言和实际值，再决定调整实现或测试数据。
