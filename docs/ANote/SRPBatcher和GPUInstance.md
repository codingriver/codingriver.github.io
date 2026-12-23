---
title: "SRPBatcher和GPUInstance"
date: "2022-03-10"
categories:
  - ANote
comments: true
draft: true
---
# SRPBatcher和GPUInstance

<a id="gpu-instancingunity"></a>

## GPU Instancing（以 Built-in 为例）

> `GPU Instancing` 是对相同 Mesh 的多份实例一起绘制，例如树和草等。
>
> 实例 ID 是 GPU 提供的系统值，HLSL 里用 `SV_InstanceID`，GLSL 里用 `gl_InstanceID`。比如同一次实例化绘制里的第 43 个实例，`gl_InstanceID` 就是 42。Shader 可以用 ID 取对应的矩阵和颜色。
>
> 以教程里的 Built-in Shader 为例，`UnityObjectToClipPos` 使用 `unity_ObjectToWorld`。开启实例化后，`UnityInstancing` 里的宏会按实例 ID 从矩阵数组里取当前物体的矩阵，原来的 `UnityObjectToClipPos` 调用可以照写。
>
> Jasper Flick 的教程详细说明了原理，也演示了怎么用 `lodfade` 支持 LOD 淡化。[(Jasper Flick) GPU Instancing](https://catlikecoding.com/unity/tutorials/rendering/part-19/)

**简要概括**

同一个 Pass 里，100 个物体逐个绘制需要 100 条 Draw Call，**合成一个实例批次后只需要 1 条 Draw Call，实例数为 100**。GPU 还是画 100 个物体，每个物体用自己的矩阵和颜色。如果原来就只设置了一次 Pass，合批后 SetPass Calls 可以还是 1。

**条件**

- 相同 Mesh 的物体
- 使用同一个材质球（例如共享材质球），材质开启 `Enable GPU Instancing`
- Shader 的对应 Pass 支持实例化

**为什么 GPU Instancing 支持 MaterialPropertyBlock（MPB）？**

比如上面 100 个物体共用一个白色的材质球，想把其中一个改成红色。可以用 MPB 单独给这个物体的 Renderer 设置 `_Color`，其他 99 个物体继续用材质球的颜色。

Shader 里需要把 `_Color` 声明为每实例属性。下面节选了声明和顶点着色器里取颜色的代码。

```hlsl
UNITY_INSTANCING_BUFFER_START(Props)
    UNITY_DEFINE_INSTANCED_PROP(float4, _Color)
UNITY_INSTANCING_BUFFER_END(Props)

// 在顶点着色器里，v 是带有实例 ID 的顶点输入
UNITY_SETUP_INSTANCE_ID(v);
float4 color = UNITY_ACCESS_INSTANCED_PROP(Props, _Color);
```

合批时 Unity 会把这 100 个物体的颜色收集起来，放到实例数据里。上面取颜色的过程可以简单理解为 `_Color[instanceID]`。这样一条 Draw Call 就可以画出 1 个红色和 99 个白色的物体。

*如果 MPB 里还放了 Shader 没有声明为每实例属性的材质属性，就会打断实例化合批。*

<a id="srp-batchersrp"></a>

## SRP Batcher（URP、HDRP 和自定义 SRP）

> 这个教程在 2.1 节讲 SRP Batcher，在 2.3 节讲自定义 SRP 里的 GPU Instancing。[(Jasper Flick) SRP Batcher](https://catlikecoding.com/unity/tutorials/custom-srp/draw-calls/)

材质属性写在 `UnityPerMaterial`，Unity 内置的每物体属性写在 `UnityPerDraw`。材质数据可以留在 GPU 缓冲区里，降低 CPU 为每条 Draw 准备数据和设置状态的开销。**原来逐个绘制的 100 个物体，仅使用 SRP Batcher 时仍然是 100 条 Draw Call。**

**条件**

- 同批使用兼容的 Shader Pass 和相同的 Shader 变体（Keywords 一致），允许不同材质球、不同 Mesh
- 普通网格和蒙皮网格都可以用，粒子走其他路径
- 看实际绘制顺序。中间插入了不同 Pass 或不同变体的绘制，就会拆批。可以在 Frame Debugger 里看批次中断的原因

**为什么 SRP Batcher 不支持 MPB？**

还是上面的例子。假设这个 Shader 把 `_Color` 当作普通材质属性，两个常量缓冲区的布局简化如下。

```hlsl
CBUFFER_START(UnityPerMaterial)
    float4 _Color;
CBUFFER_END

CBUFFER_START(UnityPerDraw)
    float4x4 unity_ObjectToWorld;
    float4x4 unity_WorldToObject;
    // 省略其他内置属性
CBUFFER_END
```

这 100 个物体复用同一份 `UnityPerMaterial`，里面的 `_Color` 是白色。用 MPB 给其中一个物体设置红色，改的是这个 Renderer 绘制时用的颜色。直接复用材质球的缓冲区，Shader 读到的还是白色。

**那能不能把红色写到 `UnityPerDraw` 里？**

`UnityPerDraw` 的布局由 Unity 规定，引擎按这个布局填入每个物体的矩阵等内置属性。Shader 编译时已经确定从 `UnityPerMaterial` 里读 `_Color`，往 `UnityPerDraw` 里多写一个颜色，Shader 也读不到。GPU 可以按物体读取自定义数据，前提是引擎和 Shader 约定好数据放在哪、怎么取。

*目前普通 `MeshRenderer` 使用 MPB 后会退出 SRP Batcher 路径。如果还满足 GPU Instancing 的条件，就可以走自动实例化。*

## SRP Batcher & GPU instancing的不同点和相同点

> Unity 2022.3／2023.2 的优先级是 **SRP Batcher 和 Static Batching > GPU Instancing > Dynamic Batching**。排在同一级的 SRP Batcher 和 Static Batching 可以一起用。URP/HDRP 里普通 `MeshRenderer` 同时满足 SRP Batcher 和传统自动实例化的条件时，优先走 SRP Batcher。
>
> 项目里也可以保留 SRP Batcher，同时用 `Graphics.RenderMeshInstanced` 显式画一批实例。Unity 6 的 GPU Resident Drawer 可以和 SRP Batcher 配合，通过 `BatchRendererGroup` 做硬件实例化。

|-|Static Batching|Dynamic Batching|GPU Instancing| SRP Batcher|
|-|-|-|-|-|
|优点|静态网格共用合并后的顶点和索引缓冲区|小网格满足条件时可以合并绘制|重复网格可以合成更少的 Draw Call|相同 Shader 变体的多材质绘制可降低 CPU 开销|
|缺点|合并几何占用额外内存，构建时合批可能增加包体|网格顶点变换占用 CPU，受顶点数和属性数限制|受 Mesh、材质和实例数据限制，收益视平台而定|需要兼容的 SRP 和 Shader|
|适用场景|静态场景，大量重复 Mesh 要留意内存|小网格、部分粒子和线条等|大量重复物体，例如树、草|同一 Shader 变体下的多材质场景|

> 参考
>
> [简书笔记](https://www.jianshu.com/p/f2a7e9ed9b89) · [(Unity Doc) GPU Instancing](https://docs.unity3d.com/2022.3/Documentation/Manual/GPUInstancing.html) · [(Unity Doc) 实例化 Shader 和 MPB](https://docs.unity3d.com/2022.3/Documentation/Manual/gpu-instancing-shader.html) · [(Unity Doc) SRP Batcher](https://docs.unity3d.com/2022.3/Documentation/Manual/SRPBatcher.html)
>
> [(Unity Doc) 合批优先级](https://docs.unity3d.com/2023.2/Documentation/Manual/optimizing-draw-calls.html) · [(Unity Doc) Unity 6 绘制优化](https://docs.unity3d.com/6000.0/Documentation/Manual/optimizing-draw-calls-choose-method.html)
