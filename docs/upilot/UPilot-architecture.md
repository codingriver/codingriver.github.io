---
title: "UPilot 架构设计：Unity AI 自动化的运行边界"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# UPilot 架构设计：Unity AI 自动化的运行边界

<!-- series-nav:start -->

> **UPilot 工程实践 · 第一卷**　**框架架构与设计原理**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 从系统分层走到真实请求，理解工程身份、主线程和任务归属。
>
> - **01　UPilot 架构设计 · 读懂框架分层（当前篇）**
> - [02　安装、配置与 Agent 集成](UPilot-introduction.md) · 接通并核对工程
> - [03　Unity MCP 调用架构](UPilot-mcp-architecture.md) · 追踪跨端请求
> - [04　生命周期与异步调度](UPilot-domain-reload.md) · 定位重载和等待
> - [05　可靠执行与任务所有权](UPilot-reliable-execution.md) · 判断任务与结果
>
> **阅读建议**　先读 **01 → 03**。排查就绪与重连看 **04**，设计工具的执行边界看 **05**。
>
> [上一篇](UPilot-engineering.md#intro) · [下一篇](UPilot-introduction.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

同一个按钮既可以在 Unity 窗口里按下，也可以作为 Flow 的接收者。开发 UPilot 时，一项业务能力通常需要面向窗口、自动化计划和 MCP 客户端提供不同的入口。它们共享 Unity 现场，执行入口和结果证据各有归属。

## 壹、 各层持有的状态

| 层 | 输入 | 持有的状态 |
| --- | --- | --- |
| Agent 与 Skill | 任务、规则、当前工具目录 | 需求判断、授权范围、所选工具和原始回执 |
| Python MCP Server | Streamable HTTP 工具请求 | 注册描述、连接身份、Server 任务、请求期限 |
| Unity Bridge | 已认证内部命令 | Editor 连接、命令关联、主线程调度 |
| Editor 模块 | 主线程的对象和资源上下文 | 场景、窗口、资产操作和模块租约 |
| Flow | 验证后的完整计划 | Run、Case、Step、检查点、清理和报告 |

```mermaid
flowchart TD
    K["包配置与当前能力"] --> M["FastMCP 与注册表"]
    M --> D["Facade · Domain · Dispatcher"]
    D --> B["Bridge 与命令路由"]
    B --> U["Editor 主线程"]
    U --> C["核心服务"]
    U --> X["可选 Integration"]
    X --> P["独立插件程序集"]
    U --> F["Flow"]
    F --> S["已编译 Step 或 Provider"]
    S --> C
    S --> P
```

外部客户端只接项目配置的 HTTP MCP 端点。内部 WebSocket 承载 Python 与 Editor 的握手和命令。Unity API 的访问由 Editor 调度，桥接线程负责接收与传输。第 03 篇的场景统计请求展示如何携带一次内部请求身份。

## 贰、 从 asmdef 判断依赖

在包目录打开 `Editor/Flow/Core`、`Editor/Core` 和 `Editor/Optional`，就近查看 `asmdef` 和 `asmref`。Flow 计划相关的纯代码、Unity 宿主与可选适配器位于不同程序集。独立插件可以在没有 MCP Server 的情况下提供窗口，Integration 再把操作接入 Bridge，Flow 适配程序集选择性提供 Step。

以 UGUI Layout 为例，布局计算和工作台、MCP 适配、Flow 适配对应三个职责。缺少可选包时要核对 c# 程序集是否参与编译，运行开关决定已编译模块是否启用。把这两种状态同时展示在能力说明里。第 24 篇拆开插件注册和停用。

## 叁、 用两条路径验证架构

1. 对一个有多个节点的已加载场景调用两次 `unity_scene_summary`，分别使用不同节点预算。Python 保留参数范围，Unity 负责读对象，结果带回覆盖。
2. 在 Flow Runner 选中一条只读场景断言。记录来源、测试项和 Step 的结果，查 Step 目录确定动作所属程序集。它和 MCP 查询可以读取同一场景，报告仍属于对应的 Flow Run。

如果第一条路能列工具却调不了，先核对部署服务与 Bridge。第二条路能看到测试项却无法预检，先核对编译目录、Provider 和筛选路径。按拥有数据的层排查，通常能缩小现场。

本次 Unity 6000.3.30f1 的隔离验收场景中，`maxNodes=1` 只访问 1 个节点并返回 `truncationReason=node_budget`。用 `maxNodes=2000` 回查同一现场时，访问 147 个节点、一个相机，`coverageComplete=true`。

> **Agent 规则模板**　为每个请求记录执行端、目标工程、直接效果和证据来源。扩展一个入口时核对已有业务服务及程序集依赖，并验证其他入口是否读到同一结果。
