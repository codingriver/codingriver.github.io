---
title: "UPilot Tracer 源码解析：用 MonoHook 追踪方法调用，编写自定义 Provider"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - MonoHook
  - 编辑器扩展
---

# UPilot Tracer 源码解析：用 MonoHook 追踪方法调用，编写自定义 Provider

<!-- series-nav:start -->

> **UPilot 工程实践 · 第五卷**　**框架扩展与二次开发**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 在项目中实现 Step、Provider 和资源动作，再沿双端源码实现命名工具与插件。
>
> - [20　自定义 Flow Step](UPilot-custom-step.md) · 声明参数与业务证据
> - **21　MonoHook 与 Tracer Provider · 验证追踪前后语义（当前篇）**
> - [22　扩展 AssetProbe](UPilot-assetprobe-extension.md) · 注册项目的资源操作
> - [23　开发 Unity MCP 工具](UPilot-custom-mcp-tool.md) · 贯通注册与 Unity 执行
> - [24　插件架构与生命周期](UPilot-plugin-architecture.md) · 隔离依赖和清理资源
>
> **阅读建议**　项目扩展从 **20 → 22** 开始。Python 与 Unity 双端工具在 **23**，可选插件集成在 **24**。
>
> [上一篇](UPilot-custom-step.md) · [下一篇](UPilot-assetprobe-extension.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

同一个属性，连续写两次 7，应该记几条日志？

如果只关心数值变化，第二次可以略过。如果在查“这个初始化方法为什么跑了两遍”，第二次恰好是最想看到的那条。[追踪 UI 属性](UPilot-ui-tracer.md)时区分托管调用和采样差异，原因就在这里。

这次先看一条我在 Unity 6.3 跑过的测试，再读包里的自定义追踪点。读到最后，可以把示例的 `SetValue(int)` 换成自己项目里的一个托管方法。

## 壹、 怎样证明追踪没有改变原方法

我从 [UPilotUiTraceTests.cs](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Editor/Optional/MonoHook.Tracing/UPilotUiTraceTests.cs) 里单独选了 `ManagedCallsPreserveSameValueCallCountExceptionAndOriginalAfterStop`。Unity Test Framework 返回 1 通过、0 失败，清理完成。这个测试关闭了差值采样，只开托管调用和调用栈。

| 操作 | 原方法累计调用 | 当前会话累计事件 |
| --- | ---: | ---: |
| 写 7 | 1 | 1 |
| 再写 7 | 2 | 2 |
| 安排原方法抛异常，再写 9 | 3 | 3 |
| 停止追踪，取消异常，再写 11 | 4 | 3 |

第二次的 `requestedValue` 是 7，`valueChangedKnown=true`，`valueChanged=false`。第三次还有一条很有用的断言。

```csharp
var actual = Assert.Throws<InvalidOperationException>(() => probe.Value = 9);
Assert.That(actual, Is.SameAs(expected));
```

它要求调用者拿到原来那个异常对象。把异常吞掉或者换成一条内容相同的新异常，测试都会失败。最后一次写入成功，旧会话事件不再增加，证明卸载后业务还在照常执行。

## 贰、 一个追踪点由哪几部分组成

在 Package Manager 找到 UPilot 的 Samples，导入 **UPilot Tracer Custom Provider**。在 **UPilot → 追踪器** 里找 **Sample Custom → Sample SetValue**。示例导入后默认不安装，手动勾选并应用配置才会生效。

![Unity 中的 UPilot 追踪器，左侧可以勾选点位，右侧显示安装状态，上方有应用配置按钮](image/UPilot-monohook/tracer.png)

这是测试工程导入自定义示例前的窗口。开了总开关，下面的生命周期方法仍显示未安装。实际排查先开需要的一项，尤其别一口气给所有高频 Update 开调用栈。

[完整示例](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Samples~/MonoHookTracing/Editor/CustomValueHookPoint.cs) 的 asmdef 只面向 Editor，引用 `UPilot.MonoHook.Tracing.Contracts.Editor`，带有 `!UPILOT_DISABLE_MONOHOOK_TRACING` 条件。实现类使用 `UPilotMonoHookPoint` 特性，显式指定稳定 ID `sample.custom.value`。

| 角色 | 示例方法 | 职责 |
| --- | --- | --- |
| Target | SetValue | 原始业务入口 |
| Replacement | SetValueReplacement | 安装后经过的追踪逻辑 |
| Proxy | SetValueProxy | 安装期间通往原实现的入口 |

下图用第叁章的改写版本演示一次调用。它在包内示例的基础上增加了发布失败时的处理。

```mermaid
flowchart TD
    C["调用 SetValue(7)"] --> R["进入 Replacement"]
    R --> P["通过 Proxy 调用一次原方法"]
    P -->|"返回 8"| E["尝试向 EventSink 发布事件"]
    E -->|"发布成功"| V["向调用者返回 8"]
    E -->|"发布抛异常"| F["记录发布失败次数"]
    F --> V
```

`SetValue` 内部先加 1，再用相同常量做两次异或，所以输入 7 推导出 8。这是示例源码的演算，上面跑过的测试针对 UI Probe，两者是不同的目标。

## 叁、 从示例改出自己的 Provider

### 1. 先匹配签名

继承 `UPilotMethodHookPointBase`，实现 `CreateBindings`，返回 `UPilotMonoHookBinding`。示例目标是静态方法，三个方法都是 `static int Method(int value)`。有重载时，用参数类型精确选择目标。

```csharp
var target = typeof(MonoHookTracingSampleTarget).GetMethod(
    nameof(MonoHookTracingSampleTarget.SetValue),
    BindingFlags.Public | BindingFlags.Static,
    null, new[] { typeof(int) }, null);
```

如果原方法是 `Inventory.Add(int count)` 这样的实例方法，静态 Replacement 和 Proxy 都需要把 `Inventory __this` 放在参数列表第一位。返回值、后续参数和传递方式都要对应。

示例对自有目标用了 `NoInlining`，对 Replacement 和 Proxy 用了 `NoOptimization`。直接打开源码会发现 Proxy 的方法体只抛异常。它是绑定用的占位入口，不能在没安装时把它当普通方法调用。

### 2. 让记录失败也不影响业务

下面是对示例 Replacement 的改写片段，放在示例类内部，沿用类里的 `_eventSink` 和 Proxy。额外统计发布失败次数，避免在追踪路径里递归打日志。

```csharp
private static int publishFailures;

[MethodImpl(MethodImplOptions.NoOptimization)]
private static int SetValueReplacement(int value)
{
    int result = SetValueProxy(value);
    try
    {
        _eventSink?.Publish(new UPilotMonoHookEvent
        {
            pointId = "sample.custom.value",
            kind = "sample.custom.setValue",
            phase = "after",
            componentType = typeof(MonoHookTracingSampleTarget).FullName,
            beforeValue = value.ToString(),
            afterValue = result.ToString()
        });
    }
    catch (Exception)
    {
        System.Threading.Interlocked.Increment(ref publishFailures);
    }
    return result;
}
```

注意 `SetValueProxy` 放在 try 外面。原方法抛出的异常会原样传给调用者。这个精简版本只发成功返回的 after 事件。如果也要记录异常，就单独保护异常事件的发布，再用 `throw;` 继续抛出原异常。不要在 catch 里为了取结果再调一遍 Proxy。

另一个细节是事件字段的语义。这里的 `beforeValue` 是入参，`afterValue` 是返回值。方法没有读写任何持久字段，把这两项标成“修改前后的属性值”会误导后面读日志的人。

### 3. 让基类管理安装和卸载

[公开扩展契约](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Optional/MonoHook.Tracing.Contracts/UPilotMonoHookProvider.cs) 里，基类遍历绑定，保存安装句柄，卸载时逆序释放。重写 `UninstallCore` 时先调用基类，再清理自己的事件接收器。示例声明 `PassThrough`，不支持拦截。

对于没有可用托管方法体的入口、开放泛型、已被占用的物理入口，先看 Unsupported 或 Skipped 的原因。遇到不支持的 UI 属性，还可以回到变化采样，但要保留“调用者未知”这个限制。

## 肆、 用自己的方法做最后一次检查

我会给示例程序集临时加一个 Editor 菜单，在点位启用前、应用后和关闭后各调用一次 `MonoHookTracingSampleTarget.SetValue(7)`。三次都应返回 8。只有安装期间才应该看到这个点位产生的 `sample.custom.setValue`。需要定位调用处时，再打开该点位的栈采样。

最后记得检查过滤、采样和丢弃计数。日志里只留下一条，可能是只调用一次，也可能是两次同值事件被去重。只有把原方法调用计数、事件内容和卸载后的结果放在一起，才能知道追踪工具有没有干扰正在排查的问题。

## 当前开发版导读

新增 Case 局部验证时，可在原计划里用 Scoped Tracer 跟踪一个具体目标，完整覆盖下解释零命中。方法 P95 来自实际调用窗口和采样报告，记录统计口径。当前 Windows x64 Mono Editor 的可选 Tracer 能力要用实际目录核对。

> **Agent 规则模板**　保留 PassThrough 的原参数、返回、异常和调用次数。验证安装、事件与原句柄卸载，按已确认的目标范围开启观察。
