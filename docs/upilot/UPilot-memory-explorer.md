---
title: "Unity 内存排查实战：用 UPilot Memory Explorer 追踪谁还持有资源"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - 内存优化
  - 性能优化
---

# Unity 内存排查实战：用 UPilot Memory Explorer 追踪谁还持有资源

<!-- series-nav:start -->

> **UPilot 工程实践 · 第三卷**　**可观测性与工程诊断**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 沿对象、CPU、渲染、资源、内存和画面分别取证。
>
> - [11　UI 属性与调用追踪](UPilot-ui-tracer.md) · 找出属性变化来源
> - [12　Profiler 与性能采集](UPilot-profiler.md) · 对照工作量与采样
> - [13　Frame Debugger 与渲染诊断](UPilot-frame-debugger.md) · 解释绘制变化
> - [14　AssetProbe 资源审计](UPilot-assetprobe.md) · 确认精确引用
> - **15　Memory Explorer 内存分析 · 区分引用与持有（当前篇）**
> - [16　视觉验证与基线管理](UPilot-visual-regression.md) · 比较截图并定位差异
>
> **阅读建议**　先确定需要哪种证据。调用看 **11**，性能看 **12 → 13**，资源与内存看 **14 → 15**，视觉比较看 **16**。
>
> [上一篇](UPilot-assetprobe.md) · [下一篇](UPilot-visual-regression.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

背包界面打开一次，内存涨了。关掉后没有完全降下来，再打开又涨了一点。该先查图集，还是查背包脚本里的事件订阅？

我会先把最容易回答的问题拿出来。**每次关闭背包以后，上一轮的背包对象还剩几个？** 如果连这一点都没弄清楚，只盯着进程占用，很难区分缓存、分配器保留的空间和依然可达的对象。

下面用背包举例说明怎么设计实验，再用 UPilot 测试工程里的离线快照和比较测试，看看 Memory Explorer 的结果应该怎样读。

## 壹、 先让两张快照可以比较

我会把“打开 10 次背包”拆成下面几步。

1. 进入固定场景，打开背包一次，等图集加载、列表创建完成，再关闭。记录预热后的对象池容量。
2. 等关闭动画和异步释放都结束，在这个状态采 A。记录是否做过 GC 或资源卸载。
3. 重复打开和关闭 10 次。回到同一场景、同一 UI 状态，按相同等待和回收条件采 B。
4. 再做一轮时，保留上一轮的汇总，释放不再需要的快照，再采 C。观察增量是否趋于稳定。

如果 A 在关闭状态，B 却在背包显示时采集，多出来的格子和贴图原本就应该活着。另一个常见干扰是只在 B 前面手动做了一次 `UnloadUnusedAssets`。这些条件都要跟着报告保存。

Memory Explorer 是可选插件，代码源自 Peter Schraut 的 Heap Explorer 4.0.0，沿用 [MIT 许可](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/MemoryExplorer/LICENSE.HeapExplorer.md)。先查 `unity_memory_capabilities`。我在 Unity 6000.3.30f1 里读到 `canCapture=true`，同时 `captureVerification=unverified`。这只表明可以请求采集。

## 贰、 从差值里挑一个对象

先按类型比较数量和大小。两个方向都要看。我用 Unity Test Framework 跑了 [MemoryExplorerTests](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Editor/MemoryExplorer/MemoryExplorerTests.cs) 里的三个参数化用例，下面直接列出输入与通过的断言。数值是测试构造的字节数和对象数。

| A → B 的总字节 | A → B 的数量 | 大小差 | 数量差 |
| --- | --- | ---: | ---: |
| 100 → 140 | 2 → 2 | +40 | 0 |
| 100 → 100 | 2 → 3 | 0 | +1 |
| 140 → 100 | 2 → 2 | −40 | 0 |

如果过滤条件写成“数量变了并且大小也变了”，表里的三行全会消失。回到背包，第一行值得查某个一直存在的列表是否扩容，第二行值得查窗口或事件监听实例是否在累积。第三行代表减少，要保留符号。

另一个用例用两个程序集里的同名类型做比较，返回两行。实际项目里看见同名的 `ItemView`，先把程序集也加进筛选条件。更不要跨快照用内存地址去认同一个怪物或同一个格子。

## 叁、 顺着引用反查谁在持有它

假设每次打开背包，都会创建这样一个对象。下面的简化代码刻意保留了问题。

```csharp
public static class Inventory
{
    public static event System.Action Changed;
    public static void Notify() => Changed?.Invoke();
}

public sealed class BagPresenter
{
    public void Open() => Inventory.Changed += Refresh;
    public void Close() { }
    void Refresh() { /* 更新格子 */ }
}
```

调用 `Close` 后，界面已经消失，静态事件还保留着委托。可在 `managed` 视图找到 `BagPresenter`，挑出一个早该关闭的实例，在引用视图沿入边找持有者，再回到 `delegateTargets` 和 `staticFields` 核对。下面画的是从代码推导出的预期路径。

```mermaid
flowchart TD
    A["静态字段 Inventory.Changed"] --> B["委托或调用列表"]
    B --> C["Target"]
    C --> D["旧 BagPresenter"]
```

对象详情里的出边回答“它还抓着什么”，入边回答“什么东西抓着它”。两者方向一反，就可能把时间花在释放格子上，漏掉真正让整个窗口活下来的订阅。

如果打开和关闭严格成对，在 `Close` 里执行 `Inventory.Changed -= Refresh` 即可。若窗口可能连续打开两次，就让订阅本身也能防重。

```csharp
bool listening;

public void Open()
{
    if (listening) return;
    Inventory.Changed += Refresh;
    listening = true;
}

public void Close()
{
    if (!listening) return;
    Inventory.Changed -= Refresh;
    listening = false;
}
```

还要检查所有退出路径是否调用了 `Close`。用原来的 10 次开关流程复查旧实例数，同时确认现在打开的背包仍能收到刷新通知。

## 肆、 让 AI 查快照时保留哪些信息

> 对我指定的 A、B 两份离线快照做只读比较。保留只变数量或只变大小的行。筛选 BagPresenter，列出实例、入引用、委托目标和能找到的根路径。注明截断和缺失覆盖，结束后释放本次打开的快照。

| 阶段 | UPilot 工具和要保留的值 |
| --- | --- |
| 导入 | `unity_memory_start` 指定 import、路径、请求 ID 和服务生命周期 |
| 等待 | `unity_memory_status` 查询原 `taskId` |
| 查询 | `unity_memory_query`、`unity_memory_object` 使用快照及自己的租约 |
| 翻页 | `unity_memory_results` 沿原查询的游标继续读 |
| 释放 | `unity_memory_close` 释放自己取得的 `leaseId` |

`snapshotId` 标识快照，`leaseId` 表示这次使用它的权利。另一个窗口也可能持有同一份快照。A/B 比较需要两边的租约，分析器同时保留的热快照身份最多两个。客户端失去响应时，先看原任务，避免又触发一次高开销采集。

## 伍、 这次在测试工程里实际验证了什么

我跑了[离线导入 Flow](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Editor/MemoryExplorer/memory-import.flow.json)。第一步创建临时 `fixture.heap`，第二步把上一步输出的路径交给 `upilot.memory.analyze`，最后恢复环境。整轮 3319 毫秒，生成 `snapshot.upmem`，三个动作的清理都是 `Verified`。导入结果同时写着 `coverage=partial`。

另外 8 项定向 EditMode 测试全部通过，包括上面的差值、类型区分、64 位大小和损坏数据检查。这些实测覆盖的是离线导入与分析规则。背包是帮助读者定位问题的代码示例，本次没有采集真实游戏堆，也没有测出可回收的背包内存。

[分析器的边界](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/MemoryExplorer/README.md) 值得单独看。部分嵌套值类型引用可能缺失，根搜索只返回有界的最短路径子集。没搜到路径，不能证明对象不可达。发现两份内容相同的纹理，也不能直接把其中一份的大小算进“可节省内存”。最后仍要回到持有代码，做一次能够重复的改动和复测。

## 当前开发版导读

对商店关窗后仍在内存中的图标，先通过 AssetProbe 确认序列化引用，再用已有调用事件追踪谁加载了它。快照用于调查当前持有链。对照改动前后同样的场景和采集边界，注明快照类型、实际覆盖和未检查的对象。

> **Agent 规则模板**　用可比较的快照检查对象、持有引用和搜索覆盖，分开报告运行时证据与静态引用。
