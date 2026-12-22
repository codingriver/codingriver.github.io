---
title: "动态执行与工程调试：Reflection、C# Eval 与临时模块"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# 动态执行与工程调试：Reflection、C# Eval 与临时模块

<!-- series-nav:start -->

> **UPilot 工程实践 · 第二卷**　**Unity 工程自动化能力**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 按日常开发任务选择编辑器能力，理解写入、回读和输入的边界。
>
> - [06　工程分析与编辑](UPilot-project-analysis.md) · 从工程清单定位依赖
> - [07　Unity AI 编程与验证](UPilot-ai-programming.md) · 关联编译与测试结果
> - **08　动态执行与工程调试 · 选择反射或临时诊断（当前篇）**
> - [09　UGUI 布局与 Prefab 编辑](UPilot-ugui-layout.md) · 核对预览、保存和回读
> - [10　Unity UI 自动化架构](UPilot-ui-architecture.md) · 匹配控件、驱动与焦点
>
> **阅读建议**　工程巡检读 **06**，代码交付读 **07**，动态调试看 **08**，UI 工程读 **09 → 10**。
>
> [上一篇](UPilot-ai-programming.md) · [下一篇](UPilot-ugui-layout.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

商店窗口显示旧金币时，可以读取当前对象，也可以观察业务持有者。两次操作需要的工具能力不同。优先选能直接回答问题的语义工具，缺少入口时再调用现有代码或建立一段有界诊断。

## 壹、 选一种执行方式

| 方式 | 用例 | 生命周期 |
| --- | --- | --- |
| Reflection method | 调用已编译的公开方法 | 为重载指定类型，异步时观察原句柄 |
| Reflection expression | 读取一条有界表达式 | 输入与方法模式互斥 |
| C# Eval | 在受限解释器中运行有限语句 | 受步数、时间、资源和允许 API 限制 |
| Execution Session | 暂存需要继续检查的对象和句柄 | 按会话、域和 PlayMode 上下文管理 |
| Reflection Emit | 在会话内建立临时类型或适配器 | 有配额，句柄受会话和域约束 |
| Diagnostic Module | 编译一次可信的完整诊断入口 | 按 session、module、revision 和 invocation 观察 |
| Quick Debug | 在 Editor 内验证表达式与对象 | 确认命名空间、上下文和执行方式 |

下面的无副作用表达式可以检查一段算术逻辑，经实际发现的 `csharp_eval` 使用。

```csharp
var coins = 100;
return coins + 3 * 4;
```

得到 `112` 只证明这次表达式结果。如果要验收一次销售，读业务回执和独立余额接口。Eval 的 `interpret`、`emit`、`compiled` 有不同支持范围。明确选择时按部署实际状态检查所用后端和错误。

## 贰、 临时模块的最小形态

诊断需要多处读数而没有语义入口时，可以编译已有授权任务所需的可信源码。下面的入口只读当前加载场景数，格式是工具返回的一段有限 JSON 文本。

```csharp
public static class SceneReadProbe
{
    public static string Run(CodingRiver.UPilot.DiagnosticModuleContext context, string argsJson)
    {
        int count = UnityEngine.SceneManagement.SceneManager.sceneCount;
        return "{\"loadedSceneCount\":" + count + "}";
    }
}
```

取得当前工程、domain 与 play-session 身份，打开自己的 Execution Session。用同一个模块 ID 编译，核对源码哈希、入口与就绪的 `compilationRevision`，然后调用一次并观察原 invocation。完整 C# 使用显式 `allowFullCSharp`。如果诊断持有临时资源，登记在会话所有者的清理回调中，最后核对 module 和 session 的收尾状态。

## 叁、 应在什么时间加入正式接口

一次性读数适合保留为诊断记录。需要重复或跨团队使用时，先看能否用现成的 Flow Step 或项目编译方法。对客户公开命名 MCP 工具，见 [双端开发](UPilot-custom-mcp-tool.md)。需要持续定位调用来源则使用 [Tracer Provider](UPilot-monohook.md)。

> **Agent 规则模板**　从已有只读工具开始。调用现有方法时核对签名和副作用。把会话与对象句柄限定在原域和任务，超时优先查询原执行，完成后核查资源释放。
