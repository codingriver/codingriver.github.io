---
title: "SRP Batcher 和 GPU Instancing"
date: "2022-03-10"
categories:
  - shader
tags:
  - Unity
  - Shader
  - 渲染
  - 合批优化
  - Draw Call
comments: true
---

# SRP Batcher 和 GPU Instancing

场景里有 100 个白色方块，排成 10 行 10 列。现在点选第 5 行第 3 个方块，把它改成红色。最简单的做法是复制一份材质球，改成红色，赋给这个方块。也可以让 100 个方块继续共用白色材质球，用 `MaterialPropertyBlock` 单独给选中的方块传一个红色。

两种做法画出来一样。打开 Frame Debugger，左边可能看到一个 SRP Batch，展开却有 100 条 Draw。右边如果成功合成一个实例批次，只有 1 条 Draw。**同样叫一批，为什么绘制次数差了 100 倍？**

![相同的 100 个方块，左边 100 个蓝框表示逐个绘制，右边一个绿色外框表示一次绘制 100 个实例](image/SRP-Batcher-and-GPU-Instancing/draws-and-instances.png)

图中每个框代表一条绘制命令。下面以 Unity 2022.3 为例，左边用 URP 14 的 SRP Batcher，右边用 Built-in 的传统 GPU Instancing。只看一台相机的一个不透明颜色 Pass，100 个方块都可见，每个方块只有一个子网格，先排除静态合批和动态合批。

## 壹、 一批要画几次

先把方块都恢复成白色。假设原来逐个绘制，材质和 Pass 可以一直复用。下面是这个例子里可能看到的计数。

| 绘制方式 | SetPass Calls | Draw Calls | 每次画几个 |
| --- | ---: | ---: | ---: |
| 逐个画 | 1 | 100 | 1 |
| 1 个 SRP Batch | 1 | 100 | 1 |
| 实例化，1 批 | 1 | 1 | 100 |
| 实例化，均分 2 批 | 1 | 2 | 50 |

**SetPass Calls** 统计 Unity 设置 Shader Pass 的次数。这里四种画法都可以只设置一次。**Draw Calls** 统计发出的绘制命令数。一条实例化绘制命令还带着实例数 `instanceCount`，告诉 GPU 这份网格要画几份。

Game 视图 Stats 里的 **Batches** 统计 Unity 处理的绘制批次。Frame Debugger 里的 **SRP Batch** 则把连续的一组绑定和绘制命令放在一起展示。想知道这一组里画了几次，可以直接看该事件详情中的 Draw Calls。

这几个数也推不出 CPU 向 GPU 队列提交了几次。比如一份命令缓冲区里可以记录多次状态设置和 100 条 Draw，再一起提交。[Unity Rendering Profiler](https://docs.unity3d.com/2022.3/Documentation/Manual/ProfilerRendering.html) · [SRP Batch 的事件详情](https://docs.unity3d.com/2022.3/Documentation/Manual/SRPBatcher.html)

## 贰、 SRP Batcher 还要画 100 次，省在哪儿<a id="srp-batchersrp"></a>

### 1. 两份材质球，100 份变换

把选中的方块换成红色材质球。现在有 99 个方块用白色材质，1 个用红色材质，每个方块都有自己的位置。以 URP 的 Unlit Shader 为例，先看颜色和位置分别放在哪里。

```hlsl
// 材质球的属性，节选自 URP 14 的 UnlitInput.hlsl
CBUFFER_START(UnityPerMaterial)
    float4 _BaseMap_ST;
    half4 _BaseColor;
    half _Cutoff;
    half _Surface;
CBUFFER_END

// 引擎提供的每物体数据，只列出两个矩阵
CBUFFER_START(UnityPerDraw)
    float4x4 unity_ObjectToWorld;
    float4x4 unity_WorldToObject;
    // ...
CBUFFER_END
```

`UnityPerMaterial` 保存材质属性。红色和白色两份材质各有自己的 `_BaseColor`，这些数据可以常驻 GPU 内存。只要材质内容没变，下一帧就能继续用。物体移动时，Unity 通过每物体数据更新矩阵。

假设下一帧只有选中的方块往右移了一格。它还是红色，变的是矩阵。SRP Batcher 可以复用已经准备好的材质数据，连续处理使用同一 Shader 变体的绘制，减少 CPU 反复准备数据和设置渲染状态的开销。

**因此，Draw Calls 仍然是 100，CPU 花在这 100 次绘制上的时间却可能缩短。** 两份材质可以在同一个 SRP Batch 里，网格也可以不同。能不能连续处理，还要看实际使用的 Pass、Shader 变体和绘制顺序。[URP 14 的材质属性声明](https://github.com/Unity-Technologies/Graphics/blob/2022.3/staging/Packages/com.unity.render-pipelines.universal/Shaders/UnlitInput.hlsl) · [Jasper Flick 的自定义 SRP 教程](https://catlikecoding.com/unity/tutorials/custom-srp/draw-calls/)

### 2. 为什么用 MPB 改颜色就退出了 SRP Batcher

换回白色材质。现在所有方块都引用同一份 `UnityPerMaterial`，里面的颜色是白色。只给选中的 Renderer 设置一个材质属性块（MaterialPropertyBlock，简称 MPB）。

```csharp
// selected 是选中方块的 MeshRenderer，只有一个材质槽
var block = new MaterialPropertyBlock();
selected.GetPropertyBlock(block);
block.SetColor("_BaseColor", Color.red);
selected.SetPropertyBlock(block);
```

这次红色只对选中的 Renderer 生效。把共享材质里的颜色直接改成红色，其他 99 个方块也会跟着变。继续原样绑定这份材质，Shader 又只能读到白色。Unity 2022.3 会把使用 MPB 的 Renderer 交给其他绘制路径处理，其余 99 个方块仍可以使用 SRP Batcher。

**既然矩阵可以每个物体都不同，为什么不把颜色也写进 `UnityPerDraw`？**

看上面的声明，Shader 编译时就确定了要从 `UnityPerMaterial` 的哪个位置读取 `_BaseColor`。`UnityPerDraw` 的布局由引擎规定，Unity 按这个布局填充内置属性。即使额外写入一个红色，原来的 Shader 也不会去那里取。要让每个方块拿到自己的颜色，CPU 和 Shader 得先约定好这组颜色存在哪里、怎么读。[SRP Batcher 兼容条件](https://docs.unity3d.com/2022.3/Documentation/Manual/SRPBatcher.html) · [Renderer.SetPropertyBlock](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Renderer.SetPropertyBlock.html)

## 叁、 GPU Instancing 怎么在一次绘制里取出 100 份颜色<a id="gpu-instancingunity"></a>

### 1. 先给 Shader 一个实例编号

这次 100 个方块共用同一个 Mesh、同一个子网格和同一份材质。假设它们能合成一批，CPU 准备好各自的矩阵和颜色，发出一条实例化绘制命令。

GPU 在执行这条命令时给顶点着色器提供实例编号。HLSL 里对应 `SV_InstanceID`，GLSL 里对应 `gl_InstanceID`。假设这批数据从 0 开始，正好按图中从左到右、从上到下的顺序排列，第 5 行第 3 个方块的索引就是 `4 × 10 + 2 = 42`。

这个方块的顶点都用第 42 号实例的矩阵和颜色。换一批或者改变绘制顺序，它的编号就可能变，所以选中方块时仍然用 Renderer 找到它。

### 2. 让颜色和矩阵一样按实例取值

下面换用 Built-in 管线的自定义 Shader，颜色属性叫 `_Tint`。节选自《Unity Draw Call 与合批优化原理》里的 `ThreeCubes`，其中 `Attributes` 带有 `UNITY_VERTEX_INPUT_INSTANCE_ID`。

```hlsl
#pragma multi_compile_instancing

UNITY_INSTANCING_BUFFER_START(Props)
    UNITY_DEFINE_INSTANCED_PROP(float4, _Tint)
UNITY_INSTANCING_BUFFER_END(Props)

Varyings Vert(Attributes input)
{
    UNITY_SETUP_INSTANCE_ID(input);
    Varyings output;
    output.position = UnityObjectToClipPos(input.vertex);
    output.color = UNITY_ACCESS_INSTANCED_PROP(Props, _Tint);
    return output;
}
```

`UNITY_SETUP_INSTANCE_ID` 先设置当前实例编号。Built-in 的 `UnityInstancing.cginc` 通过宏让 `unity_ObjectToWorld` 指向当前实例的变换矩阵，所以这里仍然可以用 `UnityObjectToClipPos`。取颜色的那一行，在普通实例化变体里可以理解为读取 `PropsArray[unity_InstanceID]._Tint`。

现在把材质球的 Tint 设成白色。给选中的方块传红色时，把前面脚本里的属性名改成这个 Shader 声明的 `_Tint`，从空的属性块开始。

```csharp
// 这个例子里，选中方块的属性块只存实例颜色
var block = new MaterialPropertyBlock();
block.SetColor("_Tint", Color.red);
selected.SetPropertyBlock(block);
```

合批时 Unity 收集各个 Renderer 的实例属性。只有选中方块提供了红色，另外 99 个方块沿用材质的默认白色。**同一条 Draw 里，每个实例都能按编号取到自己的颜色。**

如果再往 MPB 里放一个普通材质参数，比如这份 Shader 里的 `_Brightness`，情况就变了。它在一次绘制中只有一个值，选中的方块要单独调亮度，就得和其他方块分开画。只勾选材质上的 **Enable GPU Instancing**，也不会自动把所有颜色、亮度参数都变成每实例属性。

[完整 Shader 与三个 Cube 的实测数据](../u3d/Unity-draw-call-batching.md) · [Unity 实例化 Shader 和 MPB](https://docs.unity3d.com/2022.3/Documentation/Manual/gpu-instancing-shader.html) · [Jasper Flick 的 GPU Instancing 和 LOD 淡化示例](https://catlikecoding.com/unity/tutorials/rendering/part-19/)

## 肆、 两个开关都打开，Unity 会用哪个<a id="srp-batcher-gpu-instancing"></a>

在 Unity 2022.3 的 URP、HDRP 中，如果普通 `MeshRenderer` 同时符合 SRP Batcher 和传统自动实例化的条件，**Unity 优先使用 SRP Batcher**。所以勾上 Enable GPU Instancing 后，Frame Debugger 里可能仍然看到 100 条 Draw。

还有一个容易忽略的地方。只给第 43 个方块加 MPB，退出 SRP Batcher 的也只有这一个。剩下的 99 个还在原来的路径上，Unity 不会为了凑齐 100 个实例，把它们一起切换过来。

| 场景 | 优化方式 | 需要留意什么 |
| --- | --- | --- |
| 大量重复的路灯 | GPU Instancing | 网格、子网格、材质和 Pass 要匹配 |
| 材质多，变体少 | SRP Batcher | 切换变体可能拆批，MPB 会影响兼容性 |
| 静止的场景模型 | Static Batching | 合并后的几何数据占用额外内存 |
| 顶点很少的小网格 | Dynamic Batching | CPU 变换顶点的开销可能超过节省的时间 |

静态合批可以和 SRP Batcher 配合。物体成功参与静态合批后，Unity 会禁用它的传统自动实例化。普通网格和蒙皮网格都可以走 SRP Batcher，粒子不在这条路径里。`SkinnedMeshRenderer` 也不支持这里讲的传统自动实例化。

如果只想把一片路灯交给脚本统一绘制，可以用 `Graphics.RenderMeshInstanced` 显式传入网格、材质和实例矩阵，场景中的其他模型继续走 SRP Batcher。每批能放多少实例受平台和每实例数据量限制。如果路灯原来就有 Renderer，记得停用它们，免得同一批路灯画两遍。

**Unity 6** 还有 GPU Resident Drawer。它通过 `BatchRendererGroup` 使用硬件实例化，可以配合 SRP Batcher 工作。分析这条路径时，在 Frame Debugger 里找 **Hybrid Batch Group**。

[Unity 2022.3 合批优先级](https://docs.unity3d.com/2022.3/Documentation/Manual/optimizing-draw-calls.html) · [GPU Instancing](https://docs.unity3d.com/2022.3/Documentation/Manual/GPUInstancing.html) · [Graphics.RenderMeshInstanced](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Graphics.RenderMeshInstanced.html) · [Unity 6 的 GPU Resident Drawer](https://docs.unity3d.com/6000.0/Documentation/Manual/urp/gpu-resident-drawer.html)

## 伍、 用 Frame Debugger 对照两种画法

不用一开始就摆满 100 个方块。先放 3 个 Cube，让相机同时看到它们。关闭阴影，取消 Static，关闭动态合批。每次改完设置，打开 **Window → Analysis → Frame Debugger** 重新抓一帧，找到同一台相机的不透明颜色绘制。

1. **在 URP 里看 SRP Batch。** 开启 SRP Batcher，用两份 URP/Unlit 材质，除了颜色外设置一致。前两个 Cube 用白色，第三个用红色。选中 SRP Batch 看它包含几条 Draw。如果分成多批，对照相邻事件的 Shader Keywords 和批次中断原因。
2. **只给第三个 Cube 加 MPB。** 让它也用白色材质，用上面的 `_BaseColor` 代码把它改成红色。画面应该和上一步一样，观察第三个 Cube 的绘制事件去了哪里。实验结束时用 `selected.SetPropertyBlock(null)` 清掉这次覆盖。
3. **在 Built-in 里看实例数。** 用前文链接里的 `ThreeCubes` Shader，共用白色材质并开启实例化。在支持实例化的平台上，先只给第三个 Cube 覆盖 `_Tint`，看能否找到一条 Instances 为 3 的绘制。再给它覆盖普通属性 `_Brightness`，观察它是否单独画了。

如果实际结果和预期不同，先检查三个 Renderer 引用的材质资源是否相同，再看它们在这个 Pass 里能否排到一起。透明物体还受前后绘制顺序限制，两个相同材质的物体之间可能插入了别的绘制。[Unity 渲染顺序详解——从 Render Queue 到 Sorting Group](Unity渲染顺序.md)

最后回到最初的 100 个方块。想确认它们有没有合成一条绘制命令，看 Draw 和 Instances。想知道 SRP Batcher 到底省了多少 CPU 时间，在同一台设备、同一个场景中单独开关 SRP Batcher，用 Profiler 对照主线程和渲染线程的耗时。

原笔记参考 [SRP Batching & GPU Instance](https://www.jianshu.com/p/f2a7e9ed9b89)。
