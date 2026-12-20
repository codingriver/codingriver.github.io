---
title: "从需求到交付：用 UPilot 验收背包与商店"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# 从需求到交付：用 UPilot 验收背包与商店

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
> - [28　UI Toolkit 与 IMGUI 编辑器回归](UPilot-editor-ui-practice.md) · 验证窗口输入和保存
> - **29　背包和商店综合交付 · 复现并定位业务缺陷（当前篇）**
> - [30　Flow CI 与工程交付](UPilot-flow-ci.md) · 保留报告和续查原任务
>
> **阅读建议**　按 **25 → 30** 依次完成。只想验证现有套件时读 **25、27、28**。
>
> [上一篇](UPilot-editor-ui-practice.md) · [下一篇](UPilot-flow-ci.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

项目要求一次出售 3 件物品，库存扣 3，按每件 4 金币入账，重复订单只认一次。验收需要回到真实状态、UI 和报告各核对一遍。这与《AI Agent 工程实践》的商店规则相同。教学工程提供可以操作的窗口，以及单独的业务模型。

## 壹、 先写预期

| 场景 | 可独立核对的预期 |
| --- | --- |
| 初始库存 10、金币 100，出售 3 件 | 剩余 7、金币 112、合计一条回执 |
| 初始库存 2，出售 3 件 | 业务拒绝并保留原余额 |
| 使用同一订单重复操作 | 原订单只有一条，余额只变化一次 |
| 有回执，金币未入账 | 回读得到 100，金币断言应失败 |
| UI 点到遮挡层 | 保留实际命中，核对业务没有变更 |

打开教学窗口，在确定的需求边界里执行代码修改。批次编译关联脚本，原生测试验证模型，Flow 对已编译的动作与输入运行定向验证，最后用 UI 和截图核对体验。

## 贰、 实际操作再故意破坏规则

1. 导入教学工程并运行 `ShopLedgerTests`。选择此夹具。
2. 跑 `shop/normal`、`shop/low-stock`、`shop/duplicate`，比较三个原 Case 的余额和回执。
3. 在教学窗口操作订单 T7，阅读界面，按第二次 Sell 时核对重复交易的显示。必要时对同一方法做局部调用追踪。业务方法进入次数和有效交易数是两个指标。
4. 单选 `shop/missing-credit`，保留失败报告。修复实际缺陷后复测直接回归。资源丢失时用第 14 篇的审计方法，关闭窗口后仍持有纹理时用第 15 篇的引用链。

![商店成交前后，库存从 10 变为 7、金币从 100 变为 112，生成一条回执](image/UPilot-shop-practice/shop-sale.gif)

[观看成交对照视频](image/UPilot-shop-practice/shop-sale.mp4)。两幅图由 UPilot Fast Capture 采集。点击通过窗口实例及 `sell` 元素匹配，成交结论来自截图中的回读与独立模型验证。视频为实拍画面的前后对照。

2026-12-18 的 Unity 6000.3.30f1 实验中，教学程序集编译已核验，三项 EditMode 原生测试通过，三条常规 Flow 回归都通过。故障行在金币断言失败，实际为 100，预期为 112。

## 叁、 把证据带入交付

```mermaid
flowchart LR
    A["需求与范围"] --> B["批次编译"]
    B --> C["原生逻辑测试"]
    C --> D["Flow 业务回归"]
    D --> E["UI 与截图"]
    E --> F["交付证据与 TODO"]
```

若发现与本次出售功能无关的缺陷，比如关闭窗口时图标仍被持有，记录触发条件、证据和后续处理范围。对本次需求中已明确的错误完成修复和验证。新的产品决策关联到需求条目，便于后续回查。

> **Agent 规则模板**　依据已确认的需求写实现和独立断言。将脚本编译、原生测试、Flow 与画面证据落到同一次变更。超出当前方案的问题记入 TODO，继续完成已明确的交付。
