---
title: "Unity 效应工坊 RuneForge 的设计与实现"
date: "2026-12-10"
categories:
  - u3d
tags:
  - Unity
  - CSharp
  - UPM
  - Buff
---

# Unity 效应工坊 RuneForge 的设计与实现

## 一、RuneForge 的架构设计

地上的霜印区域能存在 1.5 秒，站在里面的角色会被减速 2 秒。区域消失时，剩下半秒谁来计时？如果这时另一个技能又给角色施加一次冰印，又该由谁决定是刷新还是叠层？

RuneForge 把这两个决定落实到了不同的对象上。工坊在资产里保存“冰印持续 2 秒、每层减速 20%”。战斗开始时，`RuneForgeRuntime` 为本场复制这份定义。区域选中角色后，运行时给角色创建一份冰印实例。实例保存自己的层数和到期时刻，战场统一推进时间。技能也可以直接请求施加同一个冰印条目。

```mermaid
---
config:
    flowchart:
        rankSpacing: 16
        nodeSpacing: 12
        padding: 8
---
flowchart TB
    accTitle: RuneForge 从工坊到角色状态的调用关系
    accDescr: 工坊编辑资产，战场用资产和宿主服务初始化运行时。运行时通过 Create 创建区域，通过 Apply 把冰印登记到目标，移动模块读取有效速度。
    W["工坊窗口"] -->|"保存条目"| A["RuneForgeAsset"]
    A -->|"深复制"| R["本场 RuneForgeRuntime"]
    H["宿主目标与时钟"] --> R
    R -->|"Create"| F["霜印区域"]
    R -->|"Apply"| T["角色的冰印实例"]
    F -->|"授予时请求 Apply"| T
    K["技能命中"] -->|"请求 Apply"| T
    T -->|"只读查询移速"| M["角色移动"]
```

以下源码取自 RuneForge 0.1.0（`98d39e2`）。文件路径相对于 UPM 包根目录，节选保留原有分支，`// …` 表示省略。工坊截图和实验使用同一份 `FrostField` 资产。

### 工坊怎样把一项编辑写进资产

`RuneForgeAsset` 是一个 `ScriptableObject`。`RuneForgeWindow.GetEntries` 直接返回 `asset.Entries`，所以在窗口选中的冰印与保存到资产的冰印是同一个 `RuneForgeEntry`。打开 Unity 菜单 **Tools → Battle → RuneForge · 战场效应工坊**，选择条目后，详情面板执行这段代码。

```csharp wrap title="Editor/Windows/RuneForgeWindow.Details.cs · DrawEntryDetails"
Undo.RecordObject(BoundAsset, "编辑效应");
EditorGUI.BeginChangeCheck();
RuneForgeEditorBase.DrawIdentity(entry, value => EnsureEditorSession()?.DrawKeyExtras(value));
RuneForgeEditorBase editor = EffectEditors.Get(entry);
if (editor == null)
    EditorGUILayout.HelpBox("未知效应类型，保留配置；请选择受支持的类型。", MessageType.Error);
else
    editor.DrawEntry(entry);
if (EditorGUI.EndChangeCheck()) NotifyEntryChanged();
```

`DrawIdentity` 允许修改类型，所以窗口在它执行后才按当前类型选择面板。选 `Slow` 时，`RuneForgeSlowEditor` 把输入的百分数写入 `entry.SlowRatio`。撤销操作登记到持有条目的资产。`NotifyEntryChanged` 标记资产有改动并重新校验，点击保存时 `SaveCurrentAsset` 只在校验通过后调用 `AssetDatabase.SaveAssetIfDirty`。如果区域引用了拼错的冰印 Key，校验器会把错误定位到 `RegionGrant.ChildEntryKey`，策划可以在这个窗口完成修正。

![霜印地带的工坊配置，子条目为 state.mark，授予周期为 1 秒，每个目标累计授予一次](image/RuneForge-framework-design/frost-field-grant.png)

*霜印地带保存子条目的 Key、授予周期和每个目标的成功次数上限。测试里角色一直站在圈内，第 1 秒也只收到过一次区域授予。*

![冰印的工坊配置，有限寿命为 2 秒，重施策略为刷新，每层减速 20%](image/RuneForge-framework-design/frost-mark-reapply.png)

*冰印自己的条目保存 2 秒寿命和刷新策略。要调整技能再次命中时的行为，修改这一条即可。*

### 开战时为什么要复制配置

`Runtime/Core/RuneForgeRuntime.cs` 的 `Initialize` 先让资产校验器检查配置，再让工厂检查当前游戏有没有能力执行这些条目，最后按 Key 建立本场模板。

```csharp wrap title="RuneForgeRuntime.Initialize"
if (!RuneForgeAssetValidator.TryValidate(asset, out error)) return false;
var factory = new RuneForgeFactory();
if (!factory.Initialize(asset, context, scope, out error)) return false;
// … 保存本场的目标源、宿主服务和表现接口。
foreach (RuneForgeEntry entry in asset.Entries)
{
    m_entries.Add(entry.Key, entry.DeepClone());
    if (entry.LegacyStatusId != 0) m_legacyKeys.Add(entry.LegacyStatusId, entry.Key);
}
```

两次检查能发现不同的接入错误。例子中的霜印区域使用 `Health` 类型，结算量为零，主要作用是授予冰印。即使数值为零，工厂仍要求宿主提供同场目标源、计算委托和生命提交接口。冰印的时长和层数则属于配置校验。`DeepClone` 会复制 `State`、`RegionGrant` 等嵌套设置。测试把传入资产副本上的冰印时长由 2 秒改为 50 秒，修改发生在初始化之后，随后在本场首次施加的冰印依然按 2 秒结算。这个设计要付出复制配置的开销，换来一场战斗中稳定的规则。

### 从地面区域走到角色身上的实例

业务用 `Create("field.frost", …)` 在世界坐标放下区域。`RuneForgeRuntime.Create` 先用工厂构造实例，按句柄登记，再执行初始化。初始化过程中可能调用宿主。先登记所有权，回调就能找到并停止刚创建的实例。初始化成功且战斗未暂停时，`Advance(instance, 0f, currentTime)` 在返回调用方之前推进一次。区域的首个授予时刻恰好是创建时刻，所以第一个冰印当场生效。

`Runtime/Core/RuneForgeRuntime.Regions.cs` 的 `GrantTargets` 对范围内的角色执行下面这段。`child.Key` 就是工坊中填入的 `state.mark`。

```csharp wrap title="RuneForgeRuntime.GrantTargets"
var result = Apply(new RuneForgeApplyRequest
{
    EntryKey = child.Key,
    SourceSnapshot = state.Instance.EventSource,
    Targets = new[] { target },
    Cause = state.Instance.EventCause
}, (float)BattleTime);
bool accepted = result.HasApplied;
```

区域只有在施加成功时才累计该目标的授予次数。`Apply` 再进入 `Runtime/Core/RuneForgeRuntime.Targets.cs` 的 `ApplyTarget`。第一次给该角色施加冰印时，运行时复制子条目，用 `RuneForgeFactory.CreateTarget` 创建 `RuneForgeSlow`。以下是同一次创建中的两处登记和一次提交。

```csharp wrap title="RuneForgeRuntime.ApplyTarget · 首次施加"
m_instances.Add(handle.InstanceId, created);
m_order.Add(created);
if (index == null)
{
    index = new RuneForgeTargetEffect(this, target);
    m_targetEffects.Add(target, index);
}
index.Add(created);
// … 初始化实例，计算本次允许授予的层数。
((IRuneForgeTargetState)created).Commit(BattleTime, stacks);
```

`m_instances` 供句柄查找，`m_order` 供本场逐帧调度。`index.Add(created)` 让同一个实例也能从角色的状态索引找到。`RuneForgeSlow.Commit` 随即把 `stacks` 写入实例，对有限寿命计算 `m_expireAt = now + m_definition.Duration`。所以条目 Key 可以被多个角色共用，每次施加却可以有不同的句柄和到期时刻。

区域在第 1.5 秒销毁时，`ReleaseRegionAssociations` 从角色索引移除的是区域句柄。索引的 `m_regions` 记录“角色关联了哪些区域”，`m_owned` 记录“角色持有哪些状态”。冰印仍在 `m_owned` 和本场调度列表里。测试在这一帧同时断言区域句柄失效、冰印句柄有效，随后通过移动模块使用的只读接口读到了剩余的减速。

### 一帧里怎样处理到期与新建

```csharp wrap title="RuneForgeRuntime.OnUpdate"
m_dispatchDepth++;
int boundary = m_order.Count;
FrameVersion++;
try
{
    BattleTime = Math.Max(BattleTime, currentTime);
    ExpireTargetStates();
    RefreshDynamicStates(boundary);
    m_view.OnUpdate(deltaTime);
    for (int i = 0; i < boundary && CanSettle && !IsPaused; i++)
        if (m_order[i].NeedsUpdate) Advance(m_order[i], deltaTime, currentTime);
}
finally { m_dispatchDepth--; SweepEnded(); }
```

`ExpireTargetStates` 让各目标状态按同一个战斗时刻判断到期。到第 2 秒，冰印通过 `CompleteNaturally()` 结束，此时玩法回调可以马上给角色施加“余寒”。循环开头已经记住 `boundary`，回调新建的实例会走自己的首次施加流程，本轮外层遍历只推进帧开始时已有的实例。`SweepEnded` 等最外层分发退出后才从容器移走已结束实例，避免回调改变正在遍历的下标。

## 二、技能、移动和表现怎样共用一个效应

假设一个角色已经踩中霜印，第 1 秒又被技能命中。技能只需指定 `state.mark` 和目标键，调用与区域相同的 `Apply`。下面是游戏侧命中回调里可以调用的函数。施加者用于记录来源，受击者通过本场目标源解析，返回值表示本次请求是否确实施加成功。

```csharp wrap title="宿主示例 · 技能命中时施加冰印"
static bool ApplyIceOnHit(RuneForgeRuntime runtime, CombatEntityRef caster,
    CombatEntityRef victim, float battleTime)
{
    if (!runtime.TryGetTargetKey(victim, out var target)) return false;
    return runtime.Apply(new RuneForgeApplyRequest
    {
        EntryKey = "state.mark", SourceSnapshot = caster, Targets = new[] { target }
    }, battleTime).HasApplied;
}
```

`ApplyTarget` 在目标持有的实例中寻找仍然有效且分组相同的状态。默认按条目 Key 分组，配置也可以指定组名或按来源分开。找到同组状态后，运行时才根据 `State.Reapply` 决定复用实例还是新建。

| 冰印的重施设置 | 同一角色第 1 秒再次被命中的实测结果 |
| --- | --- |
| `Refresh` 刷新 | 沿用句柄，仍为 1 层，到期从第 2 秒推到第 3 秒 |
| `Stack` 叠层 | 沿用句柄，变为 2 层，第 3 秒到期 |
| `Replace` 替换 | 新状态提交后结束旧状态，留下一个新句柄 |
| `Parallel` 并存 | 两个句柄各持有一份冰印，分别在第 2、3 秒到期 |
| `Reject` 拒绝 | 返回拒绝，原冰印仍在第 2 秒到期 |

这五个用例每次只改重施配置，另一个位于圈外的角色在第 0 秒由技能直接获得冰印。无论圈内角色采用哪种策略，圈外角色始终按自己的第 2 秒到期。以后给新技能加冰印，技能作者只负责确定命中时机和目标，同组规则由这条冰印配置统一维护。

**移动模块只需要读取有效速度。** 给它一个 `IRuneForgeReadOnlyRuntime`，让它每次用角色的基础速度调用 `EvaluateAutonomousSpeed`。这段实现位于 `Runtime/Core/RuneForgeRuntime.Attributes.cs`。

```csharp wrap title="RuneForgeRuntime.EvaluateAutonomousSpeed"
public double EvaluateAutonomousSpeed(RuneForgeTargetKey target, double baseSpeed) =>
    IsStunned(target) ? 0 :
    Math.Max(0, EvaluateAttribute(target, "MoveSpeed", baseSpeed)) * (1d - GetSlowRatio(target));
```

`GetSlowRatio` 从当前有效实例中取最强减速，同一份冰印先按自身层数计算贡献。例如基础速度为 5，一层 20% 的冰印使读取结果变为 4。角色控制器继续负责位移，角色的基础值仍为 5。表现层通过 `RuneForgeRuntimeContext.Presentation` 接收播放、停止和暂停请求，宿主把配置中的表现资源映射到自己的播放器。纯逻辑测试可以使用运行时默认的空表现实现。

**“冰印融化后追加余寒”属于这场玩法。** 在战斗入口建立会话级订阅，结束条件由框架识别，具体从哪个条目接到哪个条目由游戏指定。

```csharp wrap title="宿主示例 · 在战斗入口注册冰印到期联动"
var owner = runtime.CreateEventOwner();
runtime.SubscribeApplyLink(owner, new RuneForgeEventFilter
{
    Kind = RuneForgeEventKind.EffectEnded,
    EntryKey = "state.mark"
}, "state.chill");
```

`Runtime/Core/RuneForgeRuntime.Events.cs` 的 `SubscribeApplyLink` 检查结束原因、清理结果和原目标。自然到期、清理成功且结束业务未取消或失败时，它对原目标再调用 `Apply`，并把来源事件编号记入新事件的 `Cause.ParentEventId`。战斗持有 `owner`，因此能听到冰印自身释放后的结束通知，退出时可以一并释放订阅。

| 测试操作 | 角色实际发生的变化 |
| --- | --- |
| 区域在第 0 秒授予冰印，随后自然到期 | 第 1.5 秒区域消失，移速仍为 4。第 2 秒冰印结束，1 秒余寒接手，移速为 4.5。第 3 秒恢复为 5 |
| 第 1 秒主动 `Stop` 冰印句柄 | 结束原因是 `ManualStop`，截至第 3 秒余寒的施加次数为 0 |
| 额外注册“余寒结束 → 后续标记” | 由冰印联动生成的余寒带有 `EventLinkGenerated`，内置订阅在此止步。由业务直接施加同一条余寒时，第 1 秒成功触发后续标记 |

同一条 `Slow` 可以用于技能、区域和后续状态。调节冰印的持续时间只影响状态实例，替换移动组件只影响速度的使用方式，移除结束订阅则只改变这场战斗的后续玩法。

## 三、用包自带的样例接入一个 Unity 项目

RuneForge 面向 Unity 2022.3。安装 `io.github.codingriver.runeforge` 0.1.0 及其依赖 `io.github.codingriver.combatcore` 0.1.0 后，在 **Package Manager → RuneForge → Samples** 导入 `InMemoryHealth`。在空 GameObject 上添加 `InMemoryHealthSample`，进入 Play Mode 即可从 Inspector 读取生命值和活动效应数。源码在包内 `Samples~/InMemoryHealth/InMemoryHealthSample.cs`。

这个样例很适合做第一步接入。场上只有一个初始生命为 100 的目标，`Replay` 在内存创建一条 `sample.fixed-damage` 配置，持续 2 秒，每秒造成 10 点伤害。`Replay` 在同一处装配服务和处理初始化失败。

```csharp wrap title="InMemoryHealthSample.Replay · 组装并创建"
m_runtime = new RuneForgeRuntime();
var context = new RuneForgeRuntimeContext
{
    Scope = scope,
    Targets = m_world,
    Calculate = CalculateFixedValue,
    Applier = m_world,
    HomeFactionMask = 1,
    AwayFactionMask = 2,
    IsContextValid = IsContextValid,
    LogError = OnRuntimeError
};
if (!m_runtime.Initialize(m_asset, context, out string error)
    || !m_runtime.Create("sample.fixed-damage", transform.position, Quaternion.identity,
        default(CombatEntityRef), m_time, out m_handle, out error))
{
    m_status = error;
    ReleaseRuntime();
    return;
}
```

沿着这次伤害看，宿主只要接通三件事。`Targets` 交出本场角色的身份、位置、阵营和生命快照，让框架能选中目标。`Calculate` 将请求转换为伤害结果。`Applier` 才真正修改角色的生命，并返回实际变化量。样例把第一和第三件事放在同一个 `SampleWorld` 中，生命提交的核心只有下面几行。

```csharp wrap title="InMemoryHealthSample.SampleWorld.Apply · 宿主提交生命变化"
long before = Health;
long amount = request.Result.Amount;
Health += request.Result.Kind == CombatEffectKind.Healing
    ? Math.Min(100 - Health, amount) : -Math.Min(Health, amount);
m_revision++;
return EffectApplyResult.Success(Health - before);
```

例如只剩 3 点生命的目标承受 10 点伤害，宿主回报实际变化 −3。接入已有项目时，替换此处的目标查询、计算和提交实现，同一条配置仍由 RuneForge 选择目标并调度。纯 `Slow` 条目只需本场有效的目标源，`Stun` 条目还需要控制服务。`RuneForgeFactory.Initialize` 会按整份资产里出现的类型检查所需能力。

每帧要把同一只战斗时钟的**增量和当前时刻**同时传入。样例的 `Update` 从 `Time.deltaTime` 累加 `m_time`，再调用 `m_runtime.OnUpdate(deltaTime, m_time)`。按样例 README 的对照值，创建返回时生命为 **90**，第 1 秒为 **80**，第 2 秒为 **70**，随后 `Active Effects` 为 0、`Status` 为 `Finished`。创建时就有第一次结算，正是第一章里零时间增量推进的结果。

接入正式战斗时，暂停逻辑和传入的时钟保持一致，胜负确定时调用 `OnBattleEnd()`，退出时调用 `OnDestroy(RuneForgeDestroyReason.BattleExit)`。这个最小样例则在组件禁用或销毁时用 `ManualStop` 释放运行时和临时资产。播放中可通过组件菜单 **Replay Sample** 创建新的目标域并从 100 点生命重新开始。

## 四、沿着眩晕源码扩展一种效应类型

把冰印从 20% 改为 10%，在工坊加一条 `Slow` 配置即可。要实现“获得状态时立即打断动作，并在接下来的两秒禁止主动操作”，则需要定义一种行为。包里已经有一个完整实现 `Stun`。下面沿着它说明新增一种**持续目标状态**时，包作者和游戏项目各自要写哪部分代码。

### 先定义能保存、能校验、能在工坊新建的条目

`Runtime/Configuration/RuneForgeEntry.cs` 给 `RuneForgeLogicType.Stun` 分配了稳定的序列化值 `7`。时长、寿命和重施都复用 `RuneForgeEntry` 现有字段。`RuneForgeAssetValidator.ValidateEntry` 把眩晕送入目标状态校验，那里要求每次一层、限制为一层，并排除叠层策略。工坊的默认模板直接给出一组合法参数。

```csharp wrap title="Editor/EffectEditors/RuneForgeStunEditor.cs · 新建条目的模板节选"
new RuneForgeEntry
{
    Key = "Stun", EffectType = RuneForgeLogicType.Stun, Duration = 2,
    State = new RuneForgeStateSettings
    {
        Lifetime = RuneForgeLifetime.Finite, Reapply = RuneForgeReapply.Refresh,
        MaxStacks = 1, Dispellable = true, Polarity = RuneForgePolarity.Harmful
    }
}
```

`RuneForgeStunEditor.DrawEffectFields` 调用通用的 `DrawTargetState` 和 `DrawAttributes`。`RuneForgeEditorFactory` 的字典将 `RuneForgeLogicType.Stun` 映射到 `new RuneForgeStunEditor()`，`GetTemplates()` 再从这些编辑器收集新建菜单。给包增加类型时，要分配新的枚举值，保留旧资产里已有的值。确实需要新参数时，再为 `RuneForgeEntry` 补默认值、深复制和校验，同时让工坊能编辑它。

### 运行时怎样把持续状态和一次性动作分开

`RuneForgeFactory.Initialize` 遇到 `Stun` 会先检查 `context.StunService`，再检查同场目标源。`CreateTarget` 的构造分支是 `return new RuneForgeStun(handle, runtime, entry, source);`。至此，通用的目标校验、句柄分配、同组重施和战场清理都已经可以复用。类型需要定义的是自己生效和结束的语义。

```csharp wrap title="Runtime/Effects/RuneForgeStun.cs · 状态提交与刷新节选"
void IRuneForgeTargetState.Commit(double now, int stacks)
{
    Renew(m_definition, now);
    m_committed = true;
    MarkApplied();
    m_runtime.TargetStateChanged(TargetKey);
}

private void Renew(RuneForgeEntry entry, double now)
{
    m_definition = entry;
    m_expireAt = entry.State.Lifetime == RuneForgeLifetime.Permanent
        ? double.PositiveInfinity : now + entry.Duration;
}
```

首次 `Commit` 保存到期时刻，并通知运行时目标状态已变化。刷新走 `Reapply`，它复核目标仍有效、宿主仍接受眩晕，再调用同一个 `Renew(entry, now)`。调度器随后通过 `IRuneForgeAppliedState.OnApplied` 把本次施加模式交还给类型。这才是调用游戏动作的地方。

```csharp wrap title="RuneForgeStun · 首次打断与刷新"
void IRuneForgeAppliedState.OnApplied(RuneForgeApplyMode mode)
{
    if (mode == RuneForgeApplyMode.Refreshed) return;
    RunTrigger(RuneForgeTriggerSource.Acquired,
        () => RecordReceipt(m_runtime.StunService.Interrupt(TargetKey.Value)));
}
```

宿主实现的 `IRuneForgeStunService` 只提供 `CanApply(target)` 和 `Interrupt(target)`。前者检查该角色能否承接控制，后者打断角色当前的自主移动或施法并返回回执。接下来两秒，技能系统可以通过只读接口的 `IsStunned(target)` 决定能否接受下一次主动输入。运行时查询会检查目标身上仍有效的 `RuneForgeStun`。到期时，实例经 `CompleteNaturally` 清理，下次查询即可放行。宿主因此只需维护自己的动作状态机，眩晕的截止时刻只有一个所有者。

我在测试工程里接入一个记录 `Interrupt` 次数和目标的控制服务。缺少这个服务时，带眩晕条目的资产在初始化阶段返回错误。接通后，第 0 秒施加、第 1 秒刷新，两次返回同一句柄，到期时刻从 2 推到 3。第 2 秒 `IsStunned` 仍为真，自主速度为 0。第 3 秒恢复为 5。整个过程中，控制服务只收到 **一次**针对该角色的打断。

### 开发下一个类型时怎样判断改动是否完整

| 检查位置 | 包作者需要落实的行为 |
| --- | --- |
| 条目与工坊 | 明确哪些参数沿用现有字段，哪些需要新增。使新建模板、序列化值、深复制和校验一致，在 `RuneForgeEditorFactory` 登记面板 |
| 状态与运行时工厂 | 在 `RuneForgeFactory.CreateTarget` 登记构造路径。为持续状态实现 `IRuneForgeTargetState` 的首次提交、重施、到期和快照。需要新的宿主能力时，在初始化阶段检查 |
| 业务接入与验收 | 需要让游戏读取新状态时，参考 `IRuneForgeReadOnlyRuntime.IsStunned` 接通查询。要触发真实动作时，定义只暴露所需方法的接口。在工坊保存一条配置，再从公开 `Apply` 入口检查首次施加、重复施加、解除和宿主动作次数 |

这也是 RuneForge 的可扩展边界。项目能按接口替换动作服务和表现播放器。新增一种通用行为需要发布包含枚举、校验器、运行时工厂和编辑器映射的新版包。包作者要同步维护这些入口，也能从这些入口逐项审查一项新机制是否完整。

## 五、双战场实测与跨项目复用

### 两个战场使用同一条冰印会发生什么

同一份 `RuneForgeAsset` 可以传给两个运行时。要验证它们互相独立，最容易暴露错误的情形是**两场的角色编号相同，连本场实例编号也相同**。如果停止操作只检查实例编号，A 场的冰印句柄就可能误停 B 场同编号的冰印。

```csharp wrap title="Runtime/Core/RuneForgeRuntime.cs · Stop"
public bool Stop(RuneForgeHandle handle)
{
    if (handle.SystemId != m_systemId ||
        !m_instances.TryGetValue(handle.InstanceId, out var instance)) return false;
    bool changed = instance.Dispose(RuneForgeDestroyReason.ManualStop);
    SweepEnded();
    return changed;
}
```

每个运行时都有独立的 `m_systemId`，句柄通过 **SystemId 和 InstanceId** 定位实例。目标键解决的是另一个问题，它包含 **Scope、Id 和 Generation**。`IsTargetValid` 先校验场次，再复核代际和目标是否仍然存活。两个战场可以同时拥有编号 1 的角色。若单场内部还会复用角色编号，宿主要在移除时调用 `NotifyTargetRemoved` 或提供正确的 `TargetGeneration`。

**实验设置。** 在 Unity 2022.3.62f3c1 的 EditMode 中把同一个 `FrostField.asset` 对象传给 A、B 两个 `RuneForgeRuntime`，目标源分别使用作用域 41 和 42。两边都让角色 1 在各自第 0 秒直接获得 `state.mark`，仅观察冰印本身的寿命。两边的基础速度都是 5。以下断言摘自测试工程的 `FrostFieldTests.TwoBattles_SharedAssetKeepsHandlesClocksAndCleanupIndependent`。

```csharp wrap title="FrostFieldTests · 相同的本场编号与不同的运行时"
var markA = ApplyState(battleA, Mark, targetA, 0);
var markB = ApplyState(battleB, Mark, targetB, 0);
Assert.AreEqual(markA.InstanceId, markB.InstanceId);
Assert.AreNotEqual(markA.SystemId, markB.SystemId);
Assert.IsFalse(battleB.Stop(markA));
```

`ApplyState` 是测试中的小函数，通过正常的 `battle.Apply` 施加指定条目，检查逐目标结果为 `Active`，再取回句柄。测试还把 A 的完整目标键传给 B 的 `Apply`，逐目标回执返回 `InvalidTarget`。两场各自持有的冰印仍然有效。

| 操作 | A 场 | B 场 |
| --- | --- | --- |
| 两场各自施加冰印，再向 B 传 A 的句柄与目标键 | 冰印有效，移速 4 | `Stop` 返回 `false`，错误目标被拒绝，自己的移速仍为 4 |
| 只推进 A 到 1 秒 | 战斗时钟为 1 | 战斗时钟仍为 0 |
| A 结束战斗并销毁运行时 | `IsDestroyed` 为真，活动数为 0 | 战斗仍在进行，活动数为 1 |
| 单独推进 B 到 1.5 秒，再推进到 2 秒 | 已销毁 | 1.5 秒冰印有效，移速 4。2 秒冰印到期，活动数为 0，移速 5 |

```csharp wrap title="FrostFieldTests · A 销毁后继续推进 B"
battleA.OnBattleEnd();
battleA.OnDestroy(RuneForgeDestroyReason.BattleExit);
// … 核对 A 已销毁、B 仍有一个活动实例。
battleB.OnUpdate(1.5f, 1.5f);
Assert.IsTrue(battleB.IsActive(markB));
Assert.AreEqual(4, battleB.EvaluateAutonomousSpeed(targetB, 5), 1e-6);
battleB.OnUpdate(.5f, 2);
Assert.IsFalse(battleB.IsActive(markB));
Assert.AreEqual(0, battleB.ActiveCount);
Assert.AreEqual(5, battleB.EvaluateAutonomousSpeed(targetB, 5), 1e-6);
```

这次由 UPilot 调用 Unity Test Framework 运行 `RuneForgeArticle.FrostFieldTests`，**10 项通过，0 项失败，0 项跳过**。其中五项覆盖重施策略，三项覆盖自然到期、手动停止和联动来源，另两项分别验证眩晕刷新与双战场隔离。运行器已完成清理。

### 换一个项目，需要带走哪些东西

双战场实验验证的是**同一进程内，多场战斗可共享配置并独立运行**。换一个 Unity 项目，复用的基础是包定义的接口。工坊、调度器、类型行为和语义相同的配置条目都可以沿用。新项目仍需把自己的对象身份、时钟、阵营和资源映射接到这些接口上。工坊也留有项目入口，`RuneForgeEditorIntegration.AttributeKeys` 可以提供本项目的属性目录，`ValidateReferences` 可以接入资源检查。这样同一版 UPM 能服务多个项目，各自的属性表和表现资源由各自维护。

| 遇到的需求 | 改动放在哪里 | 接入时怎样验收 |
| --- | --- | --- |
| 冰印强度改为 10%，或者只让某种技能命中后授予它 | 强度放在项目的 `Slow` 配置，命中条件和施加时机放在该技能 | 工坊检查条目，命中后从角色只读接口读取移速 |
| 更换角色对象池、时钟、动作系统或特效播放器 | 在项目的 `RuneForgeRuntimeContext` 接入目标源、代际、服务和表现适配器。项目专用的属性名和资源引用也在此项目校验 | 用真实角色做一次施加、暂停、退出和编号复用。多场共享底层播放器时，把停止和清理限制在本场拥有的表现句柄内 |
| 新机制有独立寿命、重施语义，且多个玩法或项目都要使用 | 在 RuneForge 增加通用效应类型和工坊面板，项目负责提供真实动作 | 用包的公开入口验证类型语义，再用项目动作或资源核对实际结果 |

如果产品要求角色换场后**继承某个 Buff 的剩余时间**，还需要在游戏的换场或存档流程中定义要保留的数据，并在新场用新的目标身份重建状态。本文的双战场实验检验了并行使用和独立清理。对于有多个技能、区域或道具共用同一批状态规则的项目，我会选用这种框架。团队可以给已有类型增加几十条配置，让技能、区域和道具共用同一套生命周期。真正引入一种新的行为时，再承担一次运行时和工坊的开发成本。
