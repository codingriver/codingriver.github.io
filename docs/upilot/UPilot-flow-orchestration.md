---
title: "Flow 自动化编排：用例、套件与执行生命周期"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# Flow 自动化编排：用例、套件与执行生命周期

<!-- series-nav:start -->

> **UPilot 工程实践 · 第四卷**　**Flow 自动化测试框架设计**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 从来源与目录走到唯一执行器，理解用例、测试项、预算和清理。
>
> - [17　Flow 入门与 YAML 示例](UPilot-flow-automation.md) · 导入并验证来源
> - [18　Flow 编译器与执行器](UPilot-flow-internals.md) · 跟踪计划和运行身份
> - **19　Flow 编排和测试模型 · 组织 Case 与 Suite（当前篇）**
>
> **阅读建议**　先跑通 **17**，需要读内部执行转 **18**，编写套件前读 **19**。
>
> [上一篇](UPilot-flow-internals.md) · [下一篇](UPilot-custom-step.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

同一条商店交易逻辑需要验证库存充足、库存不足和重复订单。把每条输入复制成一份计划，后续修改一次断言会重复维护。Suite 可以让一个 Case 用不同的输入运行，同时给每一行自己的身份和报告。

## 壹、 明确每个结构的职责

| 结构 | 职责 | 商店例子 |
| --- | --- | --- |
| Step | 已注册动作、观察或断言 | 出售、读回执、比对金币 |
| StepGroup | 复用步骤树与绑定 | 准备与回读同一组字段 |
| Case | 共享定义、输入、Normal、Finally | 验证一次出售的独立结果 |
| Suite 测试项 | `selectionId`、`caseId` 和输入 | 余额和库存不同的三行 |
| Fixture | 宿主窗口、临时场景及测试资源 | 创建实验窗口并在结束时释放 |
| Prepare | 从获准的准备入口选择路径 | 区分冷窗口和已就绪窗口 |
| FlowPlan / FlowRun | 完整计划和一次实际执行 | 冻结输入后提交和保留运行回执 |

参数从 Case 输入、字面量或上游输出绑定到 Step。已经冻结的 Step 参数在同一 occurrence 内稳定。Case 共享状态按本次激活隔离，输出只在成功和清理核验后可绑定。原生 JSON、原生 YAML 与 C# 计划源都进入同一个编译和执行模型。简洁动作 YAML 有自己的导入入口。

## 贰、 选择运行的行和分支

```json
{
  "group": "商店回归",
  "items": [
    {"selectionId": "shop/normal", "caseId": "shop/sale", "inputs": {}},
    {"selectionId": "shop/low-stock", "caseId": "shop/sale", "inputs": {"stock": 2}}
  ]
}
```

这是对象形式的 `suite` 内容。默认值可放到 Case，场景特有输入放各行。Case 视图运行定义时使用默认参数，Suite 视图才保留行绑定。测试环境已经就绪时，Prepare 允许在当前运行选择准备入口；构建计划本身保持纯粹。

为确有多状态的行为写有界 If 或循环，给重复动作和动态输出独立节点身份。需要跨项复用 Fixture 时，提前演练失败后的隔离。默认每个已启动项有自己的 Finally，只有明确的套件策略与资源释放安排才能跳过中间项的业务 Finally。

## 叁、 用反例验证测试本身

余额不足是业务预期，测试应断言拒绝且余额不变。程序漏加金币是故障注入，判定应在金币断言处失败。仓库内部有专门校验错误集合的预期失败项。使用它时核对 `expectedErrorCodes` 匹配的完整错误集合、原始失败、清理与报告。阅读第 26 篇可实际编写这组测试。

> **Agent 规则模板**　先核对 Case 和选中的测试项。将预期写入独立输入，作用范围留在相应 Step。每个 Fixture 说明拥有者和释放路径。交付逐项报告执行、跳过、清理和附件。
