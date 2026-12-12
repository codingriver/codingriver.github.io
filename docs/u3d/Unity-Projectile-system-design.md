---
title: "Unity 弹道系统的设计与实现：轨迹、发射编排与可视化编辑器"
date: "2026-12-11"
categories:
  - u3d
tags:
  - Unity
  - CSharp
  - 弹道系统
  - 编辑器扩展
---

# Unity 弹道系统的设计与实现：轨迹、发射编排与可视化编辑器

一枚弹体抬升、掠行、俯冲，应该创建几枚弹体？一批弹体落在同一个圆环里，怎样让齐射变成依次铺开？如果第一枚升空后还要继续飞一段，再从空中向四方分裂，哪个“到达”才应该计算伤害？

在 CodingRiver Projectile 里，这三种效果分别从运动路径、发射器、发射组入手。最容易混淆的是“段”：一条飞行路径可以分三段，一次技能也可以分三阶段。前者给一个运动组件求位置，后者调度具有依赖关系的发射任务。**阶段数、弹体数和命中次数可以各不相同。**

下文用 Unity `2022.3.62f3c1` 的独立测试工程实播，代码固定到 Projectile 的 `9407f9a`。秒数取自预览驱动的逻辑时钟，动图由固定机位的 Unity Scene 窗口逐帧采集。为方便观察，部分画面叠加了按实测世界坐标投影的轨迹线、当前位置和发射编号。源码仓库为私有，文中给出了关键代码节选；有访问权限的读者可以跟随链接查看完整上下文。[本次使用的源码](https://github.com/codingriver/projectile/tree/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294)

## 壹、 从弹道编辑器找到该修改的对象

在 Unity 中按 **F7**，或者打开 **Tools → 弹道编辑器**。第一次使用案例时，从工具菜单生成案例库，再从窗口顶部的「案例库」选取示例。以下图中的“原弹续飞后四散”为例，左侧已经给出了最有用的信息：A 一批一枚，B 承接一枚、新发零枚，C 一批四枚。点击各组可以查看各自的设置；选「公共起点与落点」则回到整组共用的输入。[菜单与案例分组](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Window/ProjectileGameplayPreviewWindow.Menu.cs) · [案例资源生成](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Examples/ProjectileGameplayPreviewBuilder.cs)

![弹道编辑器打开原弹续飞后四散，左栏列出 A、B、C 三个发射组及承接数量](image/Unity-Projectile-system-design/workbench.png)

*图 1　编辑器实截。顶部工具栏负责播放、暂停和重播；左侧树既能选中公共输入，也能查看每个组成员。B 行的“承接 1 枚／新发 0 枚”是理解这个案例的入口。*

| 在编辑器中想做的事 | 对应的对象 | 写进配置的内容 |
| --- | --- | --- |
| 调高一条弧线，或者让弹体经过指定节点 | `ProjectileMotion` | 轨迹类型、形状、起终点偏移、飞行时间或速度 |
| 同样的运动模板发八枚，落在一个环带里 | `ProjectileEmitter` | 数量、起点布局、落点采样、顺序、发射节奏 |
| 前一枚到达后在它的终点再发一批 | `ProjectileEmitterGroup` | 来源组、等待条件、来源与后续弹体的数量映射 |
| 将整次释放接入游戏的目标和生命值流程 | `ProjectileAttackConfig`、Runner 与会话 | Prefab 保存可复用配置；每次启动建立攻击身份、接收事件并汇总结果 |

一枚独立运动也可以单独使用。包自带的 `BasicMotion` 在空场景中创建一个运动组件，绑定手动驱动，给出起点和终点，再用 `Advance(Time.deltaTime)` 推进。示例让物体两秒沿 X 轴移动五个单位，结果回调取得实际终点。制作一个只需移动到目标位置的视觉对象，到这一层就够了。[最小可运行示例](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Samples~/BasicMotion/BasicMotionSample.cs)

## 贰、 一枚弹体怎么飞

### 1. 按想控制的量选择轨迹

| 画面要求 | 可用方式 | 调整时观察什么 |
| --- | --- | --- |
| 保持直线，或在固定起终点间拱起 | 直线、直线变速、数学抛物线、高度曲线、正弦弧线 | 起终点相同，弧高和到达时间可以分别调整 |
| 调整离开起点和进入终点的形状 | 二次／三次贝塞尔、可变阶贝塞尔、Unity Splines 手绘样条 | 控制点会牵引曲线；中间控制点通常在轨迹之外 |
| 要求弹体经过指定位置 | 平滑途经路径 | 移动一个途经节点后，轨迹仍应通过该节点 |
| 制作具有特定轮廓的魔法效果 | 波浪、回旋、螺旋、链式折线、环绕命中 | 同时从侧面和俯视观察，分辨高度变化与横向位移 |
| 对移动目标持续响应 | 简单追踪、限速转向、弧线起步后追踪、比例追踪 | 将模拟目标移到路径侧方，观察弹体在途中怎样改变朝向 |

![同一观察机位下四个轨迹示例的 Scene 实拍，含直线、贝塞尔、空间样条和转向追踪](image/Unity-Projectile-system-design/paths.png)

*图 2　从四次独立播放各取一帧。细线表示已走过的路径，直线与转弯的差别应结合发射起点和目标位置一起看。*

固定抛物线是理解求值层的一个短例子。源码先在两个世界坐标之间插值，再沿世界上方向叠加拱高。下面是 `EvaluatePolynomialParabola` 的方法体：

```csharp
Vector3 position = Vector3.Lerp(startPosition, endPosition, moveT);
float heightT = 4.0f * rawT * (1.0f - rawT);
position += Vector3.up * heightT * height;
return position;
```

当 `rawT` 为 0 或 1 时，额外高度为零；当它为 0.5 时，额外高度等于配置的 `height`。如果起终点本来就有高度差，额外拱高叠加在当时的连线位置上，世界坐标中的最高点还取决于两端高度。美术要能拖动中段让弹体从柱子一侧绕过时，改用控制点或手绘样条更直接；必须穿过三扇门时，途经点更容易验收。[基础轨迹求值](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectileMotion.Basic.cs) · [路径模式与接点](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectileSegmentedPath.cs) · [内置轨迹选择](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectileMotion.cs)

### 2. 固定落点和活动目标的输入不同

固定落点路径可以在启动时准备几何。手绘样条将归一化形状按本次首尾距离等比缩放，因此同一条拱线拉长时，横向与高度偏移也会跟着变化。追踪案例则绑定活动目标，运行时会继续观察目标位置。要验证这个差异，可以在编辑器中给模拟目标设置移动，再重播固定曲线与转向追踪两种案例：前者仍沿准备好的路径飞，后者的后续走向会随目标改变。[手绘样条的准备过程](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectilePointPathUtility.CustomCurve.cs) · [追踪模式案例](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Examples/ProjectileGameplayPreviewCatalog.cs)

## 叁、 一次飞行怎样拼出抬升、掠行和俯冲

在「飞行路径 → 分段组合」里选“俯冲：抬升掠行后垂直下降”。原案例发八枚。为了看清单枚如何换段，本次只把预览实例的发射数量改为一枚，保留预设的三段路径和计时。

![一枚弹体抬升到高处，掠过落点上方，再沿最后一段俯冲的 Unity Scene 动图](image/Unity-Projectile-system-design/dive.gif)

*图 3　单弹俯冲。掠行段结束时，弹体已经到了落点上方，但它仍有最后一段要走。*

生成预设时，第一段的末点设在首尾连线约四分之一的位置并抬高 5 个单位；第二段向落点上方前进；第三段降回落点，使用直线形状并要求从上一段平滑接入。前两段的形状是三次贝塞尔。下面节选了第三段的配置：

```csharp
var dive = Segment("俯冲", 1f, 0f, 0f,
    new ProjectileSegmentShapeConfig { Type = ProjectileMotion.FlyTrajectoryMode.Linear });
dive.JoinFromPrevious = ProjectilePathJoin.Smooth;
path.Segments.Add(dive);
```

运行时先把这些配置准备成包含接点和长度的路径。每次推进用已飞时间得到路程进度，乘以总长度，然后沿准备好的路径查位置、所在段和切线。跨过段末里程时发送 `SegmentPassed`。这让编辑器能报告接点时刻，弹体仍由同一个 `ProjectileMotion` 继续推进。[俯冲预设](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Examples/ProjectileSegmentedPresets.cs) · [运行时跨段与观察事件](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectileMotion.Segmented.cs)

在 `AdvanceSegmentedMotion` 中，`segment` 表示当前所在的路径段，`next` 和 `tangent` 分别给出这个时刻的位置与切线。

```csharp
float timeProgress = FlightTimeProgress(m_elapsed);
float progress = ProjectileSegmentedPathUtility.EvaluateTimeProgress(m_preparedPath, timeProgress);
Vector3 next = ProjectileSegmentedPathUtility.EvaluateDistance(
    m_preparedPath, progress * m_preparedPath.TotalLength,
    m_pointPathWorkspace, out int segment, out _, out Vector3 tangent);
```

本次记录在 **0.435 秒**通过第一个接点，世界高度约 **5.29**；在 **1.006 秒**通过第二个接点，高度约 **5.12**；在 **1.400 秒**才收到 `ProjectileArrived`。前两个时刻都没有触发终点范围结算。想在俯冲开始时换拖尾，可以用接点作时间参照；想在落点产生范围效果，则应等最终到达。

同一个编辑器还能让一批弹体的路径有所变化。“花瓣汇聚”使用镜像分布和扇形展开，先向两侧张开，再向终点汇聚；“烟花展开”的收尾段则给三次贝塞尔和直线候选分别设置 70 与 30 的权重。前者控制成对轨迹的空间关系，后者控制一个段落有机会选中哪种形状。固定种子重播，有助于分辨调整参数造成的变化。[分段预设与候选形状](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Examples/ProjectileSegmentedPresets.cs)

## 肆、 一批弹体怎么发：起点、落点、顺序和间隔

一次齐射可以拆成四个能单独修改的决定：

1. **从哪里出发。** 发射端可以使用单点、偏移列表或一组带朝向的炮管姿态。移动角色连续施法时，还要决定发射位置是起播时固定，还是每枚发出时重新取得。
2. **每枚落在哪里。** 目标区支持单点、自定义点列、圆、圆环、椭圆、矩形、分排阵列、扇形和锥形。环带的内外半径规定允许落下的区域；需要严格排成圆周时，等角度生成一个固定点列更合适。
3. **先发哪一个落点。** 系统可保留生成顺序、打乱、按落区局部前向排序、反向排序或从中心向外。这个顺序描述先向哪里发，实际到达次序还取决于各枚的飞行时间。
4. **隔多久发下一枚。** 同时发射、固定间隔、随机间隔与渐变提速共享运动模板。改变相邻两次发射的间隔就能做出不同波次。

![同一批八个圆环落点，左侧同时发射，右侧按 0.12 秒间隔发射](image/Unity-Projectile-system-design/cadence.gif)

*图 4　左右使用同一个 Area_Ring 案例、八枚弹体和固定种子 1001。两轮用同一机位、同一逻辑时间取帧。*

本次逐枚核对了两轮的八个落点。第 1 枚的终点都是 `(2.15, 0.12, 0.54)`，第 8 枚都是 `(3.82, 0.12, -1.75)`。齐射组八枚都在 **0 秒**发射；固定间隔组前两次是 **0 和 0.125 秒**，最后一枚是 **0.842 秒**。配置填的是 0.12 秒，日志记录的是驱动在逻辑步上实际触发的时刻，二者可以相差一个步长。

从代码看，排序作用于已经生成的点集，例如按中心向外的分支：

```csharp
case TargetOrdering.CenterOut:
    points.Sort((a, b) => (a - center).sqrMagnitude.CompareTo((b - center).sqrMagnitude));
    break;
```

调度器另外计算下一次发射延迟。固定间隔直接取 `m_fixedInterval`，随机间隔在上下限之间抽样，渐变模式根据间隔序号在起止值之间插值。因此要实现“沿阵列从后向前逐排推进”，可以先看编号静帧确认方向，再单步确认起飞时刻。直接改运动曲线只会改变弹体在空中的节奏。[起点布局](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitter.StartLayout.cs) · [落点排序](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitter.TargetArea.cs) · [发射间隔调度](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitter.Orchestration.cs)

![八个固定采样落点在 Scene 俯视图中的编号，编号按本轮发射序号排列](image/Unity-Projectile-system-design/ring-order.png)

*图 5　沿用图 4 的采样结果。编号标在实测世界终点上，两轮可以逐个核对。*

## 伍、 多阶段编排：什么时候只取位置，什么时候接管弹体

### 1. 先确定阶段之间的依赖

发射组里的 A、B、C 是可命名的成员配置。组员可以共用起点，也可以引用其他成员的终点。有三个问题值得在编辑器里分别回答：

| 问题 | 选择 | 对运行结果的影响 |
| --- | --- | --- |
| 后续组引用的坐标什么时候可用？ | 计划终点／等待实际到达 | 计划终点在准备阶段已知；实际到达还提供是否到达、到达时刻和最终位置 |
| 来源组发三枚，每枚要派生两枚吗？ | 逐源弹展开／整轮固定总数 | 逐源展开可得到三批、共六枚；固定总数设为二，则整轮只安排两枚 |
| 后续的第 N 枚从哪里出发？ | 按序循环／指定来源序号／一一对应 | 决定用哪些来源的坐标，以及需要等待哪些来源到达 |

例如，编辑器的“只取计划终点”案例让 B 先从计划坐标发出，A 经过预警后再出发。换成“每枚到达各发 2 枚”，先到的 A 会先触发自己的 B 批次。源码在等待实际到达时检查对应的来源槽；准备就绪后，把选中的实际或计划终点加上引用偏移作为新起点。固定总数只等映射用到的来源。因此“等待上一组”有时意味着等其中一枚，有时意味着等一组映射中的最后一枚。[批次等待与就绪逻辑](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitterGroup.Batches.cs) · [数量与终点映射案例](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Examples/ProjectileGameplayPreviewCatalog.EndpointChains.cs)

### 2. 原弹续飞后四散：五枚弹体经过六段运动

![A 新发一枚、B 接管原弹升高、C 从 B 的实际终点四散的 Scene 实播](image/Unity-Projectile-system-design/split.gif)

*图 6　从预警结束前开始播放。青色为 A 段，黄色为 B 段，粉色为 C 组。彩线是按实际播放位置叠加的历史轨迹，图上的时钟保留本轮逻辑时间。*

实播日志把三组的边界划得很清楚：

| 逻辑时刻 | 运行事件 | 场上发生的变化 |
| --- | --- | --- |
| 2.500 s | A 的 `ProjectileLaunched` | 预警结束，第一枚弹体起飞 |
| 3.900 s | 原弹续飞至 B | A 到点，B 接管；前后记录的 `ProjectileMotion` 实例 ID 相同 |
| 4.700 s | B 到达，C 连续出现四个发射事件 | B 的终点是 `(4.00, 3.12, 0.00)`，C 从这里向四方新发 |
| 5.500 s | C 的四个到达事件，随后整轮完成 | 完成摘要为计划 5 枚、3/3 批、已发 5、到达 5 |

源码中决定 A 能否继续飞的地方只有一个很短的分支。运动组件先冻结本段结果，再询问发射器是否在这个边界接管：

```csharp
var result = BuildResult(status, m_projectileIndex, userData);
if (m_observationEmitter != null && m_observationEmitter.TryRelayBoundary(this, result))
{ m_waitingForRelay = true; return; }
```

这个提前返回很重要。它给发射组留住仍在使用的实体，常规弹体终止回调推迟到后续段。发射组保存实际终点、朝向和逻辑时间，再把当前弹体引用交给接收批次。C 的配置选择新发，所以 B 会走常规结束路径，C 的四枚另起生命周期。这里的“五枚”是玩法统计数，对象池可以复用此前借出的实例。[运动完成分支](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectileMotion.cs#L997) · [实际终点与弹体交接](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitterGroup.Continuation.cs)

### 3. 原弹还在，路径接点也可能有折角

在“接入方向：一顺一折”中，同一枚弹体依次经过三条自定义曲线。A 向前上拱；B 转向右侧；C 再向前。案例给 B 选了「沿上段方向（平滑）」，给 C 选了「按本段设置（可折转）」。本次在 **1 秒和 2 秒**各观察到一次原弹续飞，直到 **3 秒**才第一次收到弹体到达。

![一枚弹体经过三组自定义曲线，在第一个接点平滑转入 B，在第二个接点依 C 自身方向折转](image/Unity-Projectile-system-design/join.gif)

*图 7　一枚、三组、三个批次，注意 1 秒和 2 秒附近的前进方向。俯视比正侧视更容易看见这个差异。*

对于自定义曲线接自定义曲线，平滑选项从上段**实际飞过的世界空间几何**中取末端切线，再调整当前接收段运行时曲线的首个出手柄。实现中只修改这一跨的第二个控制点：

```csharp
double length = original > 1e-12 ? Math.Min(original, span * .5) : span / 3;
controls[1] = controls[0] + d * (length / magnitude);
```

`controls[0]` 是接点，`d` 是传入的方向；有效手柄长度封顶为首跨长度的一半，零手柄则取首跨的三分之一。编辑资源里的原始样条仍可独立调整。两条曲线可以在接点沿同一方向前进，各段的路程和时长仍分别决定速度大小。此选项用于支持平滑接入的原弹续飞，例如自定义曲线接自定义曲线，或接发射时索敌的受支持追踪段。[接收组合的判断](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitterGroup.cs#L59) · [切线与首手柄实现](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectilePointPathUtility.CustomCurve.cs#L135)

## 陆、 预警、索敌、接触与结算发生在不同时间

发射前可以显示公共预警，也可以让各组按自己的到达依赖独立预警。预警决定玩家何时看见危险区域。发射时才索敌的组，则要在真正启动时向目标提供方查询候选；之后目标失效，还要按本段配置处理。途中接触又是另一条路径：例如直线接触会在逻辑步前取得下一小段位移，用扫过的区间检测接触，根据规则停止或继续。这些入口各有自己的触发时刻。[发射组预警](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitterGroup.Batches.cs) · [途中接触处理](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileContactController.cs)

### 1. 五段闪电链如何只命中已选中的目标

“闪电链：五段不重复索敌”把五段分别配置成发射组。每段到达后留出 0.15 秒，再选择下一段目标，飞行时间为 0.25 秒。使用一个模拟敌人时，第一段能够命中，下一次找不到符合条件的新目标，本次预览在 **0.40 秒**收尾。把预览目标改为以公共中心为基准、半径 2 的圆形布局，放入五个静止敌人后，发射时间依次变成 **0、0.40、0.80、1.20、1.60 秒**。事件里五次选中的目标 ID 依次为 **2、3、6、4、5**，最后一段在 **1.85 秒**到达。

![五个模拟目标的闪电链案例，在最后一段启动时的 Unity Scene 视图](image/Unity-Projectile-system-design/chain.png)

*图 8　同一份技能配置，改变预览目标就能验证“无候选提前结束”和“五段完整播放”两种结果。链式折线可以画出一道电弧；逐段重新索敌和避免重复目标则由发射组与索敌规则完成。* [闪电链案例配置](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Examples/ProjectileGameplayPreviewCatalog.EndpointChains.cs#L114)

### 2. 五次到达为什么只看到一次模拟伤害

回看图 6。B 和四枚 C 各有一次终点结算时机；本轮只有 B 的终点范围覆盖了模拟目标 2。该条事件显示模拟计算伤害为 100。四枚 C 虽然都正常到达，但各自的范围检查都记录了 `TargetRangeExcluded`。因此同一份日志里的“到达 5”“命中目标 1”完全相容。

`ProjectileAttackSession` 分别处理这些事件。`OnProjectileArrived` 核对发射句柄并累计到达数；`OnProjectileEnded` 取得最终组配置、实际终点及结算范围，按规则处理原目标、逐弹终点范围或按行累计；`OnEmissionCompleted` 汇总整轮结果，满足条件时才执行整轮范围结算。把命中特效挂在弹体结束的表现入口，并让宿主统一提交生命值变化，就可以保留空地上的爆炸，同时避免从特效回调再扣一次血。[终点结算分派](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileAttackSession.cs) · [宿主计算与提交职责](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Documentation~/host-integration.md)

## 柒、 用编辑器排查一个看得见的折角

假设反馈是“第三段起步有一个顿挫”。先用图 7 的原案例复现，进入 **C 曲线左绕 → 发射安排 → 起点与接力**。这里能同时看到来源组、是否继续用上一枚、接入方向，以及每轮预计新发多少枚。检查顺序如下：

1. 在工具栏暂停，用单步推进到第二个接点。事件在 2.000 秒显示 C 接管，同一弹体仍然存活，位置为 `(4, 0, 4)`。
2. 查看接点两侧的方向。B 的末端向右，C 原始样条的首手柄向前。两段在同一位置相接，画面上的折角来自接入方向。
3. 在编辑副本中把 C 改为「沿上段方向（平滑）」，保持同一机位、时长和种子，重新播放。再次在 2.000 秒暂停，检查接点，再向前推进 0.1 秒。

![C 组起点与接力面板前后对照，原配置按本段设置，调整后沿上段方向](image/Unity-Projectile-system-design/join-settings.png)

*图 9　同一个 C 组的实际配置。上下两图都勾选了「继续用上一枚弹」，改变的是下面的「接入方向」。*

两次实播在 2.000 秒都得到 `(4, 0, 4)`。到 2.100 秒，原配置约为 `(3.880, 0.077, 4.448)`，修改后约为 `(4.086, 0.150, 4.321)`。后一种先沿 B 末端方向进入 C，再按 C 的曲线转弯。两轮都在 3.000 秒到达原定终点。这项验证同时排除了换弹体、端点漂移和总时长改变三种解释。

单步之所以适合这个问题，是因为窗口能直接推进播放驱动到指定逻辑时刻，并在推进结束后恢复暂停。Scene 中的模型、观测轨迹、事件时间因此能在同一个时间点对照。遇到“偶尔拐错方向”之类的反馈，也可以先锁定预览种子、固定模拟目标，再逐项恢复随机量。[单步播放实现](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Preview/Playback/ProjectileGameplayPreviewWindow.SamplingControls.cs) · [运行时观测记录](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Preview/Observation/ProjectileGameplayPreviewWindow.Observation.cs)

## 捌、 一次技能怎样启动、完成和取消

编辑器里调好的 Prefab 可以反复使用；每次释放仍要区分是谁发起、属于哪一轮、哪些弹体还在运行。游戏侧构造攻击命令并交给 `ProjectileAttackRunner.StartAttack`，Runner 建立攻击身份和会话，返回可以查询或取消本次攻击的句柄。会话再通过发射器池启动一轮播放，接收该轮的发射、到达与完成事件。下图以多阶段配置为例：

```mermaid
sequenceDiagram
    participant G as 游戏侧
    participant R as Runner
    participant S as 攻击会话
    participant E as 发射器池与发射组
    participant M as 运动组件
    G->>R: StartAttack(command)
    R->>S: 初始化本次攻击并启动
    S->>E: 启动一轮发射
    R-->>G: 返回启动结果与攻击句柄
    E->>M: A 起飞
    M-->>E: A 到达接点
    E->>M: B 接管同一枚弹体
    alt 正常播完
        M-->>E: B 到达终点
        E->>M: C 新发四枚
        E-->>S: 各弹结束与整轮完成
    else B 途中取消
        G->>R: 按攻击句柄取消
        R->>S: 取消本次攻击
        S->>E: 停止对应发射轮次
    end
```

只要把 A 的到达回调当成技能完成，B 和 C 都会失去归属。在这个实现里，发射组要等所有成员结束才汇总统计。取消也有明确顺序。会话先记录取消状态，撤下接触监听，清理本次攻击的伤害处理状态，再通知池停止对应句柄：

```csharp
Cancelled = true;
m_contactController?.Detach();
m_damageProcessor.ClearAttack(AttackId);
if (Pool != null && EmissionHandle.IsValid && Pool.Stop(EmissionHandle))
{
    return true;
}
```

测试工程里只启动一个攻击会话，在 B 刚接管的 **3.900 秒**调用 Runner 的 `CancelAll()`。事件记录了 B 取消，C 发射数为零；整轮摘要显示 **2/3 批触发、已发 1、到达 0**。摘要里的“取消 5”含计划中尚未发出的数量，不能解读成场上回收了五个模型。该普通示例预期自然完成，编辑器还记录了 `RuleFailed`，表示模拟终态偏离案例预期；排查时应同时查看弹体取消事件和整轮摘要。游戏侧同时有多个释放时，可用 `Cancel(handle)` 只取消其中一次。[Runner 的句柄与取消入口](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileAttackRunner.cs) · [会话取消顺序](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileAttackSession.cs) · [编辑器如何展示终态](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Preview/Targeting/ProjectileGameplayPreviewWindow.Rules.cs)

回到制作现场：要求“一枚飞得更像俯冲”，先调整运动模板或分段路径；要求“落点相同，分两波出现”，先改发射器；要求“等前一枚实际到达后接管或新发”，把依赖写进发射组。用同一份案例固定种子、逐步播放，分别查看位置、实例身份和事件，可以让画面上的问题落到一个可修改、可验证的配置上。
