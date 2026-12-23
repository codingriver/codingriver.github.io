---
title: "Unity渲染顺序"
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

# Unity渲染顺序

一个红色方块 A 在前，一个蓝色方块 B 在后。把 B 的 `Order in Layer` 调到 100，能让它盖住 A 吗？

先看下面两幅图。两个半透明方块的位置、颜色和透明度都没改，只交换绘制顺序，重叠的地方就变了颜色。

![两个半透明方块重叠，先画红色 A 再画蓝色 B 时交叠处偏蓝，交换顺序后偏红](image/Unity渲染顺序/alpha-order.png)

换成两个普通的不透明方块，哪怕在 Frame Debugger 里看到 B 确实后画，重叠的地方通常还是红色。

这里有两个问题。**谁先画、谁后画**，看相机、渲染阶段和阶段内的排序。**画完以后能看到谁**，还要看每个像素的深度测试、深度写入和颜色混合。

下面以 Unity 2022.3 为例，主要看 URP 14 的 Universal Renderer（Forward）里一台相机的常规颜色绘制。涉及 Built-in 和 UI 的地方单独说明。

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

回到开头两个半透明方块。现在它们由同一台相机、同一个透明绘制 Pass 处理，先不加 Sorting Group。以常见的透明 Sprite 排序为例，前一项相同时再比较下一项。

1. **Sorting Layer**。在 Project Settings 的 Tags and Layers 里看 Sorting Layers 列表，排在上面的先画，下面的后画。看的是列表顺序，不能直接拿 `sortingLayerID` 比大小。GameObject 顶部的 Layer 用于相机剔除等用途，和这里的排序层是两项设置。
2. **Order in Layer**。同一排序层内数值小的先画，大的后画，脚本里对应 `Renderer.sortingOrder`。
3. **RenderQueue**。前两项相同时，队列值小的先画。
4. **排序距离**。以上条件相同时，透明物体通常从远到近画。默认透视相机按到相机的距离排序，正交相机按观察方向上的距离排序。2D 还可以指定自定义排序轴。

假设 Sorting Layers 列表里“背景”在上，“角色”在下。下表中 A 和 B 的三项设置依次是排序层、Order 和队列值。

| 红色 A | 蓝色 B | 谁先画，为什么 |
| --- | --- | --- |
| 角色，0，3000 | 背景，10，3010 | B 在背景层，先画 B |
| 角色，0，3000 | 角色，10，3010 | A 的 Order 小，先画 A |
| 角色，0，3000 | 角色，0，3010 | A 的队列值小，先画 A |
| 角色，0，3000 | 角色，0，3000 | B 离相机远，先画 B |

第一行尤其容易看错。B 的队列值更大，Order 也更大，但它在背景层，仍然先画。第二行只改了 B 的排序层，两个方块的绘制顺序就反过来了。

角色由身体、衣服、武器等多个 Sprite 拼成时，可以给角色根节点加 `Sorting Group`。两个角色之间先按组排序，组内再排各个部件。这样两个角色交错走动时，武器和身体就能作为一组参与外部排序。

**不透明物体也会按距离排吗？** URP 常用的 `CommonOpaque` 把距离相近的物体分到一组，大致从近到远画，组内还会考虑减少状态切换。部分平台或相机设置下，URP 会跳过这一步距离排序。自定义 Pass 可以另外指定筛选范围和排序规则。

[Unity 2D 排序规则](https://docs.unity3d.com/2022.3/Documentation/Manual/2DSorting.html) · [SortingCriteria](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Rendering.SortingCriteria.html) · [URP 的 DrawObjectsPass](https://github.com/Unity-Technologies/Graphics/blob/2022.3/staging/Packages/com.unity.render-pipelines.universal/Runtime/Passes/DrawObjectsPass.cs)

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

想验证开头的问题，可以在空场景里做一次对照。

1. 用一台正交相机，背景设为黑色。创建两个白色方形 Sprite，分别染成红色和蓝色，Alpha 都设为 0.5。让 A 离相机近、B 离相机远，画面中左右各露出一部分，中间重叠。
2. 两者使用同一 Sorting Layer、相同透明队列和普通 Alpha 混合。先把 A、B 的 Order 分别设为 0、100，再交换两个值，观察重叠处颜色。为了在抓帧里分清两次绘制，可以给它们分配两份参数一致的材质。
3. 打开 **Window → Analysis → Frame Debugger**，点击 Enable，找到这台相机的透明绘制事件。逐条往后看，记下哪个方块先出现，画完另一个以后重叠处变成什么颜色。
4. 再在两者中间放一块写入深度的不透明墙，挡住部分重叠区域。确认 Sprite 材质使用 `ZTest LEqual`。即使 B 的 Order 更大，墙挡住的那部分蓝色仍然画不出来。

排查时先看两个物体有没有进入同一台相机的同一个绘制阶段。**事件顺序和预期不同，就查排序层、Order、队列和距离。事件顺序符合预期，画面却不对，就查深度测试、深度写入和混合。**

[Unity Frame Debugger](https://docs.unity3d.com/2022.3/Documentation/Manual/FrameDebugger.html) · [原笔记参考《Unity 渲染层级 RenderQueue SortingLayer SortingOrder》](https://www.cnblogs.com/hiker-online/p/12489252.html)
