---
title: "Unity 到底是谁修改了我的 UI 属性？使用 UPilot Tracer 追踪调用来源"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - UGUI
  - MonoHook
---

# Unity 到底是谁修改了我的 UI 属性？使用 UPilot Tracer 追踪调用来源

<!-- series-nav:start -->

> **UPilot 工程实践 · 第三卷**　**可观测性与工程诊断**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 沿对象、CPU、渲染、资源、内存和画面分别取证。
>
> - **11　UI 属性与调用追踪 · 找出属性变化来源（当前篇）**
> - [12　Profiler 与性能采集](UPilot-profiler.md) · 对照工作量与采样
> - [13　Frame Debugger 与渲染诊断](UPilot-frame-debugger.md) · 解释绘制变化
> - [14　AssetProbe 资源审计](UPilot-assetprobe.md) · 确认精确引用
> - [15　Memory Explorer 内存分析](UPilot-memory-explorer.md) · 区分引用与持有
> - [16　视觉验证与基线管理](UPilot-visual-regression.md) · 比较截图并定位差异
>
> **阅读建议**　先确定需要哪种证据。调用看 **11**，性能看 **12 → 13**，资源与内存看 **14 → 15**，视觉比较看 **16**。
>
> [上一篇](UPilot-ui-architecture.md) · [下一篇](UPilot-profiler.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

背包里给一个格子换了图标。断点停在 `image.sprite = icon`，看见赋值成功。继续跑，图标又变回去了。

项目里搜 `.sprite =` 会找到几十处赋值。对象池复用格子时，同一行代码还可能给几百个 Image 换图。要把范围缩小，我会把问题里的主语换一下。**这一个 Image，最近两次是谁给它写的值？**

## 壹、 先把问题复现出来

我用 UPilot 的 [UI 追踪测试对象](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Editor/Optional/MonoHook.Tracing/UPilotUiTraceAcceptanceFixture.cs) 做了个小实验。Unity 6000.3.30f1，编辑模式，场景是临时的 Preview Scene。脚本把一张 8 × 8 的纹理从中间切开，左右各创建一个 Sprite，开始时显示左半张。

连续执行两次 `Change()`，每次同时改四个属性。下面是对象回读和 Tracer 事件里对应的值。

| 属性 | 创建时 | 第一次 | 第二次 |
| --- | --- | --- | --- |
| Image.sprite | 左图 | 右图 | 左图 |
| Graphic.color | 白色 | 品红 | 白色 |
| CanvasGroup.alpha | 1 | 0.25 | 0.75 |
| RectTransform.sizeDelta | 100 × 60 | 107 × 63 | 114 × 66 |

如果我在调用前后各截一次图，可能会看到颜色深浅有些变化。至于中间出现过一张品红色的右半图，两张截图都没拍到。

## 贰、 把追踪范围限制到格子上

### 1. 找到对象和组件

先在 Hierarchy 里选中出问题的格子，让 AI 读选择和组件。项目里有多个同名节点时，最好再核对父路径。对象池里还要记下当前绑定的物品 ID。格子没有销毁，里面放的东西却可能已经换了一轮。

我用的根对象 ID 是 `4294961468`，Image 组件是 `4294961450`。前者用来限制追踪范围，后者会出现在属性事件里。它们都只适合本次实验，换个工程要重新取。

### 2. 开一个短会话

> 用 UPilot 只追踪当前选中的对象，持续 40 秒。先查可用属性，记录 Image.sprite、Graphic.color、CanvasGroup.alpha 和 RectTransform.sizeDelta 的托管调用，带上调用栈，同时打开变化采样。保留同值写入，读取事件后停止本次追踪。

对应的 `unity_monohook_tracing_status` 会返回 `uiPropertyCatalog`。先看目标属性的 `managedCallSupported` 和 `sampledDeltaSupported`。我这次四项都支持两种观察方式。插件未启用或当前版本缺少入口时，以实际目录为准。

下面是 `unity_monohook_tracing_ui_start` 的参数示例。前两个值需要客户端在调用前填写。

```json
{
  "requestId": "<本次请求的新 ID>",
  "expectedServiceLifetime": "<刚读取的 serviceLifetime>",
  "targetInstanceIds": ["4294961468"],
  "scope": "object",
  "propertyNames": ["Image.sprite", "Graphic.color",
                    "CanvasGroup.alpha", "RectTransform.sizeDelta"],
  "captureCalls": true,
  "captureStackTrace": true,
  "stackTraceMaxFrames": 24,
  "onlyChanged": false,
  "sampleDeltas": true,
  "durationSeconds": 40
}
```

等 `diagnostic.state` 到了 `capturing` 再复现。选择 `subtree` 时，开始追踪那一刻就定下了目标集合。如果列表随后才实例化格子，需要等它创建出来再选。

## 叁、 16 条记录里，哪一条能找到代码

`unity_monohook_tracing_events` 带上刚才的 `diagnosticSessionId`，设置 `consume=false`。我收到了 16 条事件，只看 Sprite 剩下四条。

| 序号 | 来源 | 旧实例 → 新实例 |
| --- | --- | --- |
| 3 | managed_call | 4294961456 → 4294961454 |
| 7 | sampled_delta | 4294961456 → 4294961454 |
| 11 | managed_call | 4294961454 → 4294961456 |
| 15 | sampled_delta | 4294961454 → 4294961456 |

这里发生了两次 setter 调用。序号 7 和 15 记录的是采样器读到的差异。把四条相加，调用次数就翻倍了。

第 3 条调用栈摘录如下，省去命名空间和重复的反射帧。

```text
TraceBinding2.Invoke
System.Reflection.RuntimeMethodInfo.Invoke
System.Reflection.RuntimePropertyInfo.SetValue
System.Reflection.PropertyInfo.SetValue
UPilotUiTraceAcceptanceFixture.Change
    UPilotUiTraceAcceptanceFixture.cs:73
```

测试为了兼容可选的 UGUI 依赖，用反射调用了属性。全局搜索 `.sprite =` 恰好会漏掉这一行。沿着栈往下翻到自己能修改的第一个方法，就能看见切换左右两张图的条件。第 11 条则告诉我，图标是在哪一次调用里换回去的。

## 肆、 布局被改了，只有采样记录怎么办

子节点挂在 HorizontalLayoutGroup 下面，手动改宽度，一帧后又恢复。此时先核对自己观察的量。锚点拉伸时，`sizeDelta.x` 和 `rect.width` 可能相差很大。父级变宽，即使前者没动，后者也会变。

我会在可丢弃的副本里做三步对照。

1. 布局计算前后，记下父节点宽度、子节点锚点、`sizeDelta`、`rect.width` 和 LayoutElement 的首选宽度。
2. 只关闭父级 LayoutGroup 对子节点宽度的控制，保持输入数据和刷新时机一致，再复现一次。
3. 恢复设置。若只有开启控制时才复现，继续查布局重建路径和首选宽度的提供者。只有读到相关调用栈时，才把具体写入归到某个方法上。

动画、原生更新和采样之间发生的多次写入都可能让记录不完整。这次实验的 `droppedCount` 为 0，仍有一次 `sampleSliceOverruns`。如果两次采样之间值从 A 变成 B 又回到 A，差值甚至会是零。

最后调用 `unity_monohook_tracing_ui_stop`，读回本次会话的 `stopped` 和 `retainedHandleCount=0`，再销毁临时对象。我这次清理后回读到了 `cleaned=true`。要看追踪点怎么接到 setter 上，可以接着读[自定义 Provider 的实现](UPilot-monohook.md)。

## 当前开发版导读

现在 Flow 也可以围绕单个 Case 安装临时探针，按同一会话读调用次数或计时附件。全局 UI 属性事件主要用于定位变化来源。已有追踪事件、单 Case 计数与帧性能采样回答不同问题。实操扩展见 [Provider](UPilot-monohook.md) 和 [Flow 套件](UPilot-suite-practice.md)。

> **Agent 规则模板**　限定点位、原对象和采样时段。记录已观察到的调用及丢弃数量，明确覆盖与卸载。
