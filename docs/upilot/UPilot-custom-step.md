---
title: "自定义 Flow Step：把业务契约接入执行器"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# 自定义 Flow Step：把业务契约接入执行器

<!-- series-nav:start -->

> **UPilot 工程实践 · 第五卷**　**框架扩展与二次开发**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 在项目中实现 Step、Provider 和资源动作，再沿双端源码实现命名工具与插件。
>
> - **20　自定义 Flow Step · 声明参数与业务证据（当前篇）**
> - [21　MonoHook 与 Tracer Provider](UPilot-monohook.md) · 验证追踪前后语义
> - [22　扩展 AssetProbe](UPilot-assetprobe-extension.md) · 注册项目的资源操作
> - [23　开发 Unity MCP 工具](UPilot-custom-mcp-tool.md) · 贯通注册与 Unity 执行
> - [24　插件架构与生命周期](UPilot-plugin-architecture.md) · 隔离依赖和清理资源
>
> **阅读建议**　项目扩展从 **20 → 22** 开始。Python 与 Unity 双端工具在 **23**，可选插件集成在 **24**。
>
> [上一篇](UPilot-flow-orchestration.md) · [下一篇](UPilot-monohook.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

商店已经有可点击的按钮，内置 Step 可以完成定位和点击。要测试金币是否到账，需要把项目真实的余额和回执接进计划。新增 Step 前先浏览编译目录，判断哪些动作已有可复用入口。

## 壹、 实现两个项目 Step

教学工程定义 `example.shop.sell` 与 `example.shop.read_receipt`。一个调用商店业务接口，另一个从本 Case 已产生的回执状态发布可断言字段。两个 C# 类位于 Editor 程序集中，以 `[FlowStep]` 标记，引用 `UPilot.Flow.Contracts` 和 `UPilot.Flow.Editor`。

| 入口 | 输入 | 输出 |
| --- | --- | --- |
| `example.shop.sell` | 订单、件数、初始库存及实验开关 | 本次交易是否被接受 |
| `example.shop.read_receipt` | 本 Case 的已写状态 | 库存、金币、回执数和应收金额 |

真实项目可把业务服务结果保存在项目拥有的资源里，再通过单独观测动作读取。教学例将该状态限定在 Case，两个不同输入行互相隔离。单元测试会另外验证业务模型的订单重复和库存下限。

## 贰、 声明与执行的边界

```csharp
protected override FlowArgumentSchema Outputs => new FlowArgumentSchema()
    .Integer("stock").Integer("coins").Integer("count").Integer("revenue");
```

参数在 Validate 阶段只做纯检查，`Begin` 读取 `context.Arguments` 的冻结值，再调用已批准的逻辑。绑定可能在运行中产出，框架会在消费者动作前校验有效参数。收尾约束与业务结果由原执行器接收，避免从测试脚本单独调用回调。使用普通 `FlowObjectStepBase` 的示例在活动 Step 重载时不宣称能恢复业务资源。

## 叁、 编译、查看目录、做一次负对照

将教学包的 `Assets/UPilotLessons` 放入已安装 UPilot 的实验工程。等 Unity 编译完成后，用 `unity_automation_tests_catalog` 找两个 Step ID 和参数 schema。校验测试套件，先选 `shop/normal`，再选 `shop/low-stock`。最后运行单独的 `shop/missing-credit`，检查哪个字段先失败。将件数改为 0 并只校验，可对照参数拒绝与执行断言这两类结果。

> **Agent 规则模板**　复用已注册 Step。需要新 Step 时声明稳定 ID、参数、模式和输出。校验保持纯粹，业务状态归原 Case，实际运行后核对输出及收尾。
