---
title: "游戏 UI 自动化实战：uGUI 与 UI Toolkit 运行时回归"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# 游戏 UI 自动化实战：uGUI 与 UI Toolkit 运行时回归

<!-- series-nav:start -->

> **UPilot 工程实践 · 第六卷**　**Flow 测试套件与综合工程实战**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series)
>
> 从 UPilot 现有套件读起，在同一商店工程完成编写、UI 回归与 CI。
>
> - [25　Flow Runner 与现有回归](UPilot-runner-practice.md) · 扫描、选择、运行和读报告
> - [26　从 Case 到业务回归套件](UPilot-suite-practice.md) · 用数据组织复用和反例
> - **27　uGUI 与 UI Toolkit 运行时回归 · 验证手势和商店结果（当前篇）**
> - [28　UI Toolkit 与 IMGUI 编辑器回归](UPilot-editor-ui-practice.md) · 验证窗口输入和保存
> - [29　背包和商店综合交付](UPilot-shop-practice.md) · 复现并定位业务缺陷
> - [30　Flow CI 与工程交付](UPilot-flow-ci.md) · 保留报告和续查原任务
>
> **阅读建议**　按 **25 → 30** 依次完成。只想验证现有套件时读 **25、27、28**。
>
> [上一篇](UPilot-suite-practice.md) · [下一篇](UPilot-editor-ui-practice.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

商品列表定位到第 30 行，用户还可能点不到它。两个运行时主 Case 适合并排阅读，观察自动化怎样确认可见、命中和购买结果。

## 壹、 当前套件覆盖

| 套件 | 常规/全量 | 对应源码 |
| --- | ---: | --- |
| UGUI | 2 / 6 | `Suites/UGUI/UGUI.flow.json`。布局歧义、缺失、TMP 和无效果点击可专项验证 |
| UIToolkit Runtime | 1 / 3 | `Suites/UIToolkit/UIToolkit-Runtime.flow.json`。另有 RenderTexture 和无效果点击 |
| UIToolkit Editor | 5 / 9 | 窗口表单、字段、指针、跨窗、截图等 |
| IMGUI Editor | 2 / 4 | 保存、原生表单和按需指针、键盘 |

两个运行时主 Case 各有 15 个页签。每个 Case 一次进入 PlayMode，按步骤切页并确认独立接收者。共有 states、click、input、fast-input、focus、values、drag、swipe、wheel、horizontal、position、viewport、hold、double、checkout。某一页硬失败时，后面的页保留为未执行。

本次在 Unity 6000.3.30f1 分别运行了 `ugui/runtime/default` 和 `uitoolkit/runtime/default`。原 Operation 为成功，用时约 116.6 秒和 105.7 秒，清理和证据均已核验。这组数据来自单选两个主 Case。

## 贰、 拆开 checkout 的验证过程

```mermaid
flowchart LR
    A["点击 checkout 页签"] --> B["确认页面状态"]
    B --> C["定位 Goods30"]
    C --> D["命中并点击"]
    D --> E["读购买状态"]
    E --> F["拖入装备槽"]
    F --> G["回读 equipped 与一次投放"]
```

打开两个后端的 `checkout.stepgroup.json`。uGUI 到具体控件的层级，UITK 到 UIDocument 再到元素名。两端均在步骤执行后读实际接收端。`scroll_to` 负责将商品移到视口，手势覆盖看 `swipe` 或 `wheel` 页。无效果点击反例核对保存次数为零、另一个按钮收到一次事件、原值仍在，再用 `RUNTIME_UI_ASSERT_FAILED` 验证断言能抓出问题。

## 叁、 把同样的验证移到教学商店

在共享测试工程运行现成的 15 页路径时，先确认后端、依赖和可见的 Game 视图。教学包另提供自己的商店列表。打开 **UPilot Lessons** 菜单创建 uGUI 和 UITK 场景，再从 Flow Runner 选择 `shop-runtime.flow.json` 下的相应测试项。该例复用同一商店模型，在每次进入 PlayMode 时重新准备订单和列表。

1. 等列表和目标出现，用当前后端支持的策略让第 30 行进入视口。
2. 读取 `interactable`，以原目标派发点击。
3. 用结果控件回读库存、金币和交易数，再以独立业务断言验证。
4. 在回执已出现时取得 Game View 截图。执行原用例的 Finally，回到 EditMode 后检查运行报告。教学场景保留在编辑器中，便于查看。

![uGUI 与 UI Toolkit 的同一次教学场景回归，各自显示 Goods30 和成交后的库存与余额](image/UPilot-runtime-ui-practice/runtime-backends.png)

教学包的两项回归在同一轮中通过，用时约 24.5 秒。每项先定位至 `Goods30`，再按实际接收器分发点击并回读库存 7、金币 112、回执 1。上图裁去了 Game View 两侧的留黑，来自计划内 `upilot.fast_capture` 的两份原始 PNG。

首次开发时，uGUI 列表上的普通存在检查超时。原报告显示已定位对象，观察值仍为 `exists=false`。教学列表当时只有 ScrollRect，普通观察还需要可绑定的图形或 Selectable。给列表补齐它本来需要的背景图形后，保持同样的等待预算重跑，定位、成交和截图全部通过。

> **Agent 规则模板**　UI 用例先确认运行模式、后端和准确接收者。动作后用独立状态验收，报告覆盖过的输入机制、已执行页、未执行页和清理状态。
