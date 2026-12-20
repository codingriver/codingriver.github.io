---
title: "开发一个 Unity MCP 工具：从注册到主线程回读"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# 开发一个 Unity MCP 工具：从注册到主线程回读

<!-- series-nav:start -->

> **UPilot 工程实践 · 第五卷**　**框架扩展与二次开发**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 在项目中实现 Step、Provider 和资源动作，再沿双端源码实现命名工具与插件。
>
> - [20　自定义 Flow Step](UPilot-custom-step.md) · 声明参数与业务证据
> - [21　MonoHook 与 Tracer Provider](UPilot-monohook.md) · 验证追踪前后语义
> - [22　扩展 AssetProbe](UPilot-assetprobe-extension.md) · 注册项目的资源操作
> - **23　开发 Unity MCP 工具 · 贯通注册与 Unity 执行（当前篇）**
> - [24　插件架构与生命周期](UPilot-plugin-architecture.md) · 隔离依赖和清理资源
>
> **阅读建议**　项目扩展从 **20 → 22** 开始。Python 与 Unity 双端工具在 **23**，可选插件集成在 **24**。
>
> [上一篇](UPilot-assetprobe-extension.md) · [下一篇](UPilot-plugin-architecture.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

第 03 篇从 `unity_scene_summary` 追过一次现场查询。本篇增加只读教学工具 `unity_shop_summary`。它扫描已加载场景中名称以指定前缀开头的节点，返回命中数量、访问数量和覆盖范围。它对不用加载完整层级的工程巡检很实用。

## 壹、 接通两端的短路径

```mermaid
sequenceDiagram
    participant C as MCP Client
    participant P as FastMCP 与注册表
    participant D as ResourceDomainService
    participant U as Unity Bridge
    participant T as 主线程
    C->>P: unity_shop_summary
    P->>D: 规范化前缀与节点预算
    D->>U: lesson.shopSummary
    U->>T: EnqueueTracked
    T-->>U: 命中数与扫描范围
    U-->>D: 带原请求 ID 的响应
    D-->>C: 返回工具结果
```

Python 工具模块由 Server 显式导入。以 `resource_tools.py` 末尾注册规则为参照，让描述、Pydantic 参数范围和 `ToolRegistry` 共享真实 handler。Unity 端在匹配的资源服务中注册命令，解析请求后把场景对象访问交给主线程。只读示例限制已加载场景与节点预算，结果带 `coverageComplete`。

## 贰、 跑在独立的源码副本

教学包的 `ServerExtension` 提供给定基线的 Python 和 C# 更改。按示例说明克隆公开库并固定提交，先运行脚本检查插入位置和 Python 语法。测试工程中的包地址与配套 Server 指向同一源码副本。项目自定义 Flow Step 可以直接在 Assets 里发现。独立命名的 UPilot MCP 工具需要 Python 公开注册与实际部署。[公开源码基线](https://github.com/codingriver/upilot/commit/3a948379f404999c06981cc063f0ccda542adde2) · [教学补丁说明](https://github.com/codingriver/codingriver.github.io/tree/master/examples/upilot-engineering/ServerExtension)

对照原 `unity_scene_summary` 首先确认两端连通，在测试场景建立 `Goods1` 与 `Goods2`，然后执行以下实验。

| 用例 | 验证 |
| --- | --- |
| 工具发现 | `tools/list` 和 `unity_tools_find` 都能看到实际名称和范围 |
| 相同请求直调与代理 | 传相同 `prefix`、`maxNodes`，得到相同的业务字段和覆盖 |
| 节点预算很小 | 只解释部分扫描结果 |
| 非法前缀或预算 | 校验拒绝，Unity 现场保持原状态 |
| 客户端和服务版本不匹配 | 从实际工具目录或未知命令辨别故障层 |

## 叁、 结果需要能解释

把实际访问层级和预算写入返回，便于 Agent 在证据不足时调整查询。对跨端结构，核对未提供、空、0 和 false 各自的含义。日志关联原请求，证据附件指向当前运行。向现有工具增加写入前，沿第 05 篇识别权限、预览和回读范围。

> **Agent 规则模板**　命名工具需要对齐公开 schema、代理注册、跨端命令和 Unity 响应。优先检查只读路径与覆盖，验证原部署的直调和代理后再扩大实验范围。
