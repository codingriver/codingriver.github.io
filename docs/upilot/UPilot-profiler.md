---
title: "Unity 性能优化实战：让 AI 使用 Profiler 分析性能问题"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - Profiler
  - 性能优化
---

# Unity 性能优化实战：让 AI 使用 Profiler 分析性能问题

<!-- series-nav:start -->

> **UPilot 工程实践 · 第三卷**　**可观测性与工程诊断**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 沿对象、CPU、渲染、资源、内存和画面分别取证。
>
> - [11　UI 属性与调用追踪](UPilot-ui-tracer.md) · 找出属性变化来源
> - **12　Profiler 与性能采集 · 对照工作量与采样（当前篇）**
> - [13　Frame Debugger 与渲染诊断](UPilot-frame-debugger.md) · 解释绘制变化
> - [14　AssetProbe 资源审计](UPilot-assetprobe.md) · 确认精确引用
> - [15　Memory Explorer 内存分析](UPilot-memory-explorer.md) · 区分引用与持有
> - [16　视觉验证与基线管理](UPilot-visual-regression.md) · 比较截图并定位差异
>
> **阅读建议**　先确定需要哪种证据。调用看 **11**，性能看 **12 → 13**，资源与内存看 **14 → 15**，视觉比较看 **16**。
>
> [上一篇](UPilot-ui-tracer.md) · [下一篇](UPilot-frame-debugger.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

游戏里有一批怪物，需要判断哪些进了技能范围。写代码时，大家都知道可以把距离比较换成距离平方比较。可是在自己的工程里，换掉这一行到底能省多少时间？

我让 UPilot 在 Unity 6.3 的 PlayMode 里采了一段数据。每帧检查 5 万个点，两种算法都跑一遍，每帧轮换先后顺序。下面这张图用采集报告里的 690 对原始数据绘制。

![横轴为第 2271 到 2960 帧，蓝线表示 Distance 循环，绿线表示平方距离循环，纵轴为耗时毫秒](image/UPilot-profiler/range.png)

蓝线和绿线分别对应两段循环的耗时。要估算游戏帧率，还要知道这段代码在整帧里占多少时间。

## 壹、 把一个性能问题变成两个可以比较的循环

我先把场景里最容易干扰结果的几件事拿掉。点坐标只在 `Awake` 中生成一次，不创建 5 万个 Transform，循环里也没有日志、寻路和伤害结算。两个函数读同一个数组，返回命中数量。

下面是整理后的测试脚本，挂到一个空物体上即可。保持 Game 视图持续运行。

```csharp
using UnityEngine;
using Unity.Profiling;

public class RangeLesson : MonoBehaviour
{
    static readonly ProfilerMarker dist = new ProfilerMarker("Lesson.Distance");
    static readonly ProfilerMarker sqr = new ProfilerMarker("Lesson.Squared");
    readonly Vector3[] points = new Vector3[50000];
    int frames, diffs, found;

    void Awake()
    {
        for (int i = 0; i < points.Length; i++)
            points[i] = new Vector3(i % 101 - 50, i / 101 % 101 - 50, i % 11 - 5);
    }

    int CountA()
    {
        int hits = 0;
        using (dist.Auto())
        {
            foreach (var p in points)
                if (Vector3.Distance(p, Vector3.zero) < 25f) hits++;
        }
        return hits;
    }

    int CountB()
    {
        int hits = 0;
        using (sqr.Auto())
        {
            foreach (var p in points)
                if (p.sqrMagnitude < 625f) hits++;
        }
        return hits;
    }

    void Update()
    {
        int a, b;
        if ((frames & 1) == 0) { a = CountA(); b = CountB(); }
        else { b = CountB(); a = CountA(); }
        if (a != b) diffs++;
        frames++;
        found = a;
    }

    public string Stats() => $"{frames}/{found}/{diffs}";
}
```

为什么半径平方是 625？这里以原点为球心，检查的是三维球体，半径是 25。若技能中心是角色位置 `center`，第二个循环要用 `(p - center).sqrMagnitude`。如果只管地面距离，两个版本还得一起去掉高度分量。

轮换顺序可以减小固定由第二个函数享受缓存预热的偏差。它不能消除编辑器后台活动、CPU 调频和采集本身的影响。

## 贰、 让 AI 只录两个 Marker

> 用 UPilot 读 RangeLesson 的 Stats。先等它稳定运行，再录 6 秒，每帧采一次，只看 Lesson.Distance 和 Lesson.Squared。结束后给出命中的标记、单位、样本数、漏样、P50、P95 和原始报告。再读一次 Stats。

这次调用 `unity_profiler_capture_start` 的主要参数如下。

```json
{
  "title": "RangeArticle",
  "durationSec": 6,
  "sampleEveryFrames": 1,
  "maxSamples": 4096,
  "markerNames": ["Lesson.Distance", "Lesson.Squared"],
  "includeDefaultAiMarkers": false,
  "captureMode": "lowOverhead"
}
```

先让代码跑起来，确保 Marker 已注册。启动后记下 `captureId`，用 `unity_profiler_capture_status` 查原采集。若 `selectedMarkers` 里少了一项，先检查名字和代码路径。缺失的计数器不能当成耗时为零。

我这次拿到 `Completed`，还检查了报告文件。CSV 的列主要是内置计数器，要画这两条自定义曲线，读 JSON 的 `samples[].markers`。从第 2271 帧到第 2960 帧连续 690 帧，`droppedSamples=0`，两项单位都是毫秒。

## 叁、 先看算对没有，再看快了多少

采集前读到 `236/9607/0`，停止实验前为 `2054/9607/0`。三个数字依次代表累计运行帧数、最近一次命中数量和两种计数不相等的帧数。2054 是脚本运行帧数，只有中间的 690 帧属于这次采集。

| 每帧检查 5 万点 | P50 | P95 | 最大值 |
| --- | ---: | ---: | ---: |
| Distance | 1.1304 ms | 1.3919 ms | 1.6605 ms |
| sqrMagnitude | 0.2293 ms | 0.3553 ms | 0.5238 ms |

P50 表示中位数，P95 关注耗时较长的那一段。在这 690 对记录里，平方距离循环每一对都更短。两个中位数相差 **0.9011 毫秒**。若要回答“每帧节省时间的中位数”，应先按帧相减，再对差值取中位数。这组数据按帧相减的中位数是 **0.8963 毫秒**。

自己拿到报告后，可以用下面几行复算配对结果。

```python
import json, statistics, sys

with open(sys.argv[1], encoding="utf-8-sig") as f:
    rows = json.load(f)["samples"]
diff = []
for row in rows:
    m = {x["name"]: x["value"] for x in row["markers"]
         if not x["unavailable"] and x["unit"] == "ms"}
    if "Lesson.Distance" in m and "Lesson.Squared" in m:
        diff.append(m["Lesson.Distance"] - m["Lesson.Squared"])
print(len(diff), statistics.median(diff))
```

## 肆、 回到真实项目还要看什么

这里测的是 Windows 下 Unity 6000.3.30f1 编辑器、URP 17.6.0、同帧两个托管循环。报告里的 `comparableBaseline=false`，采集器影响也没有独立校准。命中总数一致还不能保证每个目标一致，接近浮点边界时，应该再逐个比对命中 ID。

如果真实场景只有几十个候选对象，我会先在实际技能代码外再套一层 Marker，确认找目标这一步占了多少。若真正贵的是遍历全部敌人，先减少候选数量更值得试。最终把改动放回目标设备，用同一段战斗回放比较整帧时间和卡顿帧。

UPilot 的 [Profiler 采集实现](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Core/UPilotRuntimeDiagnosticsService.cs) 用 ProfilerRecorder 读取聚合数据。要进一步解释某一帧为何出现峰值，还需要在 Unity Profiler 的 Timeline 中看线程和调用关系。

## 当前开发版导读

验证某段同步方法用时可使用 Case 内 Method Profiler，记录样本和释放证据。帧 Recorder 按相同分辨率、管线、工作量、预热及采集条件对照；需要定位某一帧的绘制原因时配合 [Frame Debugger](UPilot-frame-debugger.md)。

> **Agent 规则模板**　先证明执行了相同工作量，再对照原采集的单位、样本数和稳定性。
