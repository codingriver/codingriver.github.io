---
title: "Flow CI 与工程交付：从原任务到可信报告"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# Flow CI 与工程交付：从原任务到可信报告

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
> - [29　背包和商店综合交付](UPilot-shop-practice.md) · 复现并定位业务缺陷
> - **30　Flow CI 与工程交付 · 保留报告和续查原任务（当前篇）**
>
> **阅读建议**　按 **25 → 30** 依次完成。只想验证现有套件时读 **25、27、28**。
>
> [上一篇](UPilot-shop-practice.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

测试流程没有返回结果时，CI 需要明确失败原因。若报告丢失后盲目重提，可能让同一商店订单执行两次。接入 CI 后，每个结论都要关联到原提交和原工作。

## 壹、 选择验证层

| 层 | 负责内容 |
| --- | --- |
| Python 定向 pytest | Server 公开契约、工具注册、任务和通信 |
| Unity EditMode / PlayMode | 组件、框架逻辑与真实逐帧行为 |
| Flow Runner | 选择实际测试项，人工调试与观察 |
| Flow CI | 以完整计划提交 Flow，收集 JUnit、报告与退出码 |
| 构建 | 检查固定目标与实际输出，记录自己的结果身份 |

仓库内部四条 Runner 日常冒烟与 `Tests~/SmokeTests.json` 里的两组各八条 Flow CI 冒烟采用各自的选择集合。UI 常规则由三份派生 Job 执行，runtime-ui 3 条、editor-toolkit 5 条、editor-imgui 2 条。`build_ui_jobs.py --check` 核对派生文件与主 Suite。[冒烟清单](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/SmokeTests.json) · [派生脚本](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Flow/Jobs/build_ui_jobs.py)

## 贰、 保持 Job 与选择一致

编译项目 Step，预检目标工程。拿到选中测试项后的完整原生 FlowPlan v2，放入 `jobSpec.flowPlan`。文件结构是直接的 jobSpec 对象。教学包脚本从 Suite 生成常规行和单独的故障行两个 Job。

```powershell
python -m upilot_mcp.flow_ci --url "http://127.0.0.1:8011/mcp" --project "D:/Lessons/ShopProject" --job "out/shop-regression.job.json" --output "out/receipt-001"
$flowExit = $LASTEXITCODE
```

替换为绑定端点的真实工程。CLI 使用已启动的 Editor 和服务。CI 进程还须能读回该项目的证据文件。

| 退出码 | 含义 |
| --- | --- |
| 0 | 已通过且要求的证据可验证 |
| 1 | 已确认且可归类的失败、取消或超时 |
| 2 | 环境、身份、清理或报告问题导致未验证 |

收集完诊断保留原退出码。查看 `ci-result.json`、原 Operation/Run、Case、Summary 以及报告声明的 JUnit。检查附件是否匹配本次运行。

本次实测中，常规组的 JUnit 为 3 项通过，CLI 返回 **0**。故障组只有 `shop/missing-credit` 一项，报告 `FLOW_ASSERT_OUTPUT_MISMATCH`，CLI 返回 **1**。两轮都写入了原报告，清理与证据均已验证。下载工程中的 `Evidence` 目录附有这两份 JUnit。

## 叁、 续查原观察

公开提交的 CLI 提供 `--resume`，采用原回执和同一 Job，将续查结果写到新目录。它继续观察原任务，沿用原期限。缺失或不一致的 Start 回执返回未验证。交付时记录原业务失败、证据失败及下一次定向验证应选择的测试项。[Flow CI 源码](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/upilotserver~/src/upilot_mcp/flow_ci.py) · [Flow CI 操作说明](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/skills/upilot-flow/references/flow-ci-reports.md)

> **Agent 规则模板**　交付原测试选择、执行身份、清理和报告。保留失败退出码与原回执。续查时比对同一工程、Job 和期限，新提交需要独立任务依据。
