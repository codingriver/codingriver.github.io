---
title: "Unity 渲染顺序详解——从 Render Queue 到 Sorting Group"
date: "2022-03-09"
tags:
  - Unity
  - 渲染
  - UI
  - Shader
  - 图形学
categories:
  - shader
comments: true
---

# Unity 渲染顺序详解——从 Render Queue 到 Sorting Group

一个红色方块 A 在前，一个蓝色方块 B 在后。把 B 的 `Order in Layer` 调到 100，能让它盖住 A 吗？

先看下面两幅图。两个半透明方块的位置、颜色和透明度都没改，只交换绘制顺序，重叠的地方就变了颜色。

![两个半透明方块重叠，先画红色 A 再画蓝色 B 时交叠处偏蓝，交换顺序后偏红](image/Unity渲染顺序/alpha-order.png)

换成两个普通的不透明方块，哪怕在 Frame Debugger 里看到 B 确实后画，重叠的地方通常还是红色。

下面以 Unity 2022.3 为例，主要看 URP 14 的 Universal Renderer（Forward）里一台相机的常规颜色绘制。涉及 Built-in 和 UI 的地方单独说明。

> **先分阶段，再排先后，最后看遮挡。**
>
> **1. 分阶段**　不透明物体（0～2500）→ 天空盒（如果有）→ 透明物体（2501～5000）。
>
> **2. 排先后**　同一 Pass 内，前一项相同才比较下一项。
>
> Sorting Layer（列表由上到下）→ Order in Layer（由小到大）→ RenderQueue（由小到大）→ 距离。
>
> - 不透明物体通常按距离分档，大致由近到远绘制。
> - 透明物体通常由远到近绘制。
>
> **3. 看结果**　ZTest 控制深度测试，ZWrite 控制深度写入，Blend 控制颜色混合。后画的不一定盖住先画的。
>
> **备注　存在 Sorting Group 时，仍然先分渲染阶段。**
>
> - **透明阶段**，组间依次比较组的 Sorting Layer → 组的 Order → 材质的 RenderQueue → 组根节点的排序距离。组内看各 Renderer 的 Sorting Layer 和 Order，忽略各自的距离。
> - **不透明阶段**，沿用不透明物体的排序规则，同一组的部件不一定连续绘制。
>
> **即使排序参数完全相同，两个 Sorting Group 也不会合并成一组。**

## 壹、 先看相机和 Canvas<a id="_1"></a>

两台相机都往屏幕上画，一台画场景，一台画角色。先弄清楚哪台相机后画、它会清掉哪些内容，再调角色的排序。

- **Built-in** 按 `Camera.depth` 从小到大绘制。后画的相机如果清除了颜色缓冲区，前一台相机在清除区域内画的颜色就丢了。
- **URP** 中，直接画到屏幕的 Base Camera 按 Priority 从小到大绘制。每台 Base Camera 画完自己的内容，再按 Camera Stack 列表顺序画它的 Overlay Camera。Overlay Camera 可以通过 Clear Depth 选择是否清除之前的深度。

[Camera.depth](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Camera-depth.html) · [URP 相机渲染顺序](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/cameras-advanced.html)

**UI 被挡住了，先看 Canvas 的 Render Mode。**

| Render Mode | 先检查什么 |
| --- | --- |
| Screen Space - Overlay | 直接画到屏幕上。多个根 Canvas 看 Sort Order |
| Screen Space - Camera | 看 Render Camera、Plane Distance 和 Canvas 的排序设置 |
| World Space | Canvas 放在场景里，还要看它和其他物体的空间位置及遮挡关系 |

![Screen Space - Camera 模式下，Canvas 的 Sorting Layer 和 Order in Layer 设置](image/Unity渲染顺序/canvas-sorting.png)

上图是第二种情况。如果只是同一个 Canvas 下两个同级的 Image 互相遮挡，默认在 Hierarchy 里排得靠后的后画。把其中一个拖到兄弟节点的最后，或者调用 `transform.SetAsLastSibling()` 就能看到效果。嵌套 Canvas 开启 `Override Sorting` 后，可以单独设置排序。[Canvas 绘制顺序](https://docs.unity3d.com/Packages/com.unity.ugui@1.0/manual/UICanvas.html) · [Canvas.overrideSorting](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Canvas-overrideSorting.html)

## 贰、 RenderQueue 为什么以 2500 为界<a id="renderqueue"></a>

Shader 里的 `Tags { "Queue" = "Geometry" }` 指定默认渲染队列。材质球可以覆盖这个值，排查时看材质实际使用的 `Material.renderQueue`。

| 队列名 | 数值 | 常见用途 |
| --- | ---: | --- |
| Background | 1000 | 背景几何体 |
| Geometry | 2000 | 普通不透明物体 |
| AlphaTest | 2450 | 通过 Alpha 裁剪留出空隙的树叶、铁丝网 |
| Transparent | 3000 | 玻璃、烟雾等半透明物体 |
| Overlay | 4000 | 需要较晚绘制的几何体 |

这五个名字是常用的队列值，中间也可以插队。比如 `Transparent+10` 就是 3010。`GeometryLast` 是 Unity 用来标记不透明范围上限的枚举值，等于 2500。

URP 的 Universal Renderer 在创建绘制 Pass 时，分别传入了 `RenderQueueRange.opaque` 和 `RenderQueueRange.transparent`。只看这里关心的几步，顺序如下。

1. **画不透明物体**，筛选队列值为 0 到 2500 的物体。
2. **画天空盒**，前提是相机使用天空盒且有可用的天空盒材质。
3. **画透明物体**，筛选队列值为 2501 到 5000 的物体。

比如 A 的队列是 2000，B 的队列是 3000。画不透明物体时，B 还没参与排序。即使把 A 的 `Order in Layer` 调得再大，也无法让它排到透明阶段的 B 后面。

这里容易混淆两个名字。相机的天空盒有专门的绘制时机，Built-in 也把它放在不透明物体之后、透明物体之前。队列值 4000 的 `Overlay` 仍要经过材质的深度测试，和 Canvas 的 `Screen Space - Overlay` 是两套设置。

[ShaderLab 队列标签](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-SubShaderTags.html) · [RenderQueueRange 源码](https://github.com/Unity-Technologies/UnityCsReference/blob/2022.3/Runtime/Export/RenderPipeline/RenderQueueRange.cs) · [UniversalRenderer 源码](https://github.com/Unity-Technologies/Graphics/blob/2022.3/staging/Packages/com.unity.render-pipelines.universal/Runtime/UniversalRenderer.cs) · [Built-in 渲染顺序](https://docs.unity3d.com/2022.3/Documentation/Manual/built-in-rendering-order.html)

## 叁、 Sorting Layer、Order in Layer 和 RenderQueue 谁优先<a id="renderqueuesortinglayerorder"></a>

既然透明物体从远到近画，为什么远处的 B 反而可以后画？因为**距离只是排序条件之一。前面的条件已经分出先后，就轮不到距离了。**

上一节用 RenderQueue 的范围筛选出这一阶段要画的物体。进入同一个绘制 Pass 后，Unity 还会用材质的具体队列值排序。比如 3000 和 3010 都进了透明阶段，这时 3000 就可能比 3010 先画。

### 1. 两个阶段分别怎么排

先看同一台相机下的普通 Renderer，暂时不考虑 Canvas 和 Sorting Group。URP 14 的 Universal Renderer 绘制不透明物体时常用 `CommonOpaque`，绘制透明物体时用 `CommonTransparent`。两者都按下表从上往下比较，前一项相同才看下一项。

| 比较项 | 不透明阶段 | 透明阶段 |
| --- | --- | --- |
| Sorting Layer | 列表中靠上的先画 | 列表中靠上的先画 |
| Order in Layer | 数值小的先画 | 数值小的先画 |
| RenderQueue | 队列值小的先画 | 队列值小的先画 |
| 距离 | 通常按距离分档，近的档位先画 | 通常从远到近画 |
| 渲染状态 | 同一距离档内尽量少切换状态 | 前面各项相同时尽量少切换状态 |

在 Project Settings 的 Tags and Layers 里可以看到 Sorting Layers 列表。看的是列表顺序，不能直接拿 `sortingLayerID` 比大小。GameObject 顶部的 Layer 用于相机剔除等用途，和这里的排序层是两项设置。`Order in Layer` 对应脚本里的 `Renderer.sortingOrder`。

### 2. 透明物体什么时候会近的先画

回到开头的两个半透明 Sprite。红色 A 近，蓝色 B 远。两者最初都在“角色”层，Order 都是 0，队列都是 3000。“背景”层在“角色”层上面。下面只改 B 的设置，A 始终不动。

| 改动 | 绘制顺序 | 哪一项决定了先后 |
| --- | --- | --- |
| 保持初始设置 | B → A | 距离，B 更远 |
| 把 B 的队列改成 3010 | A → B | 队列，3000 先画 |
| 把 B 的 Order 改成 100，队列改成 2990 | A → B | Order，0 先画 |
| 把 B 移到“背景”层，Order 为 100，队列为 3010 | B → A | 排序层，背景先画 |

第二行只改了队列，远处的 B 就从先画变成了后画。第三行把 B 的队列提前到 2990，仍然是 A 先画，因为比较 Order 时已经分出了先后。这两种情况下，只要两个方块都通过深度测试，后画的蓝色就会混合到已经画好的红色上。第四行里，B 的 Order 和队列都更大，却因为在背景层而先画。

**如果想让两个半透明方块随着远近变化自动交换绘制顺序，就让它们的排序层、Order 和队列值保持一致。**

轮到比较距离时，默认透视相机看物体排序点到相机的直线距离，正交相机看沿相机观察方向的距离。还可以用 `Camera.transparencySortMode` 指定排序方式，比如按自定义轴排序。Sprite 的 Sort Point 可以选中心或轴心。这些设置改变的是距离怎么算，前面三项的优先级不变。

这里排的是整个 Renderer。两块玻璃相交时，左边可能是 A 在前，右边却是 B 在前。无论先画哪一块，都有一边的混合顺序不对。

### 3. 不透明物体为什么只是大致从近到远

把两个方块换成普通不透明材质，排序层和 Order 相同。A 近，队列为 2010。B 远，队列为 2000。**先画的仍然是远处的 B**，因为先比队列，再比距离。

把 A 的队列也改成 2000，才轮到比较距离。`CommonOpaque` 使用 `QuantizedFrontToBack`，把距离相近的物体分到同一档。近的档位先画，尽早写入深度，后面被挡住的片元就有机会提前被剔除。A 和 B 如果落在同一档，Unity 还会考虑减少材质等状态的切换，不能保证 A 一定先画。

某些平台上，URP 会省掉不透明物体的距离排序。相机设为 `OpaqueSortMode.NoDistanceSort`，或启用深度预填充（Depth Priming）并复用预先写好的深度时，也可能在颜色绘制中跳过这一步。自定义 Pass 还可以另选排序规则。

[Unity 2D 排序规则](https://docs.unity3d.com/2022.3/Documentation/Manual/2DSorting.html) · [相机透明排序方式](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Camera-transparencySortMode.html) · [SortingCriteria 的比较顺序](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Rendering.SortingCriteria.html) · [两套排序规则的定义](https://github.com/Unity-Technologies/UnityCsReference/blob/2022.3/Runtime/Export/RenderPipeline/SortingCriteria.cs) · [URP 的 DrawObjectsPass](https://github.com/Unity-Technologies/Graphics/blob/2022.3/staging/Packages/com.unity.render-pipelines.universal/Runtime/Passes/DrawObjectsPass.cs) · [不透明排序设置](https://github.com/Unity-Technologies/Graphics/blob/2022.3/staging/Packages/com.unity.render-pipelines.universal/Runtime/UniversalRenderPipeline.cs)

### 4. Sorting Group 如何影响渲染顺序

一个角色由身体和武器两个 Sprite 拼成。为了让武器画在身体前面，身体的 Order 设为 0，武器设为 10。复制一个角色放到远处，两个角色一重叠，远处角色的武器怎么跑到近处角色的身体前面了？

假设用一台正交相机，四个 Sprite 都在 Default 排序层，队列都是 3000，由同一个透明 Pass 绘制。它们都用普通 Alpha 混合，关闭深度写入，也没有其他物体遮挡。A 近，B 远，同一角色的两个部件深度相同。

```text
角色 A（距相机 5 米）
├── A1 身体（Order = 0）
└── A2 武器（Order = 10）

角色 B（距相机 10 米）
├── B1 身体（Order = 0）
└── B2 武器（Order = 10）
```

没有分组时，四个 Sprite 一起排。先比 Order，再比距离，顺序是 **B1 → A1 → B2 → A2**。两个身体都画完了才轮到武器，所以 B2 会叠在 A1 上面。

现在给 A、B 的根节点**各加一个** `Sorting Group`，两个组的 Sorting Layer 都选 Default，Order 都填 0。组的设置完全一样，还能把两个角色分开吗？

**能。两个组的参数相同，部件仍然各归各组。** 在这个透明 Pass 里，两组的 Sorting Layer、Order 相同，四个部件的材质队列也相同，这才轮到比较两个根节点的排序距离。

| 比较项 | 两个角色之间怎么排 | 同一个角色的部件怎么排 |
| --- | --- | --- |
| Sorting Layer | 看各自的 Sorting Group | 看各自的 Renderer |
| Order in Layer | 看组的 Order | 看部件的 Order |
| 排序距离 | 用挂着 Sorting Group 的根节点位置计算 | 不再单独比较各部件到相机的距离 |

让 B 站在远处，透明阶段的绘制顺序就变成了 **B1 → B2 → A1 → A2**。B2 的 Order 虽然是 10，却比 Order 为 0 的 A1 先画。因为 B2 的 10 只需要和 B1 的 0 比，轮不到它和 A1 比。

如果两个根节点的排序距离也相同，两个角色仍各自成组，别依赖哪一组先画。想让 A 后画，就把 A 根节点上 Sorting Group 的 Order 调大。

**换成不透明材质，近处的角色就会整组先画吗？**

用 Unity 2022.3.62f1 的自定义 SRP 做了一次对照。四个 Sprite 共用一份材质，两个组的 Order 都是 0，身体和武器的 Order 仍然是 0 和 10。分别用 `CommonTransparent` 和 `CommonOpaque` 排序，再交换两个角色的远近。

为了看清谁先画，实验给四个部件分别上色，先根据重叠处的混合颜色推算顺序，再关闭混合，让测试 Shader 把片元深度设成相同的值，用 `ZTest LEqual` 让后画的颜色覆盖先画的颜色，两两核对。两种方法得到的顺序一致。

| 根节点的远近 | 透明队列 3000 | 不透明队列 2000 |
| --- | --- | --- |
| A 近，B 远 | B1 → B2 → A1 → A2 | A1 → B1 → A2 → B2 |
| B 近，A 远 | A1 → A2 → B1 → B2 | B1 → A1 → B2 → A2 |

看第一行，不透明阶段确实先画了近处的 A1，接下来却画了远处的 B1。**两个 Sorting Group 仍然各自独立，两组的部件却可以交叉绘制。** 表里记录的是这次实验的结果，不能据此推断不透明阶段总会先画身体、再画武器。

为什么会有这个差别？半透明武器叠在身体上，交换绘制顺序就可能改变颜色。普通不透明物体开启深度测试和深度写入后，只要重叠处深度不同，先画谁通常都能得到相同的遮挡结果，Unity 就有更多余地减少重复绘制和状态切换。

在 [SortingCriteria 源码](https://github.com/Unity-Technologies/UnityCsReference/blob/2022.3/Runtime/Export/RenderPipeline/SortingCriteria.cs) 里，`CommonTransparent` 使用 `BackToFront`，注释中提到了 `sorting group order`。`CommonOpaque` 用的是按距离分档的 `QuantizedFrontToBack`。**近的档位先画，不保证近处的角色整组先画。**

**哪些组件能跟着组一起排？**

| 组件 | 是否参与 Sorting Group 排序 |
| --- | --- |
| `SpriteRenderer` | 是 |
| `MeshRenderer`、`SkinnedMeshRenderer` | 是 |
| `ParticleSystemRenderer` | 是 |
| UGUI 的 `CanvasRenderer` | 否 |

比如同一张图，用 `SpriteRenderer` 显示，可以跟着角色一起排。换成 UGUI 的 `Image`，即使挂在同一个角色下面，也要看 Canvas 的绘制顺序。要让一组 UI 单独排序，可以用嵌套 Canvas 并开启 `Override Sorting`。`Canvas Group` 管的是透明度、交互和射线检测。

还有几个容易混淆的地方。

- **嵌套分组**。武器由多个部件拼成时，可以再给武器加一个 Sorting Group。默认整把武器在角色组内参与排序。勾选 `Sort At Root` 后，武器会忽略父级排序组，直接参与最外层排序。
- **渲染阶段和深度**。蒙皮角色的身体用不透明材质、头发用透明材质，放进同一个组也仍然分两个阶段画。把组的 Order 调大，也不能让墙后的角色绕过深度测试。
- **Draw Call**。同一组的部件可以分多次绘制。Sorting Group 控制排序，能否合批还要看材质等条件。

[Unity Sorting Group 手册](https://docs.unity3d.com/2022.3/Documentation/Manual/class-SortingGroup.html) · [SortingGroup API](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Rendering.SortingGroup.html) · [Canvas Group](https://docs.unity3d.com/Packages/com.unity.ugui@1.0/manual/class-CanvasGroup.html)

## 肆、 为什么调了 Order，后面的物体还是被挡住<a id="opaquesortinglayersortingorder"></a>

选两个方块重叠处的一个像素，看看 GPU 画到这里时会做什么。

| ShaderLab 设置 | 控制什么 |
| --- | --- |
| `ZTest` | 把当前片元的深度和深度缓冲区里的值比较，决定能否通过 |
| `ZWrite` | 片元通过测试后，是否把它的深度写入深度缓冲区 |
| `Blend` | 当前颜色和缓冲区里已有的颜色如何合成 |

### 1. 两个不透明方块

假设 A 距相机 5 米，B 距相机 10 米。两者都用 `ZTest LEqual`、`ZWrite On`、`Blend Off`，深度缓冲区刚清过。这里用米数表示远近，实际深度缓冲区存的是经过投影变换的深度值。

- **先画 B，再画 A**。B 先写入蓝色和深度。A 更近，深度测试通过，写入红色并更新深度。
- **先画 A，再画 B**。A 先写入红色和深度。B 更远，深度测试失败，这个像素保留红色。

所以两种顺序看到的都是 A。这里假设两者深度不同。如果两个面刚好重合，`LEqual` 允许相等的深度通过，绘制顺序又可能影响画面。

### 2. 两个半透明方块

给两个方块换上常见的半透明配置。

```hlsl
ZTest LEqual
ZWrite Off
Blend SrcAlpha OneMinusSrcAlpha
```

这时两个方块都不写深度。假设场景里没有其他物体挡住它们，每画一次，颜色就按下面的方式混合。

```text
新颜色 = 当前颜色 × Alpha + 原有颜色 × (1 - Alpha)
```

开头的示意图用黑色背景，红、蓝两个方块的 Alpha 都是 0.5。在**线性颜色空间**中，只计算重叠处的 RGB。

| 绘制顺序 | 第一次混合后 | 第二次混合后 |
| --- | --- | --- |
| 先红后蓝 | (0.5, 0, 0) | (0.25, 0, 0.5) |
| 先蓝后红 | (0, 0, 0.5) | (0.5, 0, 0.25) |

后画的颜色占一半，先画的颜色混合了两次，只剩四分之一。开头的图里，先画蓝色 B、再画红色 A，才符合 A 在前、B 在后的空间关系。换成加法混合，交换顺序就可能看不出区别。

### 3. 不透明的墙和墙后的半透明粒子

墙先画，写入深度。粒子虽然后画，而且开了 `ZWrite Off`，但 `ZTest LEqual` 仍会拿粒子的深度和墙比较。被墙挡住的部分通不过测试，根本不会参与颜色混合。

所以只把材质的 RenderQueue 改成 4000，墙后的粒子仍可能看不见。手写 Shader 时，队列、深度测试、深度写入和混合可以分别设置。用材质面板切换 Surface Type 时，Shader 的编辑器可能会帮你同时改动其中几项。

[ZTest](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-ZTest.html) · [ZWrite](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-ZWrite.html) · [Blend](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-Blend.html)

## 伍、 用 Frame Debugger 验证绘制顺序<a id="_2"></a>

### 1. 改变队列和 Order

想验证开头的问题，可以在空场景里做一次对照。

1. 用一台正交相机，背景设为黑色。创建两个白色方形 Sprite，分别染成红色和蓝色，Alpha 都设为 0.5。让 A 离相机近、B 离相机远，画面中左右各露出一部分，中间重叠。
2. 给两个 Sprite 各用一份材质，方便单独改队列。两者使用普通 Alpha 混合，Sorting Layer 相同，Order 都是 0，队列都是 3000。
3. 打开 **Window → Analysis → Frame Debugger**，点击 Enable，找到这台相机的透明绘制事件。逐条往后看，应该先看到远处的 B，再看到近处的 A，重叠处偏红。
4. 退出抓帧，只把 B 的队列改成 3010，再抓一帧。此时应该先画 A，再画 B，重叠处偏蓝。接着把 B 的队列改成 2990，Order 改成 100，看看 B 是否仍然后画。
5. 再在两者中间放一块写入深度的不透明墙，挡住部分重叠区域。确认 Sprite 材质使用 `ZTest LEqual`。即使 B 的 Order 更大，墙挡住的那部分蓝色仍然画不出来。

### 2. 两个 Sorting Group 设置相同，会混在一起画吗

先隐藏墙，按第三章的例子搭两个角色，各在根节点上添加一个 Sorting Group。用四个不同颜色的半透明方块代替身体和武器，分别命名为 A1、A2、B1、B2。让它们部分重叠，子节点的本地 Z 都设为 0。四个方块的队列都设回 3000，两个身体的 Order 都是 0，两把武器都是 10。

每次改设置前先退出抓帧，改完再抓一帧。如果多个 Sprite 合成了一条绘制事件，可以给四个方块分别使用不同的纹理，方便逐个查看。

1. **关闭两个 Sorting Group**。A 近 B 远，观察 A1 和 B2，应该先看到 A 的身体，再看到 B 的武器。
2. **开启两个 Sorting Group**。两个组都用 Default，Order 都是 0。其他设置不动，这次应该先画 B2，再画 A1。
3. **交换两个根节点的远近**。看顺序是否变成 A1 → A2 → B1 → B2，两个角色整组交换了位置。
4. **把两个根节点移到同一深度**。这次只看 A1、A2 是否相邻，B1、B2 是否相邻。要指定 A 后画，再单独把 A 组的 Order 改成 1。

最后再做一次不透明对照。两个组的 Order 都恢复为 0，A 放在 5 米处，B 放在 10 米处。给四个部件换上队列为 2000、`ZWrite On`、`ZTest LEqual`、`Blend Off` 的不透明材质。在 Frame Debugger 里找到不透明颜色绘制事件，看看 A1 后面紧跟着 A2 还是 B1。交换远近再抓一次，记录两次顺序。URP 的相机设置、平台和深度预填充都可能影响排序，实际结果可能和第三章的自定义 SRP 实验不同。

排查时先看两个物体有没有进入同一台相机的同一个绘制阶段。**事件顺序和预期不同，先看有没有分组，再查排序层、Order、队列和距离。事件顺序符合预期，画面却不对，就查深度测试、深度写入和混合。**

[Unity Frame Debugger](https://docs.unity3d.com/2022.3/Documentation/Manual/FrameDebugger.html) · [原笔记参考《Unity 渲染层级 RenderQueue SortingLayer SortingOrder》](https://www.cnblogs.com/hiker-online/p/12489252.html)
