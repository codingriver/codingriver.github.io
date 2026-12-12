---
title: "Unity 弹道系统的 UPM 包设计浅谈"
date: "2026-12-12"
categories:
  - u3d
tags:
  - Unity
  - CSharp
  - UPM
  - 弹道系统
---

# Unity 弹道系统的 UPM 包设计浅谈

弹道编辑器里有个「伤害类型：真实」的例子。给靶标留 30 点血，把模拟伤害设成 50，发一枚弹体。飞行结束，窗口里留下了一条很有意思的记录：**终点范围伤害，计算 50，扣血 30**。

![Unity 弹道编辑器的伤害记录，350 毫秒时计算 50、扣血 30](image/Unity-Projectile-UPM-packaging/preview-damage.png)

弹道飞到终点时，编辑器里并没有游戏的怪物、护盾组件或战斗管理器。它怎么知道打中了谁？那 30 点血又是谁扣的？要看 Projectile 这个 UPM 包跟游戏业务是怎么分开的，从这两个数字入手比从目录树入手容易。

[上一篇讲了怎么在编辑器里配轨迹、发射组和接力](Unity-Projectile-system-design.md)。这次沿用同一版 Projectile `0.1.0`（`9407f9a`），在 Unity `2022.3.62f3c1` 里把这份攻击配置拿到另一个工程，给命中的角色加了 40 点护盾。

## 壹、 靶子的血是谁扣的

打开预览窗口的 `StartRulesPreview`，能看到编辑器创建了一个临时 GameObject，挂的就是游戏运行时也用的 `ProjectileAttackRunner`。接下来这行初始化把编辑器自己的东西交了进去。

```csharp
m_previewRunner.Initialize(m_ruleProviders, m_ruleProviders.Calculate, m_ruleProviders);
```

第一次见这行，容易以为首尾两个参数填重复了。看一下方法签名，它们的身份其实不同：

| 参数 | 预览窗口交进来的东西 |
| --- | --- |
| `IProjectileTargetProvider` | 靶标列表，也提供 CombatCore 查询所需的目标源。靶标能给出 ID、世界坐标、半径、阵营和存活状态。 |
| `CombatCalculateDelegate` | 一个计算函数。它检查来源和目标，从面板读取预设值，本轮给出 50。 |
| `IProjectileDamageApplier` | 一个能修改预览靶标的对象。用目标 ID 找到那只靶子，最多扣掉它现有的血。 |

编辑器用一个 `PreviewRuleProviders` 把这几件小事都做了。开始播放时，窗口从靶标布局复制一份目标数据，`CurrentHp` 就在这个播放副本上。找到目标并检查攻击者身份以后，真正改血的代码只有三行：

```csharp
long actualDamage = System.Math.Min(target.CurrentHp, System.Math.Max(0L, request.Damage));
target.CurrentHp -= actualDamage;
return ProjectileDamageApplyResult.Success(actualDamage);
```

这轮实际选中的是目标 2。攻击记录里的 `TargetHpBefore` 为 30，`TargetHpAfter` 为 0。下一次按播放可以用同样的初始生命再来一遍。**预览靶标的扣血代码很适合随包交付**：靶子是工具自己建的，改动的也是工具自己的数据。把这三行拿去直接改正式角色的 HP，就会绕过角色身上的护盾，也不会自动走进游戏已有的死亡处理。[预览目标、计算与扣血](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Preview/Targeting/ProjectileGameplayPreviewWindow.Rules.cs#L120)

## 贰、 哪些规则值得一起搬走

我会先看一个改动需要知道些什么。把一枚弹体改成先升高再俯冲，需要知道飞行阶段、接点和时间，完全用不到角色还有几层盾。反过来，给怪物加一个免死效果，需要知道角色已经承受了什么伤害、这次能不能死亡，用不到弹体走的是直线还是曲线。代码分开放以后，这两个需求就可以各改一处。

最容易切错的是两者中间的**目标选择和命中**。游戏有完整的单位列表，却不知道某枚弹体此刻在执行路径接触还是终点范围结算。弹道知道范围和时机，却不应该去某个游戏单例里翻怪物。Projectile 在这里要的是一个能提供候选目标的宿主。宿主把自身单位映射为快照，由查询流程按本次配置筛选；提前在目标源里把“当前角色没锁定的怪”统统删掉，终点范围攻击就可能漏人。[目标提供者契约](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/Targeting/ProjectileTargetProvider.cs#L97) · [范围查询与效果处理](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileDamageProcessor.cs)

按这个办法拆，这个包里几类东西的去向很明确：

| 放在哪里 | Projectile 的取舍 |
| --- | --- |
| 包内 Runtime | 轨迹求值、分段、发射顺序、接力、接触和结束结算的触发时机随包走。它们共同解释一份弹道配置，编辑器与游戏需要得到相同的执行结果。 |
| 包定义输入，项目提供实现 | 包需要目标身份、位置、阵营，也需要一个算数值的函数和一个提交结果的入口。项目可以从 GameObject、ECS 或自己的单位表提供这些数据。 |
| 包内 Editor 和 Samples | 编辑器工作场景、预览靶、通用素材和最小接入示例都可以随包。接入方装完就能调轨迹和查命中，工具内部可以维护自己的临时状态。 |
| 消费项目 | 正式角色、属性和公式、护盾、免死与死亡流程留在游戏里。某个技能的正式 Prefab、角色特效、资源地址和加载方式，也由持有它们的项目维护。 |

这里还有个细节：**倍率也有两头**。Projectile 的配置能描述接触倍率、结束倍率和某个阶段是否允许暴击；处理器会把这些参数带进计算请求。项目自己的攻击属性怎么读、暴击怎么算、武器修正怎么合进去，由宿主公式解释。把所有倍率都从配置里剥掉，会让策划失去给同一枚弹体的不同阶段配不同效果的能力；把整套角色公式搬进来，又会把包绑在一个游戏上。[结算阶段怎样构造计算请求](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileDamageProcessor.cs#L387)

## 叁、 顺着一次命中走到生命组件

「伤害类型：真实」这份 Prefab 发一枚直线弹，使用半径 0.5 的终点范围结算，沿途接触关闭。启动前，宿主给 Runner 接上目标源、公式和提交实现，再用 `ProjectileAttackCommand.TryCreate` 把配置、筛选条件、攻击来源和发射请求组起来。Runner 接受命令后，这次攻击就有了自己的会话。[示例配置来源](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Examples/ProjectileGameplayPreviewCatalog.cs#L835) · [Runner 启动入口](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileAttackRunner.cs#L93)

下图只画本例成功命中后的调用顺序。查询或提交还可能返回目标死亡、目标消失等结果。

```mermaid
sequenceDiagram
    participant P as Projectile
    participant C as CombatCore
    participant H as 宿主
    participant V as 观察面板
    P->>C: 按终点范围查询
    C->>H: 读取目标快照
    H-->>C: 身份、位置、阵营、状态
    C-->>P: 选中的目标
    P->>C: Calculate
    C->>H: 调用计算委托
    H-->>C: 计算值 50
    C-->>P: 返回计算结果
    P-->>V: DamageProduced
    P->>C: Apply
    C->>H: 经提交适配器调用 Applier
    H-->>C: 生命变化、护盾吸收
    C-->>P: 返回提交结果
    P-->>V: DamageApplied
```

观察伤害最有用的位置有两个。处理器先调用 `executor.Calculate`。得到有效结果后发出 `DamageProduced`，这时公式给出的 50 已经确定，角色生命还没写。接着处理器再检查会话和结算条件，才会调用 `executor.Apply`。中间这一道检查很实际：监听器本身就可能导致攻击被取消。

真正跨过包边界的是 `ProjectileCombatSubmission`。它实现 CombatCore 的 `IHealthEffectApplier`，把通用请求里的来源、目标、计算量和伤害类型转成 `ProjectileDamageApplyRequest`，交给宿主的 `Apply`。宿主成功提交后，Runner 才能对外报告 `DamageApplied`。因此，飘字可以显示算出的 50，战报可以记录实际扣血 30。若在飘字监听器里顺手再调一次角色扣血，就多出了一条生命写入路径。[计算、通知与提交的顺序](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileDamageProcessor.cs#L410) · [提交适配器](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileCombatSubmission.cs)

## 肆、 给同一枚弹体换一个有盾的角色

为了试一试这条边界，我另外建了一个 Unity 工程，只在 manifest 里直接声明 Projectile 和 CombatCore。把刚才用的 `Rules_TrueDamage.prefab` 连同它实际引用的模型、材质、贴图、受击 Prefab 和各自的 `.meta` 拷过去。这里有个很实际的迁移成本：**弹道配置的执行语义可以跨项目复用，Prefab 上引用的那份美术资源仍得跟过去，或者在新项目重新指定。**

测试宿主只有一个敌对目标，ID 为 2，生命 30，放在世界坐标 `(5, 0, 0)`。下面是新工程启动一轮攻击的代码节选。此处的 `config` 是场景里的 Prefab 实例，已通过 `TryInitializeRuntime` 初始化。射手 ID 和阵营都取 1，原始目标 ID 取 2。

```csharp
runner.Initialize(host, host.Calculate, host);
if (!config.TryResolveTargetFilter(1, 1, 2, out var filter, out var reason))
    throw new InvalidOperationException(reason.ToString());

var combat = new ProjectileCombatInput(1, 1, 2);
var emission = new ProjectileEmissionRequest(config.transform, host.End, Quaternion.identity);
if (!ProjectileAttackCommand.TryCreate(config, filter, combat, emission,
        out var command, out _, out string error))
    throw new InvalidOperationException(error);

var attack = runner.StartAttack(command);
if (!attack.IsStarted)
    throw new InvalidOperationException(attack.Error);
```

这里的公式返回本轮约定的伤害。给角色加盾，只需改宿主的 `Apply`，先消耗护盾，再消耗生命。`Hp` 和 `Shield` 都属于测试角色：

```csharp
public ProjectileDamageApplyResult Apply(in ProjectileDamageApplyRequest request)
{
    long absorbed = Math.Min(Shield, request.Damage);
    Shield -= absorbed;

    long lost = Math.Min(Hp, request.Damage - absorbed);
    Hp -= lost;
    return ProjectileDamageApplyResult.SuccessActual(-lost, absorbed);
}
```

返回值里 `HealthDelta` 有正负号，生命减少 10 就回传 −10；`ShieldAbsorbed` 单独记 40。对这次伤害，`AppliedDamage` 是实际扣掉的 10。要做“盾挡了多少”的统计，直接读吸收量即可。如果用“计算值减实际扣血”反推护盾，第一轮没有护盾，也会把 20 点溢出伤害误算成吸收。[提交结果的字段和构造方法](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileAttackRuntimeTypes.cs#L695)

下面四轮各自从满血 30 开始，使用同一份 Prefab、同一起点与终点。手动驱动每次推进 0.05 秒。最后一轮在第一次推进后调用 `CancelAll()`。

| 本轮输入 | 发射 / 到达 | 公式 / 提交次数 | 盾吸收 | 剩余 HP / 盾 |
| --- | --- | --- | --- | --- |
| 伤害 50，无盾 | 1 / 1 | 1 / 1 | 0 | 0 / 0 |
| 伤害 10，无盾 | 1 / 1 | 1 / 1 | 0 | 20 / 0 |
| 伤害 50，护盾 40 | 1 / 1 | 1 / 1 | 40 | 20 / 0 |
| 伤害 50，护盾 40，提前取消 | 1 / 0 | 0 / 0 | — | 30 / 40 |

前三轮的 `Finished` 观察记录完全一致，都是 **0.350 秒到达 (5, 0, 0)**。第二轮和第三轮甚至剩下同样多的血，可一个是公式只算了 10，另一个是公式算了 50、盾挡了 40。第四轮在 0.050 秒结束，弹体停在 `(0.714, 0, 0)`，Runner 报告 `Cancelled`。这个案例只在终点结算，所以取消时宿主的计算函数和生命写入都还没有被调用。

跨项目复用给开发省下的工作，在这四行里就能看出来。加护盾的人只写了宿主的提交方法；调数值的人可以保持场上的轨迹不动；排查弹体提前结束时，也可以先看发射、到达和提交次数，确定要不要进生命组件打断点。至于正式游戏里的护盾优先级和死亡回调，仍要回到持有这些状态的项目里验证。

## 伍、 装到另一个工程，边界还在不在

新工程里直接安装的两个包都是 `0.1.0`。这次通过本地 `file:` 引用接入，Projectile 固定在 `9407f9a`，CombatCore 为 `b0182a5`。打开 UPM 的锁文件，还能看到由 Projectile 引入的 Splines `2.8.1` 和 Mathematics `1.2.6`。因此，“只想让一个小球飞一下”和“UPM 要解析哪些依赖”是两个不同的问题。

```mermaid
flowchart TD
    Game["消费项目 · 角色和技能"] --> Run["Projectile.Runtime"]
    Ed["Projectile.Editor"] --> Run
    Game --> Core["CombatCore.Runtime · 外部包"]
    Run --> Core
    Run --> Vfx["Vfx.Runtime · 同包程序集"]
    Run --> Math["Unity.Splines / Unity.Mathematics"]
```

*箭头表示代码引用，只列与接入有关的依赖。* `CodingRiver.Vfx.Runtime` 虽然单独编译，源码随 Projectile 交付。Editor 程序集限定在 Editor 平台，可以引用 Runtime；Runtime 的引用清单里没有游戏的角色程序集。宿主在运行时收到回调，是因为它把实现交给了 Runner。这个回调不要求包在编译时引用游戏代码。[包清单](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/package.json) · [Runtime 程序集](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/CodingRiver.Projectile.Runtime.asmdef) · [Editor 程序集](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/CodingRiver.Projectile.Editor.asmdef)

资源也有类似的问题。随包交付的预览场景有稳定的 Unity 资源路径，前缀是 `Packages/io.github.codingriver.projectile/`。确实要访问磁盘文件时，编辑器通过 `PackageInfo.FindForAssetPath` 找到注册包，再从 `resolvedPath` 取得实际位置。这样工具既能读本地开发包，也能读包缓存里的场景。项目自己的技能配置则存到 `Assets`，项目可以独立修改并提交。[编辑器的资源路径](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/ProjectileEditorPaths.cs)

最后在这个工程里单独试了 `BasicMotion`。通过 Package Manager 的 Sample API 能枚举到 `BasicMotion` 和一个多登记的 `BasicMotion.meta` 条目。导入前者，给空物体挂上 `BasicMotionSample`，进 Play Mode 就能运行。示例自己创建弹体、用手动驱动推进，并在到达回调里释放对象。这条调用路径连目标源都用不到。[最小示例源码](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Samples~/BasicMotion/BasicMotionSample.cs)

![BasicMotion 在独立工程中沿 X 轴前进，2 秒到达 5 个单位](image/Unity-Projectile-UPM-packaging/basic-motion.gif)

*动图按独立工程的 Play Mode 记录绘制。每隔 0.05 秒读取组件的 Current Position 和 Status，1.00 秒时 X 为 2.5，2.00 秒时 X 为 5，状态变为 Arrived。示例使用 Scene Gizmos 显示标记，在 Game 视图里看不到这个点。*

如果下一个项目只需要运动，到这一步就够了。如果还要处理选敌、命中和角色受伤，则按前面的案例提供目标源、计算函数和提交入口。把两条路径分开验一遍，比只看包仓库能否编译更能说明接入工作量。

## 陆、 回头看，源码里用了哪些设计模式

**策略模式**最容易从实验认出来。Runner 接受 `CombatCalculateDelegate`，预览提供读面板预设值的函数，消费项目可以提供读角色属性的公式。弹道知道什么时候该算，以及要把哪些参数带上。要换算法，只需换传进来的实现。

**适配器模式**落在 `ProjectileCombatSubmission` 上。CombatCore 的执行器按 `IHealthEffectApplier` 提交，游戏接入 Projectile 时实现的却是 `IProjectileDamageApplier`。适配器负责请求转换，也把生命变化、护盾吸收和提交状态送回执行器。上例里那 40 点吸收能跨过两套接口传回来，就经过了这里。[适配器源码](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileCombatSubmission.cs)

**观察者模式**让面板可以旁听同一轮攻击。窗口订阅 `DamageProduced`、`DamageApplied` 和 `Completed`，依次记计算值、扣血和整轮结果。需要监听配置里命名的事件时，还有每个 Runner 自己持有的 `ProjectileEventHub`；订阅返回的 `IDisposable` 可用于解绑。统计和表现都能各取所需。[Runner 的事件](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileAttackRunner.cs#L63) · [事件订阅实现](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileEventHub.cs)

**外观模式**可以从游戏侧看 `ProjectileAttackRunner`。初始化、启动、拿句柄、取消，已经足以管理一次释放。发射器内部怎样借出对象、攻击会话怎样汇总各枚弹体，留在入口后面。要取消指定释放，可以传它的句柄；本次测试每轮只有一次释放，直接用了 `CancelAll()`。[Runner 与攻击会话](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileAttackRunner.cs)

**对象池模式**解决的是另一件事。Runner 重复启动攻击，会向 `ProjectileClassPool<ProjectileAttackSession>` 租用会话。池里的对象可以再次借出，每次借出都会换一个代数。归还时要同时对上池、借用状态和代数，上一轮留下的旧租约无法归还新一轮正在使用的会话。[租约与归还检查](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Pooling/ProjectileClassPool.cs)

下次碰到“这个功能要不要塞进弹道包”，我会用一个小改动作判断：把直线改成分段飞行，应该动弹道；把扣血顺序改成先扣盾，应该动角色；想在面板上看到盾挡了多少，读提交结果就够了。三个需求各有落点，这个包拿到第二个项目时才真正省事。
