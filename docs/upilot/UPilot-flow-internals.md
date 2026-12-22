---
title: "UPilot Flow 源码解析：一份 YAML 如何变成可执行的自动化测试"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - 自动化测试
  - YAML
---

# UPilot Flow 源码解析：一份 YAML 如何变成可执行的自动化测试

<!-- series-nav:start -->

> **UPilot 工程实践 · 第四卷**　**Flow 自动化测试框架设计**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 从来源与目录走到唯一执行器，理解用例、测试项、预算和清理。
>
> - [17　Flow 入门与 YAML 示例](UPilot-flow-automation.md) · 导入并验证来源
> - **18　Flow 编译器与执行器 · 跟踪计划和运行身份（当前篇）**
> - [19　Flow 编排和测试模型](UPilot-flow-orchestration.md) · 组织 Case 与 Suite
>
> **阅读建议**　先跑通 **17**，需要读内部执行转 **18**，编写套件前读 **19**。
>
> [上一篇](UPilot-flow-automation.md) · [下一篇](UPilot-flow-orchestration.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

[登录测试](UPilot-flow-automation.md)里，YAML 写了 5 个动作，CSV 有两行。按直觉，报告里应该刚好找到 10 条 Step 记录。我打开正常运行的 JSONL，发现每个 Case 都有 6 条。

多出来的两条从哪里来？这次就沿着 Bob 那一行，从文件一直跟到报告。读源码时可以把 [Flow 目录](https://github.com/codingriver/upilot/tree/3a948379f404999c06981cc063f0ccda542adde2/Editor/Flow) 放在旁边。

![UPilot Flow Runner 左边是用例清单，右边是用例详情，底部显示执行器空闲](image/UPilot-flow-internals/flow.png)

Flow Runner 提供的是计划选择和运行入口。图里是测试工程扫描用例时的界面。要解释某一次执行，得继续看它实际接收的计划。

## 壹、 先把输入固定下来

```mermaid
flowchart TD
    A["动作 YAML 和 CSV"] --> B["冻结输入行"]
    B --> C["FlowPlan v2"]
    D["原生 JSON 或 YAML 计划"] --> C
    C --> E["编译与参数校验"]
    E --> F["运行时检查"]
    F --> G["执行选中的 Case"]
    G --> H["Normal 和 Finally"]
    H --> I["写入报告"]
```

这两种 YAML 有不同的入口。原生计划直接描述 `caseDefinitions` 和 `suite`。简洁动作格式允许 `action: click`、`from_csv`、`{{ expected }}`，需要先展开。

Python 端可以从 [flow_native_yaml.py](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/upilotserver~/src/upilot_mcp/flow_native_yaml.py) 里的 `_import_ui_yaml` 读起。请求里的 YAML 和外部数据各自带原始字节与 SHA256。Unity 侧在 [Yaml 目录](https://github.com/codingriver/upilot/tree/3a948379f404999c06981cc063f0ccda542adde2/Editor/Flow/Yaml) 做解析和转换，客户端再核对返回的来源、冻结数据和计划身份。

为什么需要同时保留文件和数据行？我把 CSV 第二行预期从 `Welcome bob` 改成 `Welcome alice`，YAML 一个字没动。如果用 YAML 文件摘要给这两轮测试命名，两次看上去是同一份输入。检查 `frozenDataJson` 才能看出实际交给断言的值变了。

## 贰、 同一个 click 区分三种身份

下面摘自正常计划 `authoredPlanJson` 的第二个 Case，省略了其他动作和一些参数。

```json
{
  "kind": "Action",
  "nodeId": "src_0000_yaml_case_0001_normal_4",
  "stepId": "upilot.flow.ui.assert_text_contains",
  "arguments": {
    "actionKey": "flow.ui.action/assert_text_contains",
    "contract": "upilot.flow.ui-action/1",
    "displayName": "Assert welcome",
    "parameters": {
      "selector": "#status-label",
      "expected": "Welcome bob"
    }
  },
  "timeoutMs": 60000,
  "cleanupTimeoutMs": 10000
}
```

回头看第一个动作和第四个动作，两者的 `stepId` 都是 `upilot.flow.ui.click`，`nodeId` 的末尾分别是 `normal_0` 和 `normal_3`。这就能分清点表单和点登录按钮。

| 身份 | 回答的问题 |
| --- | --- |
| stepId | 用哪个已注册实现 |
| nodeId | 计划中的哪一个位置 |
| occurrence | 这个位置本次实际被调度的哪一次 |

如果把一个节点放进循环，它只有一个位置，却可能执行多次。暂停调试时，`SingleStep` 消耗的是一次动作执行机会。一次点击内部可以跨多次 Editor 更新，一次单步也可能花在 Finally 的动作上。

## 叁、 编译计划时能查出多少错误

[FlowPlanCompiler.cs](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Flow/Core/FlowPlanCompiler.cs) 和注册的 Step 一起检查结构及参数。静态能推导的值可以提前拒绝。依赖运行时输出的值，要等绑定完成才能检查。

比如[内存导入用例](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Editor/MemoryExplorer/memory-import.flow.json)里，第二个动作实际要读的文件名由第一个动作创建。它的绑定长这样。

```json
{
  "path": {
    "output": {
      "nodeId": "fixture",
      "scope": "currentCase",
      "path": "/path"
    }
  }
}
```

检查绑定引用的是哪个节点，和检查那个临时文件能不能成功打开，发生在两个时机。登录例子里还有一种更隐蔽的情况。`Welcome alice` 是完全合法的字符串，只有窗口真的显示 `Welcome bob` 才能证明断言失败。

因此要分开读 `argumentsComplete`、`deferredChecks` 和 `executionSupported`。验证通过后，正式启动仍要检查当时的模式、宿主资源和计划哈希。

## 肆、 自己写一个登录 Step，要把动作拆到多细

包里还有一份 [自定义登录示例](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Samples~/UPilotFlow/Editor/UPilotFlow.CustomLoginStep.cs)。它把两次输入和一次点击封装成 `sample.flow.custom_login`。配套 [05-custom-action-and-json.flow.yaml](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Samples~/UPilotFlow/Yaml/05-custom-action-and-json.flow.yaml) 这样用它。

```yaml
- name: Run custom login
  action: custom_login
  timeout: "60s"
  username_selector: "#username-input"
  password_selector: "#password-input"
  button_selector: "#login-button"
  username: "{{ username }}"
  password: "{{ password }}"
- name: Assert status contains expected
  action: assert_text_contains
  selector: "#status-label"
  expected: "{{ expected }}"
```

这是另一个示例。Flow 入门篇实际跑的是五个内置动作。读这个自定义 Step 时，我会先跳到 `NextPhase()`，再回头看 `ExecuteCommittedPhase`。

```text
prepare
  → username-set → username-readback
  → password-set → password-readback
  → pointer-prepare → pointer-focus
  → pointer-down → pointer-up → pointer-observe
```

为什么 set 和 readback 要拆开？比如已经把密码派发给输入框，回读时恰好窗口被销毁。如果从头再执行一次，可能把输入发给刚创建的另一扇窗口。示例把原来的绑定、生命周期和票据记下来，每一阶段检查原身份。字段是否派发、是否核实，按键是否可能仍处于按下状态，都写入检查点。

这里的 `Succeed()` 表示指针步骤已观察到完成。登录是否真的符合业务预期，仍交给下一条断言。写自己的“购买道具”动作时尤其需要这个区分。付款请求已经发出却没拿到回包，应先查原订单，重按按钮可能产生第二笔交易。

## 伍、 最后两条记录的来历

打开 [V2Actions](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Flow/Core/FlowStepExecutor.V2Actions.cs)、[Deadlines](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Flow/Core/FlowStepExecutor.Deadlines.cs) 和 [V2Finalization](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Flow/Core/FlowStepExecutor.V2Finalization.cs)，分别看动作回调、期限和结果收尾。单个 Step 的 Cleanup 负责释放自己持有的资源。Case 的 Finally 则是计划里另一段可以包含动作的流程。

这次导入器在两个 Case 的 Finally 里都安排了 `upilot.flow.failure_snapshot`。正常数据的结果如下。

| 每个 Case | 记录数 | 结果 |
| --- | ---: | --- |
| Normal | 5 | Succeeded |
| Finally 的失败截图 | 1 | Skipped |

所以两行总共有 12 条记录，其中成功执行的业务动作是 10 条。错误数据那轮，Bob 的第 5 条已经是 `FLOW_UI_ASSERTION_FAILED`，最终又出现 `FLOW_FINALLY_TIMEOUT`。报告虽然成功写出，清理却没得到验证。排查时要按阶段保留这两个事实。

暂停不会延长原来的总预算。发生重载时，客户端保留原 `operationId` 和 Suite 运行身份，恢复后查询已经提交的记录。对原动作是否发生没有把握时，把“不确定”留在结果里，别让 AI 根据 YAML 再从第一行点一遍。

## 当前开发版导读

原生 JSON、原生 YAML 和 C# 计划源最终进入同一个编译和执行模型。对象 Step 的 Arguments 视图将静态参数、声明绑定和默认值合并成每次 occurrence 的冻结值。把正常业务动作、Finally、技术释放和报告分别核对。

> **Agent 规则模板**　追踪同一个计划、Case 与 occurrence。按冻结参数重建视图，并验证业务状态和清理证据。
