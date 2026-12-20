---
title: "Unity AI 编程实战：让 AI 自己编译、排错和验证代码"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - AI
  - NUnit
---

# Unity AI 编程实战：让 AI 自己编译、排错和验证代码

<!-- series-nav:start -->

> **UPilot 工程实践 · 第二卷**　**Unity 工程自动化能力**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 按日常开发任务选择编辑器能力，理解写入、回读和输入的边界。
>
> - [06　工程分析与编辑](UPilot-project-analysis.md) · 从工程清单定位依赖
> - **07　Unity AI 编程与验证 · 关联编译与测试结果（当前篇）**
> - [08　动态执行与工程调试](UPilot-dynamic-execution.md) · 选择反射或临时诊断
> - [09　UGUI 布局与 Prefab 编辑](UPilot-ugui-layout.md) · 核对预览、保存和回读
> - [10　Unity UI 自动化架构](UPilot-ui-architecture.md) · 匹配控件、驱动与焦点
>
> **阅读建议**　工程巡检读 **06**，代码交付读 **07**，动态调试看 **08**，UI 工程读 **09 → 10**。
>
> [上一篇](UPilot-project-analysis.md) · [下一篇](UPilot-dynamic-execution.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

一只怪物有 100 点血，挨了 120 点伤害。策划的要求很简单，血条归零，发一次死亡通知。怪物倒地时，之前飞出去的第二颗火球又命中了。还要不要再发一次通知？

我把这个小需求交给 AI，用 [UPilot](UPilot-introduction.md) 连上 Unity 6.3，让它自己看编译错误、查 Console、跑 EditMode 测试。最有意思的是，**第一轮测试六项全红，原因出在我搭的测试环境里。**

## 壹、 先让失败有个确定的样子

我给 `HealthComponent` 留了几处问题。下面是最早那一版的核心代码。

```csharp
public int HP { get; private set; } = 100;
public event System.Action Died;

public void Hit(int damage)
{
    HP -= damge;
    if (HP <= 0) Died();
}
```

我给 AI 的任务可以整理成这样。

> 在测试工程里检查 HealthComponent。伤害小于等于零时忽略，血量最低为零，活着变成死亡时只通知一次。没有监听者也应正常工作。每次修改后等 Unity 确认本次编译结果，只运行 Lessons.HealthTests。保留修复前的失败信息，最后告诉我每项测试的结果。

这里先定了两个容易有歧义的规则。负伤害能不能回血？这次不能。死亡时没有人订阅事件算不算配置错误？这次允许。缺了这些约束，AI 很可能给出另一套同样说得通的实现。

## 贰、 第一次编译，Console 里一条都没查到

脚本落盘后，客户端用 `unity_write_batch_register` 把这一批脚本和程序集定义一起登记，设置 `compileWhenEditMode=true`。保留返回的 `writeBatchId`，用 `unity_write_batch_status` 等同一批次结束。自动编译已经安排好，无需再点一次 Refresh。

我这次拿到的几个字段如下。

```json
{
  "status": "failed",
  "terminal": true,
  "errorsVerified": true,
  "correlationVerified": true
}
```

两个 Verified 都为真，表示这次失败有对应的编译记录。拿返回的 `compileRequestId` 去查 `unity_compile_errors`，看到了一条错误。

```text
HealthComponent.cs(9,10): error CS0103:
The name 'damge' does not exist in the current context
```

同一轮按 `compileOperationId` 搜 Console，结果是 0 条。再看 Console 的覆盖范围，`coverage=partial`，`gapReason=console_cleared`。这解释了为什么我更愿意让 AI 先看编译器返回的文件和行号。

把 `damge` 改回 `damage`，新一批写入读到了 `verified`。现在可以开始查逻辑了。

## 叁、 为什么连普通扣血都失败

第一轮结果是 0 通过、6 失败。连 `Hit(30)` 也抛空引用，栈顶落在测试方法里。这个输入根本不该走到死亡事件，我接着用 `unity_console_search_logs` 搜 `HealthComponent`，打开调用栈，发现了更早的提示。

```text
Can't add script behaviour 'HealthComponent' because it is an editor script.
UnityEngine.GameObject:AddComponent<Lessons.HealthComponent> ()
Lessons.HealthTests:Init ()
```

我把组件和测试一起放进了只给 Editor 编译的程序集。`AddComponent` 没挂上组件，后面每条测试都在访问一个空对象。把整个程序集改成全平台，又导致这组 EditMode 测试匹配数变成 0。

最后我把它拆成两份。读者复现时，直接从这个结构开始就行。

```text
Assets/HPArticle1214/
  HPArticle1214.asmdef
  HealthComponent.cs
  Editor/
    HPArticleTests.asmdef
    HealthTests.cs
```

运行时程序集用普通 asmdef，编辑器下通过 Unity Test Framework 创建 EditMode 测试程序集，引用 `HPArticle1214`。让 AI 先执行 `unity_test_list`，带上 `testMode=EditMode` 和 `fixtures=["Lessons.HealthTests"]`。在这个工程发现的 1906 项里，匹配了 6 项。

## 肆、 用六条断言把问题拆开

下面是可以直接放进 `HealthTests.cs` 的测试。每条用例各建一只怪物，结束后销毁对象。

```csharp
using NUnit.Framework;
using UnityEngine;

namespace Lessons
{
    public class HealthTests
    {
        GameObject go;
        HealthComponent h;

        [SetUp] public void Init()
        {
            go = new GameObject("HPArticle1214");
            h = go.AddComponent<HealthComponent>();
        }

        [TearDown] public void Clean() => Object.DestroyImmediate(go);

        [Test] public void Partial() { h.Hit(30); Assert.AreEqual(70, h.HP); }
        [Test] public void Negative() { h.Hit(-10); Assert.AreEqual(100, h.HP); }
        [Test] public void NoListener() { h.Hit(100); Assert.AreEqual(0, h.HP); }

        [Test] public void Overkill()
        {
            h.Died += () => {};
            h.Hit(120);
            Assert.AreEqual(0, h.HP);
        }

        [Test] public void Once()
        {
            int n = 0;
            h.Died += () => n++;
            h.Hit(100);
            h.Hit(1);
            Assert.AreEqual(1, n);
        }

        [Test] public void Reentrant()
        {
            int n = 0;
            h.Died += () => { if (++n == 1) h.Hit(1); };
            h.Hit(100);
            Assert.AreEqual(1, n);
        }
    }
}
```

我特意让 `Overkill` 订阅一个空方法，免得先被空引用打断。`Reentrant` 模拟回调里又结算一次伤害，用 `n == 1` 限制重入一次，错误实现也能跑完。

| 用例 | 只改拼写并拆开程序集后 | 修复后 |
| --- | --- | --- |
| Partial | 70，通过 | 70 |
| Negative | 110 | 100 |
| NoListener | 空引用，栈顶在 Hit | 0 |
| Overkill | −20 | 0 |
| Once | 通知 2 次 | 1 次 |
| Reentrant | 通知 2 次 | 1 次 |

这次空引用出在 `HealthComponent.Hit` 里。前后同一个异常名，顺着调用栈查，最终要改的地方完全不同。

## 伍、 先改变状态，再发通知

```csharp
using System;
using UnityEngine;

namespace Lessons
{
    public sealed class HealthComponent : MonoBehaviour
    {
        public int HP { get; private set; } = 100;
        public event Action Died;

        public void Hit(int damage)
        {
            if (damage <= 0 || HP == 0) return;
            HP = Math.Max(0, HP - damage);
            if (HP == 0) Died?.Invoke();
        }
    }
}
```

最后两行的顺序很重要。监听者收到通知时，`HP` 已经是 0。哪怕在回调里马上调用 `Hit`，也会被第一行挡住。以后如果加复活逻辑，还要补一条测试，确认第二条命也能正常发送死亡事件。

编译后重新发现这 6 项，用返回的 `selectionDomain` 和 `selectionSnapshotId` 分别填写 `unity_test_run` 的 `expectedSelectionDomain` 和 `expectedSelectionSnapshotId`。拿这次的 `runGuid` 调 `unity_test_results`，需要看具体错误时请求 `detailLevel="full"`。

最终 Unity 6000.3.30f1 的 EditMode 结果是 **6 通过，0 失败，0 跳过**。`resultAuthoritative=true`，清理完成，`cleanupSucceeded=true`。这组断言覆盖了扣血和事件次数。怪物倒地动画、掉落和网络同步，还需要各自的场景测试。

工具参数可以对照 [UPilot 原生测试说明](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/skills/upilot-mcp/references/native-tests-builds.md)。

## 当前开发版导读

构建验证也须单独取证。原生测试使用原 runGuid，构建使用当前槽位和实际输出路径，编译使用其原批次。当前槽位的状态需关联工具请求与实际输出，在观察归属不明确时保留该限制。商店回归的例子见 [综合交付](UPilot-shop-practice.md)。

> **Agent 规则模板**　脚本写入后保留编译批次。按明确范围选择原生测试和业务用例，分别报告编译错误、失败断言和输出产物。
