---
title: "资源工具扩展：把项目校验接入 AssetProbe"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# 资源工具扩展：把项目校验接入 AssetProbe

<!-- series-nav:start -->

> **UPilot 工程实践 · 第五卷**　**框架扩展与二次开发**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 在项目中实现 Step、Provider 和资源动作，再沿双端源码实现命名工具与插件。
>
> - [20　自定义 Flow Step](UPilot-custom-step.md) · 声明参数与业务证据
> - [21　MonoHook 与 Tracer Provider](UPilot-monohook.md) · 验证追踪前后语义
> - **22　扩展 AssetProbe · 注册项目的资源操作（当前篇）**
> - [23　开发 Unity MCP 工具](UPilot-custom-mcp-tool.md) · 贯通注册与 Unity 执行
> - [24　插件架构与生命周期](UPilot-plugin-architecture.md) · 隔离依赖和清理资源
>
> **阅读建议**　项目扩展从 **20 → 22** 开始。Python 与 Unity 双端工具在 **23**，可选插件集成在 **24**。
>
> [上一篇](UPilot-monohook.md) · [下一篇](UPilot-custom-mcp-tool.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

商店 Prefab 可能引用某张可用的 Sprite，项目规范还可能要求图标来自指定目录。通用的 Sprite 查询已经能找引用，业务校验需要带上约定的输入范围、结果和验收方式。AssetProbe 提供适合这种扩展的注册入口。

## 壹、 先定扩展的接口

| 机制 | 使用范围 | 注册 |
| --- | --- | --- |
| 字段 Provider | 明确哪些组件的序列化属性参与引用分析 | `AssetReferenceFieldProviders.Register` |
| 项目动作 | 执行具有固定参数、范围和验证的业务命令 | `AssetProjectActions.Register` |
| 资源配方 | 按已冻结的计划复用现有操作 | 工作台或 Flow 入口 |

源码可对照 `SelectableSpriteReplaceAdapter.cs` 的字段 Provider。它只声明已知的 Selectable SpriteState 字段。项目中的自定义商品图标字段也应针对具体组件和具体序列化路径。对陌生组件保持空覆盖，并在报告写明。

## 贰、 实现一个只读的 Prefab 标识校验

教学动作选择显式给出的商品 Prefab 路径，核对它是否存在且身份可验证。用 `AssetProjectAction<T>` 实现 `Describe`、参数校验、可选预览、执行和验证。描述包含 ID/版本、EditMode、范围、预期效果、期限与清理。纯输入检查可以在预检中完成，实际引用信息在执行阶段读取。

```text
精确 Prefab 路径 → 参数预检 → 读取 GUID 与类型 → 校验并发布结果
```

没有可证明差异的只读动作可声明仅参数预检。若后续需要替换文件引用，沿用第 14 篇的现成预览/执行流程，并独立核对持久化数据。动作注册和插件启用应分别验证。

## 叁、 覆盖三种结果

用真实商品卡 Prefab、拼错的路径和非 Prefab 资源各设一项。前者应给出验证行，后两项应给出可定位的失败。观察首次失败后剩余哪些项没有执行。项目动作的结果不完整时，保留原始错误和对象状态。发布模板中注明运行环境和预期的证据字段。

本次 Unity 6.3 测试核验了示例程序集编译，也在动作目录中找到 `example.shop.verify-prefab`。试跑预检时返回插件未启用，说明已注册和当前可执行是两项独立证据。启用后从同一个新预览开始验证。

> **Agent 规则模板**　自定义资源动作先声明精确输入、输出范围和副作用。注册后检查实际能力。报告预检和结果验证，按约定释放临时资源并保留失败现场。
