---
title: "UPilot：Unity AI 自动化框架设计与工程实践"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# UPilot：Unity AI 自动化框架设计与工程实践

<a id="series"></a>

<!-- series-nav:start -->

> **UPilot 工程实践 · 系列总目录**
>
> 从 Unity MCP、主线程调度和工具能力，到 Flow 执行器、项目扩展及端到端回归。
>
> **共 6 卷 · 31 篇文章**
>
> [阅读导论正文](#intro) · [开源仓库](https://github.com/codingriver/upilot) · [下载完整工程](files/upilot-engineering.zip)
>
> **导论**
> - **00　框架与能力导论 · 选择阅读和实验路线（当前篇）**
>
> **第一卷　框架架构与设计原理**
> - [01　UPilot 架构设计](UPilot-architecture.md) · 读懂框架分层
> - [02　安装、配置与 Agent 集成](UPilot-introduction.md) · 接通并核对工程
> - [03　Unity MCP 调用架构](UPilot-mcp-architecture.md) · 追踪跨端请求
> - [04　生命周期与异步调度](UPilot-domain-reload.md) · 定位重载和等待
> - [05　可靠执行与任务所有权](UPilot-reliable-execution.md) · 判断任务与结果
>
> **第二卷　Unity 工程自动化能力**
> - [06　工程分析与编辑](UPilot-project-analysis.md) · 从工程清单定位依赖
> - [07　Unity AI 编程与验证](UPilot-ai-programming.md) · 关联编译与测试结果
> - [08　动态执行与工程调试](UPilot-dynamic-execution.md) · 选择反射或临时诊断
> - [09　UGUI 布局与 Prefab 编辑](UPilot-ugui-layout.md) · 核对预览、保存和回读
> - [10　Unity UI 自动化架构](UPilot-ui-architecture.md) · 匹配控件、驱动与焦点
>
> **第三卷　可观测性与工程诊断**
> - [11　UI 属性与调用追踪](UPilot-ui-tracer.md) · 找出属性变化来源
> - [12　Profiler 与性能采集](UPilot-profiler.md) · 对照工作量与采样
> - [13　Frame Debugger 与渲染诊断](UPilot-frame-debugger.md) · 解释绘制变化
> - [14　AssetProbe 资源审计](UPilot-assetprobe.md) · 确认精确引用
> - [15　Memory Explorer 内存分析](UPilot-memory-explorer.md) · 区分引用与持有
> - [16　视觉验证与基线管理](UPilot-visual-regression.md) · 比较截图并定位差异
>
> **第四卷　Flow 自动化测试框架设计**
> - [17　Flow 入门与 YAML 示例](UPilot-flow-automation.md) · 导入并验证来源
> - [18　Flow 编译器与执行器](UPilot-flow-internals.md) · 跟踪计划和运行身份
> - [19　Flow 编排和测试模型](UPilot-flow-orchestration.md) · 组织 Case 与 Suite
>
> **第五卷　框架扩展与二次开发**
> - [20　自定义 Flow Step](UPilot-custom-step.md) · 声明参数与业务证据
> - [21　MonoHook 与 Tracer Provider](UPilot-monohook.md) · 验证追踪前后语义
> - [22　扩展 AssetProbe](UPilot-assetprobe-extension.md) · 注册项目的资源操作
> - [23　开发 Unity MCP 工具](UPilot-custom-mcp-tool.md) · 贯通注册与 Unity 执行
> - [24　插件架构与生命周期](UPilot-plugin-architecture.md) · 隔离依赖和清理资源
>
> **第六卷　Flow 测试套件与综合工程实战**
> - [25　Flow Runner 与现有回归](UPilot-runner-practice.md) · 扫描、选择、运行和读报告
> - [26　从 Case 到业务回归套件](UPilot-suite-practice.md) · 用数据组织复用和反例
> - [27　uGUI 与 UI Toolkit 运行时回归](UPilot-runtime-ui-practice.md) · 验证手势和商店结果
> - [28　UI Toolkit 与 IMGUI 编辑器回归](UPilot-editor-ui-practice.md) · 验证窗口输入和保存
> - [29　背包和商店综合交付](UPilot-shop-practice.md) · 复现并定位业务缺陷
> - [30　Flow CI 与工程交付](UPilot-flow-ci.md) · 保留报告和续查原任务
>
> [运行本篇实验](#lab) · [下一篇](UPilot-architecture.md)

<!-- series-nav:end -->

<a id="intro"></a>

Unity 编译结束时，代码和 Agent 看到的现场可能已经属于不同的编辑器域。测试按钮收到点击时，商品也可能还没入包。UPilot 把这些现场放进一套可以查询、执行和验证的工具体系。这个系列从架构讲起，最后用同一个背包与商店项目完成回归。

UPilot 已在 GitHub 公开。Unity 包、Python MCP Server、Flow 样例、共享测试包和 Agent Skill 都可从源码获取。项目采用 MIT 许可证，随附第三方组件的许可见仓库声明。[UPilot 开源仓库](https://github.com/codingriver/upilot) · [许可证](https://github.com/codingriver/upilot/blob/main/LICENSE.md) · [第三方声明](https://github.com/codingriver/upilot/blob/main/NOTICE.md) · [报告问题](https://github.com/codingriver/upilot/issues)

## 壹、 连接、执行和取证

```mermaid
flowchart LR
    A["Agent · 规则与 Skill"] -->|"Streamable HTTP"| S["Python MCP Server"]
    S -->|"内部 WebSocket"| B["Editor Bridge"]
    B --> Q["命令路由 · 主线程"]
    R["Flow Runner"] --> F["Flow 编译器与执行器"]
    Q --> F
    Q --> U["Unity API 与可选插件"]
    F --> U
    U --> E["对象回读 · 日志 · 图像"]
    F --> P["业务结果 · 清理 · 报告"]
```

Agent 通过 MCP 发现工具。Python 处理请求契约和跨端调度。Unity Editor 负责访问 Unity 对象，Flow 负责一个已接受计划内的步骤与状态。Runner、MCP 和 CI 客户端可以用同一套 Flow 能力，读回各自启动的原运行。第 01 篇按源码拆开这些边界，第 03 篇跟踪一条实际查询。

## 贰、 能力索引

公开源码的 MCP 工具视图定义 **18 个具名分组**及“其他 MCP 工具”。表中是入口类型和要取的结果。在目标工程用 `unity_mcp_status` 核对身份，再查 `unity_tools_find` 和实际能力。插件的安装、启用、所需依赖和当前模式决定执行范围。[工具目录源码](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/upilotserver~/src/upilot_mcp/tool_inventory.py)

| 分组 | 入口与证据 | 深入阅读 |
| --- | --- | --- |
| 基础诊断 | 服务、设备、Editor 就绪性与挂起现场 | [生命周期](UPilot-domain-reload.md)、[可靠执行](UPilot-reliable-execution.md) |
| 项目与脚本分析 | 版本、包、程序集及启发式依赖 | [工程分析](UPilot-project-analysis.md) |
| 配置文件 | CSV 查询、预览修改与内容读回 | [工程分析](UPilot-project-analysis.md#project-writes) |
| 场景与对象 | Scene、Hierarchy、组件、Selection 和 Prefab | [工程分析](UPilot-project-analysis.md) |
| 资源与材质 | 资产身份、依赖、材质、Shader 和导入器 | [工程分析](UPilot-project-analysis.md)、[资源审计](UPilot-assetprobe.md) |
| 编辑器操作 | 窗口、菜单、鼠标、键盘、模式切换 | [UI 架构](UPilot-ui-architecture.md) |
| 画面与性能 | Fast Capture、Snapshot、Recorder 采样 | [性能](UPilot-profiler.md)、[视觉回归](UPilot-visual-regression.md) |
| 编译、测试与构建 | 写入批次、原生测试、构建槽位 | [AI 编程](UPilot-ai-programming.md)、[CI](UPilot-flow-ci.md) |
| 脚本执行与反射 | Reflection、Eval、临时模块和 Quick Debug | [动态执行](UPilot-dynamic-execution.md) |
| 任务与批处理 | Task、Operation、期限和原任务报告 | [可靠执行](UPilot-reliable-execution.md) |
| Flow 自动化 | Step、Case、Suite、Runner 和 CI | [Flow 入门](UPilot-flow-automation.md)、[套件实战](UPilot-runner-practice.md) |
| Tracer 调用追踪 | 属性、方法、调用来源及事件采样 | [UI 追踪](UPilot-ui-tracer.md)、[Provider](UPilot-monohook.md) |
| 导航网格 | 查询、采样与三角化摘要 | [工程分析](UPilot-project-analysis.md) |
| 包与集成 | UPM、客户端和分发规则同步 | [安装配置](UPilot-introduction.md) |
| AssetProbe | 子资源引用、预览、受控批量动作 | [AssetProbe](UPilot-assetprobe.md) |
| Memory Explorer | 快照、对象大小与持有链 | [内存分析](UPilot-memory-explorer.md) |
| UGUI Layout | 对齐、Prefab 文档、离屏图与显式回写 | [布局](UPilot-ugui-layout.md) |
| Rendering Diagnostics | 渲染事实、管线限制及隔离实验 | [渲染诊断](UPilot-frame-debugger.md) |

公开源码的 Flow 内置目录有 **163 个 Step ID**。它们是编排计划的动作，MCP 分组是客户端能发现的工具。查 Step 用 `unity_automation_tests_catalog`。Runner 是来源和测试项的操作界面，四个 UI 套件的 10 个常规项和 22 个全量项见第 25～28 篇。[内置 Step 索引](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/skills/upilot-flow/references/builtin-step-index.md)

## 叁、 Agent 如何选择 Skill

| Skill | 何时读取 |
| --- | --- |
| `upilot-setup` | 安装包、切换端点、检查配置和集成版本 |
| `upilot-mcp` | 工程查询、编辑、编译、原生测试、构建及脚本调用 |
| `upilot-flow` | 找 Step、验证计划、执行 Suite 或判读 Flow 报告 |
| `upilot-diagnostics` | 查挂起、采集画面、定位性能或查看内存证据 |
| `upilot-tracer` | 配置全局点位、读取实际调用或编写 Provider |
| `upilot-assetprobe` | 查资源引用、冻结变更范围和审核保存结果 |

项目自己的 Agent Rules 决定需求和改动边界。包分发的规则告诉 Agent 到哪里找工具和证据。UPilot 源码仓库另有开发与验收规则。想把这套分工推广到其他工具，可结合 AI Agent 工程实践导论阅读。[分发 Skill 源码](https://github.com/codingriver/upilot/tree/3a948379f404999c06981cc063f0ccda542adde2/skills) · [AI Agent 工程实践导论](../ai-programming/00-agent-engineering.md#series)

## 肆、 版本和实验来源

截至 2026-12-20，公开仓库的默认分支是 `main`，暂无 Git 标签或 GitHub Release。核对的公开提交是 `3a948379`，包版本字段为 `0.3.78`，Agent 规则和 Skill 包版本分别为 111、179。安装教程和教学包固定到该提交，便于获取同一份源码。[公开提交](https://github.com/codingriver/upilot/commit/3a948379f404999c06981cc063f0ccda542adde2) · [版本清单](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/skills/upilot-mcp/template-manifest.json) · [发布记录](https://github.com/codingriver/upilot/releases)

文中的截图、运行时长和通过数沿用各自的实验环境。复现实验时核对 Unity 版本、包来源、已启动的 MCP Server 和实际工具目录。仓库的共享测试夹具、包内 Samples 和本系列的商店教学源码各有独立入口。[共享测试包](https://github.com/codingriver/upilot/tree/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests) · [包内 Samples](https://github.com/codingriver/upilot/tree/3a948379f404999c06981cc063f0ccda542adde2/Samples~) · [教学工程源码](https://github.com/codingriver/codingriver.github.io/tree/master/examples/upilot-engineering)

<a id="lab"></a>

## 伍、 第一次观察

连接自己的实验工程并确认工程路径，调用 `unity_scene_summary` 两次。第一次设 `maxNodes=1`，第二次提高预算。在含多个对象的场景中比较 `nodesVisited`、`coverageComplete` 和 `truncationReason`。能说清两份统计各自覆盖了谁，就可以沿第 01～03 篇追到实现。

> **Agent 规则模板**　先核对目标工程和当前能力。任务只要求查询时保留编辑器模式。写入与执行使用同一批次或原任务身份观察。覆盖范围、业务结果、清理和附件分别回报。
