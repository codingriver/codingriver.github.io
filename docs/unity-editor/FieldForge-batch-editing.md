---
title: "Unity 批量编辑器 FieldForge 实现原理：从差异预览到可撤销提交"
date: "2026-12-10"
categories:
  - unity编辑器
tags:
  - Unity
  - 编辑器扩展
---

# Unity 批量编辑器 FieldForge 实现原理：从差异预览到可撤销提交

配置 A 的持续时间是 1 秒，配置 B 是 2 秒。现在要给两者各加 0.25 秒。工具可以很容易地画出两行预览：A 变成 1.25 秒，B 变成 2.25 秒。稍微棘手的是，窗口还开着，A 已经被另一个工具改成了 3 秒。这时点「应用」，应该写回 1.25 秒、从 3 秒继续加，还是停下来？

FieldForge 选择停下来，而且 B 也不会被改动。它用的是乐观并发控制的思路：允许用户在预览期间继续编辑，到提交时才检查计算依据是否还成立。这里要保存三种不同的数据：**原值快照**记录“当时读到了什么”，**草稿**记录“要做哪种运算”，**计划**记录“用户已经看过哪些确定的改动”。只存草稿，提交时重新执行加法可能得到用户没看过的结果；只存结果，又可能覆盖后来发生的修改。

下面沿窗口的真实调用链阅读 FieldForge 0.1.0（源码版本 `d18c52e`）。输入控件调用 `SetEdit` 更新草稿，「预览差异」调用 `BuildPlan`，「应用」调用 `TryApply`。文中的实现片段按案例节选，部分表达式拆成了局部变量。

## 字段怎样成为一条编辑规则

示例中的持续时间用整数毫秒存储，窗口按秒显示。配置类型只需声明字段的含义以及允许的操作：

```csharp wrap
using CodingRiver.FieldForge;
using UnityEngine;

[FieldGroup("timing", "时间参数")]
public sealed class TimingSettings : ScriptableObject
{
    [FieldDisplay("持续时间（秒）",
        Group = "timing",
        DisplayDivisor = 1000)]
    [BatchEditable(BatchOperation.Add |
        BatchOperation.Multiply)]
    public int durationMilliseconds = 1000;
}
```

这些特性放在 Runtime 程序集里，配置类可以直接引用。进入 Editor 后，`FieldMetadataBuilder` 沿继承链读取字段及其特性，将分组、显示名称、倍率和可用操作整理成按类型缓存的元数据。`FieldDisplay` 只描述显示方式；写权限来自 `BatchEditable`，还要满足类型受支持、字段可写、参与 Unity 持久化等条件。例如，私有字段即使标了 `BatchEditable`，也需要 `[SerializeField]` 才能参与批改。

**源码 · `FieldMetadataBuilder.Build`**。构建器用反射从每个 `FieldInfo` 上读取 `BatchEditableAttribute`。操作集合从显式声明起步，再逐步收窄：

```csharp wrap
var operations = editable?.Operations ?? 0;
if (reason.Length > 0) operations = 0;
var type = field.FieldType;
if (type == typeof(bool) ||
    type == typeof(string) ||
    enumMetadata != null)
    operations &= BatchOperation.Set;
```

`operations` 是位标志。没有声明时从零开始。上面省略了填写 `reason` 的分支：字段类型不受支持、字段只读、标记为不序列化，或非公开字段缺少 `[SerializeField]`，都会留下原因并清零操作集合。布尔、字符串和枚举通过按位与仅保留已声明的 `Set`。构建器把最终操作集合和 `FieldInfo` 放入 `FieldMetadata`，`BatchFieldMetadata.GetOrCreate` 再按 `Type` 缓存。于是 A 和 B 共用同一条规则：「持续时间」允许增加和乘法。至于 A 是多少毫秒、B 是多少毫秒，要到打开窗口时才读取。

```mermaid
flowchart TD
    D["字段特性"] --> M["按类型缓存的编辑规则"]
    T["选中的 A 和 B"] --> S["固定目标，分别读取原值"]
    M --> C["为每个目标计算候选值"]
    S --> C
    I["操作草稿：增加 0.25 秒"] --> C
    C --> P["生成差异预览"]
    P --> V{"提交前复核"}
    V -->|一致| U["同一 Undo 组内写入"]
    V -->|有冲突| R["保留草稿，重新预览"]
```

## 同一份草稿如何得到两个结果

打开窗口时，`BatchEditRequest` 对目标去重，要求它们是同一实际类型的有效 `Component` 或 `ScriptableObject`。之后在 Project 窗口选中别的资产，已经打开的会话仍然指向原来的 A 和 B。

**源码 · `BatchEditSession.RefreshValues`**。下面这段在每个目标的循环中执行。所有参与快照的字段按名字装进字典，同时捕获宿主声明的外部依赖：

```csharp wrap
var values = new Dictionary<string, object>(
    StringComparer.Ordinal);
foreach (var field in m_snapshotFields)
    values.Add(field.Name, field.Read(target));
var snapshot = new BatchCandidate(
    target, target.name, values);
refreshed.Add(snapshot);
dependencies.Add(
    Request.Host.CaptureDependencies(snapshot));
```

`BatchCandidate` 构造时逐项调用 `BatchValueUtility.Clone`。支持的一维数组调用 `Array.Clone()`；支持的 `List<T>` 新建容器并逐项复制。由于集合元素限于支持的基础标量，这足以隔离集合编辑。Unity 对象引用仍然指向原对象。一次快照覆盖哪些字段很重要：参与校验的只读字段也可能影响草稿是否合法。

在窗口输入 `增加 0.25` 时，`SetEdit` 只更新草稿的 `Enabled`、`Operation`、`Input` 和 `HasInput`。点击预览后，`CreateCandidates` 为每个目标复制一份 `candidate`。数值分支把该目标的快照值、草稿操作、输入和字段倍率交给 `TryCalculate`。计算出错时，方法把目标名、字段名和错误原因加入错误列表，再跳过这个字段。

**源码 · `BatchEditSession.CreateCandidates`**。计算成功后，什么时候才需要向预览添加一行？下面的 `ContentEquals` 指 `BatchValueUtility.ContentEquals`。

```csharp wrap
candidate.SetValue(field.Name, value);
object old = original.GetValue(field.Name);
if (!ContentEquals(old, value))
    changes?.Add(new BatchFieldChange(
        original, field, old, value));
```

这里有两次不同的“写”：`candidate.SetValue` 只改候选字典，并标记该字段由用户显式输入；`changes.Add` 给预览留下一条含目标、字段、旧值和新值的记录。即使用户显式设成原值，第一步仍会执行，第二步才因数值相同而跳过。这也让宿主能区分“用户没填”和“用户明确要求保留这个值”。

如果要跟进调试，可以从差异判断往前看。下面是同一循环中产生 `value` 的数值分支和随后的错误处理：

```csharp wrap
BatchEditValueCalculator.TryCalculate(
    field.ValueType,
    original.GetValue(field.Name),
    edit.Operation, edit.Input,
    out value, out error,
    field.DisplayDivisor);
if (!string.IsNullOrEmpty(error))
{
    errors?.Add(original.DisplayName
        + " / " + field.Label.text
        + "：" + error);
    continue;
}
```

**源码 · `BatchEditValueCalculator.TryCalculate` 的整数分支**。先看单位转换。字段有显示倍率且操作为设置或加法时，`scaled` 为真，方法用 `NumberStyles.Float` 和 `InvariantCulture` 将输入解析为 `decimal`。乘法的输入是整数倍数，使用 `NumberStyles.Integer`。解析失败会立即报错。解析成功后要检查换算出的毫秒数能否用整数精确表示：

```csharp wrap
if (scaled)
    integer = checked(integer * displayDivisor);
if (decimal.Truncate(integer) != integer)
{
    error = "输入精度超过底层字段单位，"
          + "不能无损换算为整数。";
    return false;
}
```

接着计算每个目标的新值。设置操作直接使用换算结果。做加法或乘法时，`old` 来自当前目标的快照，`culture` 在下段指 `CultureInfo.InvariantCulture`。

```csharp wrap
decimal number = integer;
if (operation != BatchOperation.Set)
{
    decimal old = Convert.ToDecimal(current, culture);
    number = operation == BatchOperation.Add
        ? checked(old + integer)
        : checked(old * integer);
}
value = Convert.ChangeType(number, type, culture);
```

代入配置 A：输入 `0.25` 乘上显示倍率 `1000` 得到整数 `250`，与旧值 `1000` 相加得到 `1250`。配置 B 用自己的旧值 `2000`，得到 `2250`。同样的换算对 `0.0001 秒` 得到 `0.1 ms`，会在截断检查处报错。乘法的运算数是倍数，`scaled` 为假，所以“乘以 2”直接将原毫秒值翻倍。

![字段工坊对两个目标增加 0.25 秒，预览列出配置 A 从 1 到 1.25 秒、配置 B 从 2 到 2.25 秒](image/FieldForge-batch-editing/preview.png)

图一中「多个不同值」描述两个目标的初始状态，下方两行给出各自的结果。此时从两个资产直接读回，仍是 **1000 ms 和 2000 ms**。

差异判断也要配合集合复制：两个内容相同的列表具有不同的引用。对于支持的集合，`ContentEquals` 比较容器类型、长度和每个位置的元素，因此复制动作本身不会生成一行虚假的变更。

## 预览通过，为什么提交还会被拒绝

预览代表“基于这批原值和这份草稿，用户看到了哪些改动”。从预览到提交之间，有三处可能发生变化：

| 变化发生在哪里 | 执行器如何发现 |
| --- | --- |
| 用户把输入从 0.25 改成 0.5 | 修改草稿会使旧计划失效。提交时检查计划所属的会话、当前计划实例和版本。 |
| A 的字段被外部工具改写 | 将目标当前字段值与会话快照逐项比较，宿主提供的外部依赖也参与冲突检查。 |
| 原值相同，但宿主的校验条件或联动结果改变 | 在写入前重新构建计划并校验，逐项比较目标、字段、新值及关联差异。新结果有出入时需要重新预览。 |

**源码 · `BatchEditSession.TryCheckConflicts`**。第一道检查识别过期草稿：修改草稿会递增 `m_revision` 并清空当前 `Plan`，`IsCurrent` 要求会话、计划实例和版本三者一致。外部工具修改资产不会触发这个版本号，所以还要在每个目标上重新读字段：

以下是字段循环体。值相同时继续检查下一个字段，遇到第一处冲突就返回失败。

```csharp wrap
var saved = snapshot.GetValue(field.Name);
var current = field.Read(snapshot.Target);
if (ContentEquals(saved, current))
    continue;
error = snapshot.DisplayName
    + " 的 " + field.Label.text
    + " 已被外部修改，"
    + "请刷新原值并重新预览。";
return false;
```

如果其他工具把 A 改成 `3000`，`saved` 仍为快照中的 `1000`，`current` 读到的已经是 `3000`。执行器在登记 Undo、写入任何一个目标之前返回失败。这就是为什么先遍历快照再整批写，而不能检查一个目标就写一个。

**源码 · `BatchEditExecutor.TryApply`**。即使原值没有变化，宿主仍可能根据新的业务条件算出不同的联动值。执行器再调一次 `session.BuildPlan()`，先检查可应用性和差异条数，然后在循环中逐项核对用户确认的计划与新计划：

```csharp wrap
var a = plan.Changes[i];
var b = checkedPlan.Changes[i];
if (a.Target == b.Target &&
    a.Field == b.Field &&
    a.IsRelated == b.IsRelated &&
    ContentEquals(a.NewValue, b.NewValue))
    continue;
message = "候选结果发生变化，请检查新预览。";
return false;
```

比较项包含目标、字段、是否为联动修改和新值。同样是“两处变化”，若其中一处换了目标，这个检查也会拒绝提交。对另行申报的关联修改，执行器还会核对数量，并调用每项的 `IsEquivalentTo`，由宿主判断两次计算的业务操作是否等价。

第二张图来自一次故意制造的冲突。保留图一的预览，在会话外将 A 从 1000 ms 改为 3000 ms，再尝试提交原计划。

![窗口保留上一次预览，底部提示配置 A 的持续时间已被外部修改，需要刷新原值并重新预览](image/FieldForge-batch-editing/conflict.png)

图二上方的「0 项错误」属于**上一次生成的预览**，下方提示来自**这一次提交**。两者同时出现正好说明了检查的时机。提交返回后读到 **A = 3000 ms、B = 2000 ms**。工具保留 A 的外部改动，也没有先把 B 写成 2250。此时可点击「刷新原值」再预览，决定是否接受以 3000 ms 为起点的加法。

## 真正写入时，一次 Undo 管到哪里

**源码 · `BatchEditExecutor.TryApply` 的写入段**。先用 `Undo.IncrementCurrentGroup()` 开新组，记下组号，再登记修改前的对象状态：

```csharp wrap
var affected = new HashSet<Object>(targets);
foreach (var change in plan.RelatedChanges)
    foreach (var target in change.GetAffectedObjects())
        if (target != null) affected.Add(target);
var undoTargets = new Object[affected.Count];
affected.CopyTo(undoTargets);
Undo.RegisterCompleteObjectUndo(
    undoTargets, undoName);
```

`HashSet` 收齐字段变更的目标和宿主申报的关联对象。同一个对象被多条差异引用也只登记一次。真正改变普通字段的是下面这一行：

```csharp wrap
change.Field.Field.SetValue(
    change.Target, change.NewValue);
```

第一个 `Field` 是含显示信息和操作规则的 `FieldMetadata`，第二个是反射得到的 `FieldInfo`。执行器把预览里的确定值写回目标，因此在 A 上执行的是“写入 1250”。如果关联修改的 `HandlesField` 声明接管该字段，执行器会跳过直接赋值，由关联修改的 `Apply` 负责写入；有多个接管者则报错并走回滚。写完后记录 Prefab 实例修改、标记对象或场景 Dirty，最后用 `Undo.CollapseUndoOperations(group)` 将整批操作合成一次撤销。资产落盘仍由消费项目负责。

恢复 A、B 初值并重新预览后，实测两份资产的字段如下。每一行都是从资产读回的整数，单位为毫秒。

| 操作完成后 | 配置 A | 配置 B |
| --- | ---: | ---: |
| 预览增加 0.25 秒 | 1000 | 2000 |
| 应用 | 1250 | 2250 |
| 一次 Undo | 1000 | 2000 |
| 一次 Redo | 1250 | 2250 |

源码里还有一处值得借鉴的边界：写入阶段抛异常时，执行器会尝试回滚当前 Undo 组；如果连回滚也失败，就提示检查对象状态。若写入已完成，只是宿主的 `AfterApply` 或后续刷新失败，工具会报告“数据已提交，刷新失败”。此时自动重放同一份加法会再增加 250 ms，所以反馈信息必须说清失败发生在哪一步。

## 怎样把这套流程接入项目

将前面的 `TimingSettings` 放进消费工程，给两个资产设置不同初值。在 `Editor` 目录添加下面的菜单，就能对选中的同类资产打开批量窗口。使用 asmdef 的工程，数据程序集引用 `CodingRiver.FieldForge`，菜单所在的 Editor 程序集还要引用数据程序集和 `CodingRiver.FieldForge.Editor`。

```csharp wrap
using CodingRiver.FieldForge.Editor;
using UnityEditor;

public static class TimingBatchMenu
{
    [MenuItem("Tools/FieldForge/编辑选中的持续时间")]
    private static void Open()
    {
        var targets = Selection.GetFiltered<TimingSettings>(
            SelectionMode.Assets);
        if (targets.Length == 0) return;
        var request = new BatchEditRequest(
            typeof(TimingSettings), targets,
            title: "持续时间实验");
        BatchEditWindow.Open(request);
    }
}
```

需要从 Project 的 Create 菜单新建示例资产时，可在 `TimingSettings` 类上加 `[CreateAssetMenu(menuName = "FieldForge/Timing Settings")]`。普通字段直接使用默认宿主即可。若规则涉及多个对象，例如整组持续时间有总上限，就通过 `IBatchEditHost.ValidateSelection` 校验完整候选；若一次修改还要写其他对象，由宿主申报依赖快照、关联差异及受影响对象，让这些修改进入同一轮复核和 Undo。

本文截图由 UPilot 0.3.77 在 Unity 2022.3.62f3c1 的测试工程中采集，使用 FieldForge 0.1.0。预览、外部冲突和 Undo/Redo 的数值来自两份示例资产的实际读回；Prefab 处理与异常回滚部分依据执行器源码说明。
