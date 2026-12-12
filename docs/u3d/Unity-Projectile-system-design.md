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

下面这个技能在空中换了两次动作。第一枚弹体飞到接点后继续升高，到了高处才向四周散开。接点前后都能看到同一枚弹体。

![A 发出一枚，B 接管继续升高，C 从 B 的实际终点向四方新发](image/Unity-Projectile-system-design/split.gif)

在弹道编辑器里打开「原弹续飞后四散」，左侧一共三行。A 发一枚，B 写着“承接 1 枚／新发 0 枚”，C 一次发四枚。要改最后散开的数量，选 C；要改升高的那段弧线，选 B 的飞行路径。

![原弹续飞后四散的组列表与配置面板](image/Unity-Projectile-system-design/workbench.png)

下面从空白 Prefab 做一个稍有不同的技能。一枚弹体沿手绘弧线上升，另一组从左右两个发射口依次铺开，第一枚飞到接点后再向侧方转弯。已有具体效果要查，可以直接翻到[文末的编辑器功能索引](#feature-index)。

本文的画面取自 Unity `2022.3.62f3c1` 测试工程，Projectile 固定在 `9407f9a`。GIF 取自 Unity Scene 视图，部分画面用播放记录标出弹体位置或轨迹。源码仓库需要访问权限，关键代码随文给出。[文章对应的源码版本](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/README.md)

<a id="_1"></a>
<a id="壹-从弹道编辑器找到该修改的对象"></a>

<a id="new-prefab"></a>

## 壹、 从空白 Prefab 画出第一条曲线

按 **F7**，或从 **Tools → 弹道编辑器** 打开窗口。文件菜单里的四个「新建」各有用途。试一种运动就建「基础弹体」。同一模板要连续发射，选「发射组合」。需要索敌和结算时，选「完整弹道」。这次要让三个发射组配合，选 **文件 → 新建 → 多组弹道**，在工程自己的 `Assets` 目录里保存为 `DualLaneRelay.prefab`。

![刚新建的 DualLaneRelay，左侧只有一个默认发射组，右侧显示公共起点与落点](image/Unity-Projectile-system-design/dual-empty.png)

新建完成时就有一个组。点左边的「发射组」，把名字改成 **A 曲线上升**。在「发射安排」把数量设为 1，落点中心选「相对本组弹道起点」，世界坐标偏移填 `(0, 0, 4)`，范围选单点。转到「飞行路径」，选「自定义曲线」，飞行时间填 1 秒。按播放，此时已经可以只看 A。

点「编辑曲线」进入 Scene。初始曲线有首、中、尾三个节点。选中间节点，先抬高，再往侧面移一点。想单独调整离开这个节点的方向，就把切线模式切到 Broken，拖动出手柄。下图连续改变了同一个节点和出手柄。观察弧顶和接下来的下坡，首尾一直落在原处。

![Scene 中选中样条中点，逐步抬高中点并改变出手柄，弧顶随之升高](image/Unity-Projectile-system-design/dual-curve.gif)

*录制时逐帧调整编辑器里的节点和出手柄。上方读数是标准坐标中的高度，Scene 中的三色箭头标出了选中的中点。*

我在这个例子里把中点从标准坐标 `(0, 0.25, 0.5)` 调到 `(0.1, 0.44, 0.5)`。这里的 0.44 要乘本次起终点距离。两端相距 4 个单位时，中点比连线高约 1.76。先点 **「保存曲线」** 退出样条工具，再回弹道编辑器点 **「文件 → 保存」**。这两步分别接收曲线草稿、写回 Prefab。关闭后用「打开当前选择」重新打开，测试工程读回的正是调整后的中点。[Scene 样条编辑与保存](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Authoring/ProjectileGameplayPreviewWindow.SplineEditing.cs)

<a id="dual-emission"></a>

## 贰、 给 B 组加两个发射口

回到左侧的「公共起点与落点」，展开 **起点信息 → 偏移配置 → 起点编排**。把炮管布局切到偏移列表，填入 `(-0.45, 0, 0)` 和 `(0.45, 0, 0)`，偏移空间选本地。这个列表属于整个组合，各个从公共起点发射的组都从自己的第一枚开始轮转。A 只有一枚，也会使用第一个口。

![公共起点的偏移列表，两个炮管的本地 X 分别为负和正 0.45](image/Unity-Projectile-system-design/dual-origin.png)

点「＋新增组」，命名为 **B 双口铺场**。在发射安排里用公共起点，数量填 4，固定间隔填 0.12 秒。B 的飞行路径用直线、时长 1 秒。落点中心沿用公共中心，勾选本组自定义范围，改成 6×2 的矩形，落点分布沿用「固定规则」。在「随机种子」选固定值 1001，以便每次重播看同一组落点。

B 可以先亮出地面预警。预警来源选「本组独立预警（每批一次）」，提前时间填 0.3 秒，点「使用默认预警效果」，动画选「单向直线扫描」。实际从空白资源做时，仅填提前时间还缺预警模板，保存会提示需要配置预警效果。点过按钮后，字段里会出现 ProjectileWarning。

![B 组固定间隔 0.12 秒，独立预警 0.3 秒，使用矩形单向扫描](image/Unity-Projectile-system-design/dual-warning.png)

![近景观察公共起点两侧，B 的四枚直线弹轮流从左右两口发出](image/Unity-Projectile-system-design/dual-ports.gif)

上图的两个圆圈标出实际发射口，亮点跟随弹体。B 这次四个发射时刻是 0.300、0.425、0.542 和 0.667 秒。左右交替由起点列表决定，瞄向哪一个落点则由落区分布和发射顺序决定。要让两组各自铺不同大小的区域，可以分别覆盖范围；公共中心仍可以随目标一起移动。[组内中心与范围如何继承](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitterGroup.Targets.cs)

<a id="_4"></a>
<a id="肆-一批弹体怎么发起点落点顺序和间隔"></a>

### 1. 同样八个落点，换一种发射节奏（Area_Ring）

在案例库打开圆环落区，再看下面四项配置。

1. **从哪里出发。** 发射端可以使用单点、偏移列表或一组带朝向的炮管姿态。移动角色连续施法时，还要决定发射位置是起播时固定，还是每枚发出时重新取得。
2. **每枚落在哪里。** 目标区支持单点、自定义点列、圆、圆环、椭圆、矩形、分排阵列、扇形和锥形。环带的内外半径规定允许落下的区域；需要严格排成圆周时，等角度生成一个固定点列更合适。
3. **先发哪一个落点。** 系统可保留生成顺序、打乱、按落区局部前向排序、反向排序或从中心向外。这个顺序描述先向哪里发，实际到达次序还取决于各枚的飞行时间。
4. **隔多久发下一枚。** 同时发射、固定间隔、随机间隔与渐变提速共享运动模板。改变相邻两次发射的间隔就能做出不同波次。

![同一批八个圆环落点，左侧同时发射，右侧按 0.12 秒间隔发射](image/Unity-Projectile-system-design/cadence.gif)

*左右使用同一个 Area_Ring 案例、八枚弹体和固定种子 1001。两轮用同一机位、同一逻辑时间取帧。*

本次逐枚核对了两轮的八个落点。第 1 枚的终点都是 `(2.15, 0.12, 0.54)`，第 8 枚都是 `(3.82, 0.12, -1.75)`。齐射组八枚都在 **0 秒**发射；固定间隔组前两次是 **0 和 0.125 秒**，最后一枚是 **0.842 秒**。配置填的是 0.12 秒，日志记录的是驱动在逻辑步上实际触发的时刻，二者可以相差一个步长。

从代码看，排序作用于已经生成的点集，例如按中心向外的分支：

```csharp
case TargetOrdering.CenterOut:
    points.Sort((a, b) => (a - center).sqrMagnitude.CompareTo((b - center).sqrMagnitude));
    break;
```

调度器另外计算下一次发射延迟。固定间隔直接取 `m_fixedInterval`，随机间隔在上下限之间抽样，渐变模式根据间隔序号在起止值之间插值。因此要实现“沿阵列从后向前逐排推进”，可以先看编号静帧确认方向，再单步确认起飞时刻。直接改运动曲线只会改变弹体在空中的节奏。[起点布局](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitter.StartLayout.cs) · [落点排序](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitter.TargetArea.cs) · [发射间隔调度](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitter.Orchestration.cs)

![八个固定采样落点在 Scene 俯视图中的编号，编号按本轮发射序号排列](image/Unity-Projectile-system-design/ring-order.png)

*沿用上面两轮的采样结果。编号标在实测世界终点上，两轮可以逐个核对。*

<a id="same-projectile"></a>

## 叁、 A 飞到接点后，交给 C 继续飞

再点一次「＋新增组」，命名为 **C 原弹侧绕**。在 **发射安排 → 起点与接力** 选择「其他配置终点」，来源指向 A，勾选「继续用上一枚弹」。勾选后 C 会等待 A 实际到达才接管。C 也用 1 秒的自定义曲线，落点相对本批起点偏移 `(4, 0, 0)`，范围用单点。这样 A 向前，C 向侧方。接入方向选「沿上段方向（平滑）」。

![C 组的接力面板，来源是 A，沿用上一枚弹并沿上段方向接入](image/Unity-Projectile-system-design/dual-relay.png)

![完整的双路技能，A 上拱，B 的四枚弹体铺向矩形，C 接管 A 向侧方飞](image/Unity-Projectile-system-design/dual-single.gif)

在这一次播放里，A 和 B 都从公共起点启动，只有 C 等待 A。B 的第一枚在 A 还在飞时就已发出。约 1 秒时，接点出现「原弹续飞：C 原弹侧绕」，到 2.000 秒 C 抵达终点。整轮记录为 3 个批次、已发 5 枚、到达 5 枚。若只想把 B 的起飞时刻提前，可以缩短 B 自己的预警时间。

<a id="_5"></a>
<a id="伍-多阶段编排什么时候只取位置什么时候接管弹体"></a>

<a id="1_1"></a>
<a id="1-先确定阶段之间的依赖"></a>

### 1. 从 C 的起点再发一批

| 问题 | 选择 | 对运行结果的影响 |
| --- | --- | --- |
| 后续组引用的坐标什么时候可用？ | 计划终点／等待实际到达 | 计划终点在准备阶段已知；实际到达还提供是否到达、到达时刻和最终位置 |
| 来源组发三枚，每枚要派生两枚吗？ | 逐源弹展开／整轮固定总数 | 逐源展开可得到三批、共六枚；固定总数设为二，则整轮只安排两枚 |
| 后续的第 N 枚从哪里出发？ | 按序循环／指定来源序号／一一对应 | 决定用哪些来源的坐标，以及需要等待哪些来源到达 |

例如，编辑器的“只取计划终点”案例让 B 先从计划坐标发出，A 经过预警后再出发。换成“每枚到达各发 2 枚”，先到的 A 会先触发自己的 B 批次。源码在等待实际到达时检查对应的来源槽；准备就绪后，把选中的实际或计划终点加上引用偏移作为新起点。固定总数只等映射用到的来源。因此“等待上一组”有时意味着等其中一枚，有时意味着等一组映射中的最后一枚。[批次等待与就绪逻辑](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitterGroup.Batches.cs) · [数量与终点映射案例](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Examples/ProjectileGameplayPreviewCatalog.EndpointChains.cs)

<a id="2_1"></a>
<a id="2-原弹续飞后四散五枚弹体经过六段运动"></a>

开头的「原弹续飞后四散」用的是另一种安排。B 接管后，C 从高处新发四枚。对照日志能看清哪一步换了弹体。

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

这里提前返回，给发射组留住仍在使用的实体，常规弹体终止回调推迟到后续段。发射组保存实际终点、朝向和逻辑时间，再把当前弹体引用交给接收批次。C 的配置选择新发，所以 B 会走常规结束路径，C 的四枚另起生命周期。这里的“五枚”是玩法统计数，对象池可以复用此前借出的实例。[运动完成分支](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectileMotion.cs#L997) · [实际终点与弹体交接](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitterGroup.Continuation.cs)

<a id="3"></a>
<a id="3-原弹还在路径接点也可能有折角"></a>

### 2. 用 Scene 单步看接点的方向

在“接入方向：一顺一折”中，同一枚弹体依次经过三条自定义曲线。A 向前上拱；B 转向右侧；C 再向前。案例给 B 选了「沿上段方向（平滑）」，给 C 选了「按本段设置（可折转）」。本次在 **1 秒和 2 秒**各观察到一次原弹续飞，直到 **3 秒**才第一次收到弹体到达。

![一枚弹体经过三组自定义曲线，在第一个接点平滑转入 B，在第二个接点依 C 自身方向折转](image/Unity-Projectile-system-design/join.gif)

*一枚、三组、三个批次，注意 1 秒和 2 秒附近的前进方向。俯视比正侧视更容易看见这个差异。*

对于自定义曲线接自定义曲线，平滑选项从上段**实际飞过的世界空间几何**中取末端切线，再调整当前接收段运行时曲线的首个出手柄。实现中只修改这一跨的第二个控制点：

```csharp
double length = original > 1e-12 ? Math.Min(original, span * .5) : span / 3;
controls[1] = controls[0] + d * (length / magnitude);
```

`controls[0]` 是接点，`d` 是传入的方向；有效手柄长度封顶为首跨长度的一半，零手柄则取首跨的三分之一。编辑资源里的原始样条仍可独立调整。两条曲线可以在接点沿同一方向前进，各段的路程和时长仍分别决定速度大小。此选项用于支持平滑接入的原弹续飞，例如自定义曲线接自定义曲线，或接发射时索敌的受支持追踪段。[接收组合的判断](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitterGroup.cs#L59) · [切线与首手柄实现](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectilePointPathUtility.CustomCurve.cs#L135)

<a id="_7"></a>
<a id="柒-用编辑器排查一个看得见的折角"></a>

假设反馈是“第三段起步有一个顿挫”。先用“接入方向：一顺一折”案例复现，进入 **C 曲线左绕 → 发射安排 → 起点与接力**。这里能同时看到来源组、是否继续用上一枚、接入方向，以及每轮预计新发多少枚。检查顺序如下：

1. 在工具栏暂停，用单步推进到第二个接点。事件在 2.000 秒显示 C 接管，同一弹体仍然存活，位置为 `(4, 0, 4)`。
2. 查看接点两侧的方向。B 的末端向右，C 原始样条的首手柄向前。两段在同一位置相接，画面上的折角来自接入方向。
3. 在编辑副本中把 C 改为「沿上段方向（平滑）」，保持同一机位、时长和种子，重新播放。再次在 2.000 秒暂停，检查接点，再向前推进 0.1 秒。

![C 组起点与接力面板前后对照，原配置按本段设置，调整后沿上段方向](image/Unity-Projectile-system-design/join-settings.png)

*同一个 C 组的实际配置。上下两图都勾选了「继续用上一枚弹」，改变的是下面的「接入方向」。*

两次实播在 2.000 秒都得到 `(4, 0, 4)`。到 2.100 秒，原配置约为 `(3.880, 0.077, 4.448)`，修改后约为 `(4.086, 0.150, 4.321)`。后一种先沿 B 末端方向进入 C，再按 C 的曲线转弯。两轮都在 3.000 秒到达原定终点。这项验证同时排除了换弹体、端点漂移和总时长改变三种解释。

单步之所以适合这个问题，是因为窗口能直接推进播放驱动到指定逻辑时刻，并在推进结束后恢复暂停。Scene 中的模型、观测轨迹、事件时间因此能在同一个时间点对照。遇到“偶尔拐错方向”之类的反馈，也可以先锁定预览种子、固定模拟目标，再逐项恢复随机量。[单步播放实现](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Preview/Playback/ProjectileGameplayPreviewWindow.SamplingControls.cs) · [运行时观测记录](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Preview/Observation/ProjectileGameplayPreviewWindow.Observation.cs)

<a id="paths"></a>

<a id="_2"></a>
<a id="贰-一枚弹体怎么飞"></a>

## 肆、 在 Scene 里选轨迹，再决定要不要分段

<a id="1"></a>
<a id="1-按想控制的量选择轨迹"></a>

### 1. 给 ProjectileMotion 选一种轨迹

| 画面要求 | 可用方式 | 调整时观察什么 |
| --- | --- | --- |
| 保持直线，或在固定起终点间拱起 | 直线、直线变速、数学抛物线、高度曲线、正弦弧线 | 起终点相同，弧高和到达时间可以分别调整 |
| 调整离开起点和进入终点的形状 | 二次／三次贝塞尔、可变阶贝塞尔、Unity Splines 手绘样条 | 控制点会牵引曲线；中间控制点通常在轨迹之外 |
| 要求弹体经过指定位置 | 平滑途经路径 | 移动一个途经节点后，轨迹仍应通过该节点 |
| 制作具有特定轮廓的魔法效果 | 波浪、回旋、螺旋、链式折线、环绕命中 | 同时从侧面和俯视观察，分辨高度变化与横向位移 |
| 对移动目标持续响应 | 简单追踪、限速转向、弧线起步后追踪、比例追踪 | 将模拟目标移到路径侧方，观察弹体在途中怎样改变朝向 |

![同一观察机位下四个轨迹示例的 Scene 实拍，含直线、贝塞尔、空间样条和转向追踪](image/Unity-Projectile-system-design/paths.png)

*从四次独立播放各取一帧。细线表示已走过的路径，直线与转弯的差别应结合发射起点和目标位置一起看。*

固定抛物线是理解求值层的一个短例子。源码先在两个世界坐标之间插值，再沿世界上方向叠加拱高。下面是 `EvaluatePolynomialParabola` 的方法体：

```csharp
Vector3 position = Vector3.Lerp(startPosition, endPosition, moveT);
float heightT = 4.0f * rawT * (1.0f - rawT);
position += Vector3.up * heightT * height;
return position;
```

当 `rawT` 为 0 或 1 时，额外高度为零；当它为 0.5 时，额外高度等于配置的 `height`。如果起终点本来就有高度差，额外拱高叠加在当时的连线位置上，世界坐标中的最高点还取决于两端高度。美术要能拖动中段让弹体从柱子一侧绕过时，改用控制点或手绘样条更直接；必须穿过三扇门时，途经点更容易验收。[基础轨迹求值](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectileMotion.Basic.cs) · [路径模式与接点](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectileSegmentedPath.cs) · [内置轨迹选择](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectileMotion.cs)

<a id="2"></a>
<a id="2-固定落点和活动目标的输入不同"></a>

![预览目标面板中的目标总数、移动数量、往复模式、速度和偏移](image/Unity-Projectile-system-design/dual-target.png)

这里的预览目标从「单个静止目标」开始。做横移测试时，把移动数量从 0 调到 1，方向选「模板横向」，运动用「平滑往复」。点「随机生成目标」应用待生成的布局，再点「保存预览设置」。预览设置按资源记录。打开另一个案例做对比时，选同一目标模板，核对移动数量、方向和速度；自定义参数和当前 Prefab 绑定。

固定落点路径可以在启动时准备几何。手绘样条将归一化形状按本次首尾距离等比缩放，因此同一条拱线拉长时，横向与高度偏移也会跟着变化。追踪案例则绑定活动目标，运行时会继续观察目标位置。要验证这个差异，可以在编辑器中给模拟目标设置移动，再重播固定曲线与转向追踪两种案例：前者仍沿准备好的路径飞，后者的后续走向会随目标改变。[手绘样条的准备过程](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Motion/ProjectilePointPathUtility.CustomCurve.cs) · [追踪模式案例](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Examples/ProjectileGameplayPreviewCatalog.cs)

手绘样条能调整出射和入射的弧度。若要求“必须经过这三个位置，并在第二个位置前放慢”，打开「飞行路径 → 节点时序」里的途经点案例。先固定各点只调时序，在同一逻辑时刻暂停，观察弹体已经走到哪个节点；再固定时序只移动节点，看路径怎样重新穿过它。这是两个不同的调节入口。

<a id="_3"></a>
<a id="叁-一次飞行怎样拼出抬升掠行和俯冲"></a>

### 2. 用 Segmented_Dive 把一次飞行分成三段

在「飞行路径 → 分段组合」里选“俯冲：抬升掠行后垂直下降”。原案例发八枚。为了看清单枚如何换段，本次只把预览实例的发射数量改为一枚，保留预设的三段路径和计时。

![一枚弹体抬升到高处，掠过落点上方，再沿最后一段俯冲的 Unity Scene 动图](image/Unity-Projectile-system-design/dive.gif)

*单弹俯冲。掠行段结束时，弹体已经到了落点上方，但它仍有最后一段要走。*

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

<a id="events"></a>

<a id="_6"></a>
<a id="陆-预警索敌接触与结算发生在不同时间"></a>

## 伍、 从 Scene 里的落点查到命中事件

发射前可以显示公共预警，也可以让各组按自己的到达依赖独立预警。预警决定玩家何时看见危险区域。发射时才索敌的组，则要在真正启动时向目标提供方查询候选；之后目标失效，还要按本段配置处理。途中接触又是另一条路径：例如直线接触会在逻辑步前取得下一小段位移，用扫过的区间检测接触，根据规则停止或继续。这些入口各有自己的触发时刻。[发射组预警](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Emission/ProjectileEmitterGroup.Batches.cs) · [途中接触处理](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileContactController.cs)

<a id="1_2"></a>
<a id="1-五段闪电链如何只命中已选中的目标"></a>

### 1. 五段闪电链怎样挑目标（LightningChain）

“闪电链：五段不重复索敌”把五段分别配置成发射组。每段到达后留出 0.15 秒，再选择下一段目标，飞行时间为 0.25 秒。使用一个模拟敌人时，第一段能够命中，下一次找不到符合条件的新目标，本次预览在 **0.40 秒**收尾。把预览目标改为以公共中心为基准、半径 2 的圆形布局，放入五个静止敌人后，发射时间依次变成 **0、0.40、0.80、1.20、1.60 秒**。事件里五次选中的目标 ID 依次为 **2、3、6、4、5**，最后一段在 **1.85 秒**到达。

![五个模拟目标的闪电链案例，在最后一段启动时的 Unity Scene 视图](image/Unity-Projectile-system-design/chain.png)

*同一份技能配置，改变预览目标就能验证“无候选提前结束”和“五段完整播放”两种结果。链式折线可以画出一道电弧；逐段重新索敌和避免重复目标则由发射组与索敌规则完成。* [闪电链案例配置](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Examples/ProjectileGameplayPreviewCatalog.EndpointChains.cs#L114)

<a id="2_2"></a>
<a id="2-五次到达为什么只看到一次模拟伤害"></a>

再看开头的“原弹续飞后四散”。B 和四枚 C 各有一次终点结算时机；本轮只有 B 的终点范围覆盖了模拟目标 2。该条事件显示模拟计算伤害为 100。四枚 C 虽然都正常到达，但各自的范围检查都记录了 `TargetRangeExcluded`。因此同一份日志里的“到达 5”“命中目标 1”完全相容。

`ProjectileAttackSession` 分别处理这些事件。`OnProjectileArrived` 核对发射句柄并累计到达数；`OnProjectileEnded` 取得最终组配置、实际终点及结算范围，按规则处理原目标、逐弹终点范围或按行累计；`OnEmissionCompleted` 汇总整轮结果，满足条件时才执行整轮范围结算。把命中特效挂在弹体结束的表现入口，并让宿主统一提交生命值变化，就可以保留空地上的爆炸，同时避免从特效回调再扣一次血。[终点结算分派](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileAttackSession.cs) · [宿主计算与提交职责](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Documentation~/host-integration.md)

### 2. 给 DualLaneRelay 配置整轮完成事件

回到自己的三组 Prefab。左侧「触发事件」里点「添加规则」，启用后选择「整轮完成」和「每轮一次」，再选宿主提供的事件名。测试工程为这篇文章注册了 `article.dual-lane.complete`，显示名是「教程 · 双路弹道结束」。在自己的项目里，这个菜单来自宿主通过 `ProjectileEventCatalog.Register` 提供的目录。规则放在攻击配置上，覆盖这一轮的全部组。

如果是刚接入包的空工程，可以在自己的 `Editor` 目录加上这段代码。Unity 加载编辑器程序集后，事件下拉框里就会出现和截图相同的选项。

```csharp
using CodingRiver.Projectile.Editor;
using UnityEditor;

internal static class DualLaneEventCatalog
{
    [InitializeOnLoadMethod]
    private static void Register()
    {
        ProjectileEventCatalog.Register("article.dual-lane", () => new[]
        {
            new ProjectileEventGroup("教程 · 双路弹道结束", "article.dual-lane.complete")
        });
    }
}
```

![完整攻击的触发事件面板，显示整轮完成规则和每轮一次的派发策略](image/Unity-Projectile-system-design/dual-events.png)

*上半张在「触发事件」里选规则，下半张在「结果 → 观察详情」里看选中的完成事件。这里选中的是第一轮。*

重播并展开事件记录。这次 `ProjectileArrived` 出现了五次，带自定义名称的完成事件只出现了一次。事件参数里有 `LaunchedCount=5`、`ImpactCount=5` 和 `DamageAppliedCount=2`。B 的第 2、3 个落点都覆盖了同一个模拟目标，所以还有 `UniqueDamagedTargetCount=1`。要在宿主播放一次技能收尾音效，就可以监听这条整轮事件。要给每个落点放特效，则在「弹体与特效」配落点表现。[触发点、策略与派发](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Runtime/Damage/ProjectileAttackSession.Events.cs)

例如，想让 B 的左右发射口在每次出弹时闪一下，就选 B 的「弹体与特效」，在「发射特效」里取消「继承公共配置」，启用并指定效果模板。多个组共用同一种闪光时，把模板放在「公共弹体与特效」即可。C 接管 A 时沿用原弹外观，这个接点不会重播一次发射特效。[公共与组内特效的编辑入口](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Window/ProjectileGameplayPreviewWindow.Presentation.cs)

<a id="runtime"></a>

<a id="_8"></a>
<a id="捌-一次技能怎样启动完成和取消"></a>

## 陆、 同一个 Prefab 连放两次

编辑器里开「高级操作」，轮数设为 2、启动间隔设为 0.5 逻辑秒、活动轮次上限设为 2，然后点「启动批次」。第一轮 A 还在上升时，第二轮也开始了。两次从同一组起点发射，固定种子时很多路径会重合，最好同时对照弹体位置和两轮的完成事件。

![两轮三组技能以半秒为间隔叠加播放，两枚弹体先后经过同一个曲线接点](image/Unity-Projectile-system-design/dual-rounds.gif)

这次两条完成事件的 `EmissionId` 分别是 1 和 2，逻辑时刻是 **2.000 秒**和 **2.500 秒**，两轮各自统计了 5 枚新发。

把同样的两轮再播一次，在 0.20 秒点「停止追加未来轮次」。这次第二轮没有启动，第一轮继续飞，到 2.00 秒正常结束，五枚全部到达。游戏里如果需要打断已经在飞的那一轮，就要用下面的攻击句柄取消它。

外层发射器池供每轮借用发射器或发射组，组内弹体池负责借出与回收弹体。预热数决定事先准备多少个实例，最大空闲缓存决定归还后最多保留多少个。要限制预览同时跑几轮，调的是「活动轮次上限」。[编辑器多轮调度](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Preview/Playback/ProjectileGameplayPreviewWindow.MultiRound.cs) · [对象池面板](https://github.com/codingriver/projectile/blob/9407f9a57d1c8bb9cdcc0a1d97828adf83d7f294/Editor/Authoring/ProjectileGameplayPreviewWindow.Pooling.cs)

### 1. 从 StartAttack 到取消一次释放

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

发射组会等所有成员结束再汇总统计。取消也有明确顺序。会话先记录取消状态，撤下接触监听，清理本次攻击的伤害处理状态，再通知池停止对应句柄：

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

<a id="feature-index"></a>

## 柒、 Unity 弹道编辑器功能索引

游戏侧如何提供目标、伤害公式和生命结算，以及哪些代码适合随包迁移，见续篇[《Unity 弹道系统的 UPM 包设计浅谈》](Unity-Projectile-UPM-packaging.md)。

临时要找一项配置时，可以从下表进对应面板。第一次使用内置示例，先在窗口「工具」菜单生成案例库，再从「案例库」选想看的效果。

| 要调什么 | 从哪里打开，能调什么 |
| --- | --- |
| 新建或维护资源 | 「文件」里有基础弹体、发射组合、完整弹道、多组弹道四种入口，也能打开当前选择、最近资源、保存、另存和还原。完整攻击在代码中可用 `ProjectileAttackConfig.TryValidate(out errors)` 查看校验结果。[从新建开始](#new-prefab) |
| 曲线、途经点、飞行时长 | 选组 → 飞行路径。支持直线、变速、抛物线、高度曲线、正弦弧线、贝塞尔、手绘样条、平滑途经点、波浪、回旋、螺旋、链式跳跃和环绕命中。分段路径还能设接点、镜像变化和候选形状权重。[轨迹与分段](#paths) |
| 同时发、轮流发、向哪里发 | 公共起点设置单点、偏移或带朝向的炮管姿态；各组的「发射安排」设置数量、顺序、间隔和延迟。落点支持固定点列、圆、环、椭圆、矩形、分排、扇形和锥形。可继承公共范围，也可覆盖本组的中心或形状。[双发射口](#dual-emission) |
| 多组并行、到达接力、分裂 | 各组的「起点与接力」能引用计划或实际终点，按序、指定编号或一一对应映射来源。接力后可以新发，也可以沿用原弹并选择接入方向。[原弹续飞](#same-projectile) |
| 预警与特效 | 公共「攻击预警」和本组独立预警控制等待、范围、结束时机与动画。「弹体与特效」设模型、发射和落点表现，「伤害与受击」设目标被击表现。可在案例库比较扫描、从中线展开和径向扩散。 |
| 移动目标、索敌与伤害 | 「预览目标」可选共用模板，并按当前 Prefab 保存布局、数量与运动覆盖。案例库可分别试简单追踪、转向追踪、弧线后追踪和比例追踪，以及选敌排序、目标丢失、超时、穿透与首次接触停止。[闪电链与结算](#events) |
| 派发给宿主的事件 | 「触发事件」选触发点、事件名称、派发策略和参数。按用途可选每次发生、每弹首次、每轮首次、每排一次、每轮一次或结束汇总。可用项随触发点变化。[一次整轮事件](#events) |
| 预览和排查 | 工具栏可暂停、重播和单步。Scene 的路径显示可切换计划路径和实走轨迹，朝向显示可分别检查运动轴和模型轴。目标横移时用同一目标模板重播；模型侧着飞时同时打开两套轴。独立的伤害飘字窗口可试字号、节奏和颜色。 |
| 对象池与运行时 | 「对象池配置」查看预热和空闲缓存，「高级操作」试多轮和并发。游戏里用 Runner 拿到攻击句柄，按句柄取消，宿主负责最终伤害提交。[两次释放](#runtime) |
