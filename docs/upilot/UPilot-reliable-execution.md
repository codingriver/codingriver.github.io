---
title: "可靠执行架构：任务身份、权限与恢复"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# 可靠执行架构：任务身份、权限与恢复

<!-- series-nav:start -->

> **UPilot 工程实践 · 第一卷**　**框架架构与设计原理**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 从系统分层走到真实请求，理解工程身份、主线程和任务归属。
>
> - [01　UPilot 架构设计](UPilot-architecture.md) · 读懂框架分层
> - [02　安装、配置与 Agent 集成](UPilot-introduction.md) · 接通并核对工程
> - [03　Unity MCP 调用架构](UPilot-mcp-architecture.md) · 追踪跨端请求
> - [04　生命周期与异步调度](UPilot-domain-reload.md) · 定位重载和等待
> - **05　可靠执行与任务所有权 · 判断任务与结果（当前篇）**
>
> **阅读建议**　先读 **01 → 03**。排查就绪与重连看 **04**，设计工具的执行边界看 **05**。
>
> [上一篇](UPilot-domain-reload.md) · [下一篇](UPilot-project-analysis.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

把“提交成功”“工作结束”“业务成功”分别写进结果，Agent 才能处理 Unity 编译、重载或工具响应丢失。以商店资源调整为例，预览可能已经生成，提交也可能保存了资产，等待客户端返回的状态还可能超时。

## 壹、 使用原生身份跟进

| 工作 | 记住什么 | 读什么 |
| --- | --- | --- |
| 文件写入及编译 | `writeBatchId`、编译请求与操作关联 | 原批次终态、编译错误和读回证据 |
| Python Task | `taskId`、原 Server 生命周期 | 专用状态与业务产物 |
| Flow Operation | `operationId`、原 run ID | 终态、Case、清理和报告 |
| Unity 原生测试 | `runGuid` | 原生选中测试及结果 |
| 原生构建 | 目标、输出、原时段 | 当前构建槽位的可关联结果 |

构建状态接口没有公开的唯一构建 ID。即使目标和输出目录一样，两次构建也可能属于不同请求。出现无法归属的槽位时保留诊断。

## 贰、 从预览到提交

```mermaid
sequenceDiagram
    participant C as 客户端
    participant S as Server
    participant U as Unity
    C->>S: 校验或预览
    S->>U: 读取范围与当前身份
    U-->>C: 计划与警告
    C->>S: 提交获准的原计划
    S->>U: 执行一次
    C->>S: 观察原任务
    U-->>S: 回读、清理与报告
    S-->>C: 返回原请求的结果
```

写操作先检查目标、权限、环境与真实副作用。资源工具的预览令牌只对当时冻结的目标和内容有效。提交后的回读要回答文件或对象是否真的按约定变更。工具代理调用与直接调用都受同一套约束。

## 叁、 断连后保留仍能回答的问题

同一 Server 内部重连可以保留已接受的任务和期限。新 Server 进程内存中的临时身份从新生命周期开始，旧库里的日志可以用于排查。原生测试、Flow 和截图也可能各有持久证据，先查原 `runGuid`、报告或保存路径。重新发送商店写入会改变实验，因此用原回执查清第一次发生了什么。

实际排查时先只读看 `unity_mcp_status`、`unity_flow_status` 与相应的状态接口。Observation 超时之后，分别问原业务动作、原清理以及报告写入是否有证据。后续的 [Flow CI 实战](UPilot-flow-ci.md) 用同一测试项演示如何保存这组事实。

> **Agent 规则模板**　提交前记录任务目标和操作范围。保留原身份和期限。回执丢失时查询同一任务并列出已确认与待确认事实。取消需要核对工作所属者和实际释放状态。
