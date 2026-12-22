---
title: "Unity 自动化测试实战：使用 YAML 编写 UPilot Flow 测试"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - 自动化测试
  - YAML
---

# Unity 自动化测试实战：使用 YAML 编写 UPilot Flow 测试

<!-- series-nav:start -->

> **UPilot 工程实践 · 第四卷**　**Flow 自动化测试框架设计**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 从来源与目录走到唯一执行器，理解用例、测试项、预算和清理。
>
> - **17　Flow 入门与 YAML 示例 · 导入并验证来源（当前篇）**
> - [18　Flow 编译器与执行器](UPilot-flow-internals.md) · 跟踪计划和运行身份
> - [19　Flow 编排和测试模型](UPilot-flow-orchestration.md) · 组织 Case 与 Suite
>
> **阅读建议**　先跑通 **17**，需要读内部执行转 **18**，编写套件前读 **19**。
>
> [上一篇](UPilot-visual-regression.md) · [下一篇](UPilot-flow-internals.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

登录框里填了 bob，点 Login，下面出现 `Welcome bob`。这条测试却失败了。

![UPilot 截取的 UI Toolkit 示例窗口，用户名是 bob，Login 按钮下显示 Welcome bob](image/UPilot-flow-automation/bob.png)

这是我给一条通过的测试做的反向验证。我故意只改了 CSV 里一个单元格，看看测试能不能发现欢迎语不符合预期。它发现了，还顺带暴露出一个清理超时。我们从能跑通的版本开始。

## 壹、 先准备一个真的可以点的窗口

用 Unity 6.3 或更高版本，安装 [UPilot](UPilot-introduction.md)。基础 Flow 和普通 UI Toolkit 编辑器自动化内置，官方驱动和对应依赖按实际样例核对。去 [UPilotFlow 示例目录](https://github.com/codingriver/upilot/tree/3a948379f404999c06981cc063f0ccda542adde2/Samples~/UPilotFlow) 取这几份文件。

1. 把 `Editor` 目录整体复制到 `Assets/FlowDemo/Editor`，保留里面的 asmdef。它有 `UNITY_6000_3_OR_NEWER` 约束。
2. 将 [02-data-driven-csv.flow.yaml](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Samples~/UPilotFlow/Yaml/02-data-driven-csv.flow.yaml) 和 [users.csv](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Samples~/UPilotFlow/Yaml/users.csv) 放进同一个 `Assets/FlowDemo/Cases` 目录。
3. 等脚本编译完，保持 EditMode，关闭自己手动打开的同类示例窗口。本例让 Flow 管理窗口，`reopen_if_open: false`。

仓库里的 `Samples~` 默认不会直接编译。本文采用公开示例的类型名。我采集时用的是开发工程已经编译好的测试宿主，命名空间是 `CodingRiver.UPilot.Acceptance`。普通安装用下面 YAML 里的 `CodingRiver.UPilot.Flow.Examples` 即可。

[窗口源码](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Samples~/UPilotFlow/Editor/UPilotEditorAutomationWindows.cs) 里有个细节。按钮收到 `MouseUpEvent` 后，用户名或密码为空就显示 `Missing credentials`，否则拼出欢迎语。这个例子测的是窗口交互，没有连接账号服务器。

## 贰、 一份动作，两行数据

```csv
username,password,expected
alice,secret,Welcome alice
bob,123456,Welcome bob
```

这里都是演示数据。导入器会把输入冻结到计划和回执里，即使截图中密码显示成星号，文件里也可能留有原文。不要填真实口令。

```yaml
schemaVersion: 2
name: "02-data-driven-csv"
subtitle: "CSV 数据驱动登录"
fixture:
  host_window:
    type: CodingRiver.UPilot.Flow.Examples.UPilotEditorAutomationToolkitWindow
    reopen_if_open: false
data:
  from_csv: users.csv
steps:
  - action: click
    selector: "#fixture-form"
  - name: Fill username {{ username }}
    action: type_text_fast
    selector: "#username-input"
    value: "{{ username }}"
  - name: Fill password
    action: type_text_fast
    selector: "#password-input"
    value: "{{ password }}"
  - name: Click login
    action: click
    selector: "#login-button"
  - name: Assert welcome
    action: assert_text_contains
    selector: "#status-label"
    expected: "{{ expected }}"
```

这里的 `type_text_fast` 直接给字段赋值，逐键或输入法覆盖需要单独设计。

`#username-input` 对应 UI Toolkit 元素的 `name`。引号要保留，YAML 会把空格后面没有引号包围的 `#` 当成注释开头。最后一个动作检查“包含”，如果产品要求文案精确一致，还要覆盖多余前后缀的情况。

![UPilot 在执行表单步骤时高亮 Username 输入框，欢迎语还停在 Idle](image/UPilot-flow-automation/login.png)

黄色高亮能帮我看出定位到了哪个控件。真正决定这一行通过与否的是最后一次状态文本回读。

## 叁、 让 AI 执行这一份文件

可以直接把下面的要求交给已连上工程的 AI。

> 只跑 Assets/FlowDemo/Cases/02-data-driven-csv.flow.yaml。按简洁动作 YAML 导入相邻 CSV，检查两条数据各自的预期，验证计划后提交一次。按原 Operation 跟踪到结束，给出每行的动作结果、清理状态和报告位置。失败时保留原记录。

自己写 MCP 客户端时，有三个容易弄混的地方。

1. 这里是 `steps/action` 语法。用 `unity_flow_yaml_import` 的 `upilot.flow.yaml-import/4`，传入 `sources` 和 `options.configurationPolicy=project-defaults`。YAML 用 `sourcePath`，外部 CSV 用 `externalData.resolvedPath`。两者各带原始字节的 `rawBase64` 和 `expectedSha256`。不要直接送进原生 `caseDefinitions/suite` 的源码校验入口。
2. 回读 `frozenDataJson` 和 `authoredPlanJson`。我这次看到两个选择项，末尾分别是 `row_0000` 和 `row_0001`。导入后 `started=false` 完全正常。
3. 将解析后的计划放进 `jobSpec.flowPlan`，执行 `unity_operation_validate`，核对 `valid` 和 `executionSupported`，再把 `normalizedJobSpec` 交给 `unity_operation_start`。保留 `operationId`，通过 `unity_operation_status` 跟进，别让客户端自己循环点击两遍。

## 肆、 从报告里找出最先失败的动作

在 Unity 6000.3.30f1 里，正确数据那轮耗时 9884 毫秒。两条记录各有 5 个成功的 Normal 动作。报告还列了 Finally 里的失败截图动作，两次都是 `Skipped`。总状态为 `Succeeded`，业务字段为 `SucceededWithWarnings`，清理成功。

我只把第二行改成下面这样，重新导入并验证了这个新计划。

```csv
bob,123456,Welcome alice
```

| 检查项 | 正常数据 | 改错第二行后 |
| --- | --- | --- |
| Alice 的 5 个动作 | 全部成功 | 全部成功 |
| Bob 的前 4 个动作 | 全部成功 | 全部成功 |
| Bob 的欢迎语断言 | 成功 | FLOW_UI_ASSERTION_FAILED |
| 报告 | Written | Written |
| 清理 | 成功 | Unverified |

失败那轮最外层返回 `Timeout / FLOW_FINALLY_TIMEOUT`，耗时 129273 毫秒。只把最外层错误给 AI，很可能会引导它去加长等待时间。打开 `artifacts.summary.path` 指向的 JSONL，找第二个 `caseResult`，第 5 个动作已经明确报告文本不匹配。回到开头的截图，实际显示的正是 Bob 的欢迎语。

这次还有 Host 和 UiSession 两项资源没得到清理确认。确认该工程没有其他活跃或排队的 Flow 后，我保留原报告，重置了残留的 Flow 状态，并关闭了示例窗口。重置会跳过业务清理，原报告依旧是未验证。这里有两个独立问题，改回 CSV 能纠正测试预期，清理超时的原因仍需单独查。

下一次要给这个例子加一行，我会先试空密码，预期写 `Missing credentials`。这样可以覆盖窗口的另一个判断分支。想看一行 CSV 怎么变成一条用例，可以接着读 [Flow 执行器源码](UPilot-flow-internals.md)。

## 当前开发版导读

新增流程优先选择原生 JSON FlowPlan v2，YAML 在已有团队工作流中仍可复用。简洁动作 YAML 和结构化计划使用对应的导入入口。编译目录会显示当前可用的 Step 和 Provider；公开示例目录的宿主与共享验收工程的测试夹具有各自依赖。

> **Agent 规则模板**　先校验明确来源和选中测试项。保留失败动作、清理与产物，按源码版本说明所需宿主。
