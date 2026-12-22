---
title: "UPilot 插件架构：程序集隔离与生命周期管理"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# UPilot 插件架构：程序集隔离与生命周期管理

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
> - [23　开发 Unity MCP 工具](UPilot-custom-mcp-tool.md) · 贯通注册与 Unity 执行
> - **24　插件架构与生命周期 · 隔离依赖和清理资源（当前篇）**
>
> **阅读建议**　项目扩展从 **20 → 22** 开始。Python 与 Unity 双端工具在 **23**，可选插件集成在 **24**。
>
> [上一篇](UPilot-custom-mcp-tool.md) · [下一篇](UPilot-runner-practice.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

UGUI Layout 工作台可以在没有 Server 的情况下打开，启用 MCP 时又提供预览与提交能力。把工作台、传输和自动化分开，可以在其中一个依赖缺失时仍保有其他模块。

## 壹、 阅读四个插件的共同接口

```mermaid
flowchart TD
    C["Editor 核心"] --> I["IUPilotEditorExtension"]
    A["可选 Integration"] --> I
    A --> B["业务程序集 · 独立窗口"]
    M["MCP 工具"] --> A
    F["Flow Step"] --> B
    O["Observe"] --> I
```

源码中 AssetProbe、Memory Explorer、UGUI Layout、Rendering Diagnostics 用相近的集成方式。定位 `Editor/Core/Plugins/IUPilotEditorExtension.cs` 和 `Editor/Optional` 下对应 Integration。Registry 管显式注册及状态，业务模块拥有自己的活动工作、Unity 对象和清理。快照回答模块是否已知、可用、启用、有工作或仍待释放。

## 贰、 从独立窗口长成集成模块

1. 首先让商店观察窗口在 Editor 内能返回同一个只读模型。教学包的两个窗口支持这一层。
2. 在独立 UPilot 源码副本添加 Integration，声明稳定 ID 与依赖，注册 `IUPilotEditorExtension` 并保留释放句柄。示例 `ServerExtension` 附带商店诊断插件适配及启用接线。
3. 完整集成需要接入已保存偏好。当前注册表对未接入的 ID 默认关闭。涉及 MCP 时注册独立命令和 Python 工具，涉及 Flow 时给复用动作独立程序集。用实例身份、实际窗口和返回字段分别核对。

## 叁、 验证停用路径

用“插件已编译并启用”“插件关闭”“可选依赖不存在”三种环境核对菜单、已注册工具、当前准入与基础程序集。在运行已有任务时停用的表现按模块契约验证，观察属于原任务的清理。域卸载、Editor 退出和重连使用原有生命周期入口，留意重复注册和已释放对象。

> **Agent 规则模板**　先定位业务所有者、用户开关与各适配程序集。用动态能力区分已编译、已注册、已启用和可用。停用时核对现有任务与实际释放。
