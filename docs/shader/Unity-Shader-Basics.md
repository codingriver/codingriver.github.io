---
title: "Unity Shader 基础详解——从顶点数据到屏幕像素"
date: "2022-03-09"
categories:
  - shader
tags:
  - Unity
  - Shader
  - 图形学
  - 渲染管线
  - URP
comments: true
---

# Unity Shader 基础详解——从顶点数据到屏幕像素

<a id="shader"></a><a id="shader笔记"></a>

同一个球，Mesh 没换，灯光和相机也没动。第一张图看起来像个圆，第二张贴上了瓷砖，第三张连瓷砖边缘的凹槽都能看清楚。

![同一颗球分别输出纯色、颜色贴图和完整的光照结果](image/Unity-Shader-Basics/sphere.jpg)

仔细看第一张图，球上连明暗变化都没有，地上怎么还有它的影子？再看第三张，瓷砖一块块凸出来了，为什么球的外轮廓一点没变？

下面就拿这个球来说明。先看相机画球体颜色的这一次 Draw。

## 渲染管线速记（CPU 与 GPU）<a id="pipeline-summary"></a>

**模型数据 → 顶点 → 图元 → 片元 → 像素**

| 阶段 | 输入 | 主要工作 | 输出 |
| --- | --- | --- | --- |
| CPU 应用 | 场景和相机 | 剔除、排序、准备绘制 | 绘制命令 |
| 顶点处理 | 顶点、矩阵 | 变换位置，传递属性 | 裁剪坐标和属性 |
| 图元处理与光栅化 | 顶点和索引 | 组装、裁剪、光栅化、插值 | 片元及其属性 |
| 片元处理 | 属性、纹理、灯光 | 采样纹理，计算光照 | 片元颜色 |
| 输出合并 | 片元和缓冲区数据 | 测试、混合、写入 | 更新后的渲染目标 |

拿球面上的一个三角形来说，记住这五个问题就行。

> **CPU 应用**　画什么，先画谁？
>
> **顶点处理**　顶点变换后在哪里？
>
> **图元处理与光栅化**　三角形覆盖哪里，每个位置的 UV 是多少？
>
> **片元处理**　这个位置应该输出什么颜色？
>
> **输出合并**　能不能写进去，写进去以后是什么颜色？

**渲染管线整体流程**<a id="pipeline-flow"></a>

把上面五步展开，看看我们写的两个函数 `Vert` 和 `Frag` 分别在哪一步执行。

<pre><strong>CPU</strong>
└─ <strong>1. 应用阶段</strong>
   ├─ 按层筛选、视锥体剔除
   ├─ 遮挡剔除（开启时）
   ├─ 排序、组织批次、准备渲染数据
   ├─ 设置渲染状态（SetPass 等）
   ├─ 记录绘制命令（Draw Call）
   └─ 提交命令缓冲（Submit）
   ↓
<strong>GPU</strong>
├─ <strong>2. 顶点处理</strong>
│  ├─ 按索引读取顶点数据
│  └─ 顶点着色器（Vert）
│     ├─ MVP 变换，输出裁剪空间坐标
│     └─ 传递 UV、法线、世界坐标等
│
├─ <strong>3. 图元处理与光栅化</strong>
│  ├─ 图元装配，组成三角形
│  ├─ 裁剪（Clipping）
│  ├─ 透视除法，得到 NDC
│  ├─ 视口变换，映射到屏幕
│  ├─ 面剔除（Cull）
│  ├─ 光栅化，确定覆盖的采样点
│  └─ 插值，得到片元的 UV、法线等
│
├─ <strong>4. 片元处理</strong>
│  └─ 片元着色器（Frag）
│     ├─ 采样颜色贴图和法线贴图
│     ├─ 计算光照和阴影
│     └─ 输出片元颜色
│
└─ <strong>5. 输出合并</strong>
   ├─ 模板测试（Stencil）
   ├─ 深度测试（ZTest）
   ├─ 颜色混合（Blend）
   └─ 按设置更新颜色、深度和模板
   ↓
当前渲染目标
   ↓
后续绘制、后处理（如有）、最终显示</pre>

上面列的是逻辑顺序。一次提交可以包含多条 Draw，GPU 也可以并行处理很多顶点和片元。满足条件时，深度测试可以提前到片元着色器之前执行（Early-Z），被挡住的片元就有机会省掉后面的光照计算。模板测试也可能提前执行。

回头看开头的三个球。前面三步都一样，区别就在第 4 步的 `Frag` 里。第一个直接返回纯色，第二个返回贴图颜色，第三个再加上光照和阴影。至于地上的影子，还要看球参加的另一次绘制。

[下载 Unity 示例工程 ShaderStudy.zip](download/ShaderStudy.zip) · [直接看十步效果和完整 Shader](#sphere-demo) · [遇到问题先查这里](#debug-shader)

示例用 **Unity 2022.3.62f1、URP 14.0.12、Universal Renderer 的 Forward 路径、Linear 颜色空间**。解压后用 Unity Hub 打开 `ShaderStudy` 目录，在 `Assets/ShaderLabDemo` 下双击 `ShaderStudy.unity`，切到 Game 视图，宽高比设成 1∶1。选中 `Steps.mat`，把 `Step` 从 0 调到 9，停在整数上看效果。无需进入播放模式。

## 壹、 从 Mesh 到一次绘制<a id="_1"></a><a id="渲染管线流程"></a>

### 1. Mesh、Renderer、Material 和 Shader

在 Hierarchy 中选中 `Study Sphere`，先看 Inspector。

| 在哪里看 | 放了什么 | 在例子里改一下 |
| --- | --- | --- |
| Mesh Filter → Mesh | 顶点、索引、UV、法线等 | 换成 Cube，球变成了方块 |
| Transform | 位置、旋转和缩放 | 转动球，贴图跟着转 |
| Mesh Renderer | 绘制这个网格所用的材质、投影和接收阴影等设置 | 关闭组件，球和它投下的影子都消失 |
| Material | 使用哪个 Shader，传给它哪些纹理和参数 | 给球换上 `Solid.mat`，瓷砖就没了 |
| Shader | 有哪些 Pass，各个 Pass 怎么处理顶点和片元、使用什么渲染状态 | 同一个 `Sphere.shader`，改 `_Step` 可以看到不同的中间结果 |

一个 Shader 可以给很多材质球用。两颗球用同一个 Shader，一颗用红色贴图，一颗用蓝色贴图，区别可以只在材质里。反过来，如果它们共用同一份材质，直接修改这份材质的颜色，两颗球都会变。

### 2. CPU 做了什么<a id="cpu"></a><a id="cpu应用程序渲染逻辑"></a>

相机只看得到场景的一部分。Unity 会根据相机的 Culling Mask、视锥体和包围盒等筛选 Renderer，开启遮挡剔除时还可能排除被挡住的物体。接下来，渲染管线在各自的绘制阶段筛选、排序，选择合适的 Shader Pass，绑定网格、纹理和参数，记录绘制命令。

这里有个容易误解的地方。球每帧都在旋转，CPU 要把球的所有顶点重新算一遍，再传给 GPU 吗？

对普通的静态网格，顶点和索引缓冲可以一直复用。球转了，更新物体的变换数据就可以了。后面顶点着色器用新的矩阵计算每个顶点的位置。

- **SetPass Calls** 统计 Unity 设置 Shader Pass 的次数。连续几次绘制可以沿用同一个 Pass。
- **Draw Calls** 统计绘制调用。一条实例化绘制命令可以画多个实例。
- **提交命令缓冲** 时，里面可以已经记录了多条绘制命令。不能根据上面两个数推算 CPU 向 GPU 队列提交了几次。

想看 100 个物体为什么有时画 100 次，有时只画 1 次，可以看[《SRP Batcher 和 GPU Instancing》](SRP-Batcher-and-GPU-Instancing.md)。

### 3. GPU 拿到绘制命令后做了什么<a id="gpu"></a><a id="gpu渲染管线"></a>

![从 CPU 准备命令到 GPU 处理三角形和写入渲染目标，深蓝色标出顶点和片元着色器](image/Unity-Shader-Basics/pipeline.png)

拿相机绘制球体颜色的这一次 Draw 来看，图里深蓝色的两块就是下面要写的代码。中间还有图元装配、裁剪、光栅化和插值。这些工作 GPU 会帮我们做，不需要在 Shader 里写个循环，把三角形里的像素一个个找出来。

同一个三角形，离相机远时可能只盖住几个像素，靠近后却能占满半个屏幕。三个顶点没变，片元着色器要做的工作却可能多出很多。

## 贰、 从一个纯色 Shader 看懂 ShaderLab 和 HLSL

### 1. 哪部分是 ShaderLab，哪部分是 HLSL

打开工程中的 `Solid.shader`。先把 `Solid.mat` 拖给球，改一下材质面板上的 Color。再转动场景里的平行光，球的颜色会跟着变吗？

```hlsl
Shader "CodingRiver/Solid"
{
    Properties { _Color ("Color", Color) = (0.25, 0.75, 0.85, 1) }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Geometry" }
        Pass
        {
            Tags { "LightMode"="SRPDefaultUnlit" }
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _Color;
            CBUFFER_END

            struct Attributes { float3 positionOS : POSITION; };
            struct Varyings { float4 positionCS : SV_POSITION; };

            Varyings Vert(Attributes v)
            {
                Varyings o;
                o.positionCS = TransformObjectToHClip(v.positionOS);
                return o;
            }

            half4 Frag(Varyings i) : SV_Target
            {
                return _Color;
            }
            ENDHLSL
        }
    }
}
```

光源转了一圈，地面的明暗变了，球本身的颜色没变。原因很简单，`Frag` 只返回了 `_Color`，根本没读光源数据。

| 代码 | 作用 |
| --- | --- |
| `Shader "CodingRiver/Solid"` | 在材质的 Shader 选择菜单中使用这个名字 |
| `Properties` | 声明可以随材质保存的属性，例如颜色、贴图和浮点数 |
| `SubShader` | 提供一套实现。Unity 选择和当前渲染管线、硬件等条件匹配的实现 |
| `Pass` | 定义一次绘制所需的程序和状态。管线根据当前任务选择匹配的 Pass |
| `Tags` | 这里用 `RenderPipeline` 指定 URP，用 `Queue` 设置默认队列，用 `LightMode` 标识 Pass 用途 |
| `HLSLPROGRAM` 到 `ENDHLSL` | 这段里写 HLSL，两个 `#pragma` 分别指定顶点和片元入口函数 |

外面组织这些内容的语法叫 **ShaderLab**。在 Unity 里写顶点和片元程序一般用 **HLSL**，再由 Unity 的编译工具处理目标平台差异。旧工程里的 `CGPROGRAM`、`UnityCG.cginc` 很常见。OpenGL、Metal、WebGPU 还会分别遇到 GLSL、MSL 和 WGSL，读这篇文章只需要看懂上面的 ShaderLab 和 HLSL。

材质面板有一个 Color，为什么 HLSL 里又声明了一次 `_Color`？前者让 Unity 知道材质要保存这个属性，后者让 GPU 程序知道怎么读取它。URP 中把材质常量统一放在 `UnityPerMaterial` 里，各个 Pass 使用一致的布局，这是兼容 SRP Batcher 的条件之一。纹理和采样器在常量缓冲区外声明。

### 2. 顶点程序和片元程序怎么对接

`Attributes` 接收网格的数据，`Varyings` 把顶点阶段的结果传下去。冒号后面的 `POSITION` 等叫做**语义**。

| 语义 | 这次用来做什么 |
| --- | --- |
| `POSITION`、`NORMAL`、`TANGENT` | 从 Mesh 取出顶点位置、法线和切线 |
| `TEXCOORD0` | 作为顶点输入时读取第一套 UV |
| `TEXCOORD0～3` | 在阶段之间传递自定义数据。除了 UV，还可以传世界坐标、法线等 |
| `SV_POSITION` | 顶点阶段输出的裁剪空间位置。到了片元输入端，已经是光栅化后的窗口位置等信息 |
| `SV_Target` | 片元阶段输出给颜色目标的值 |

`Vert` 和 `Frag` 之间找不到函数调用，`Vert` 也没有把返回值直接传给 `Frag`。中间发生了什么？先看 `TransformObjectToHClip` 这一行。

[Unity 的 HLSL](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-ShaderPrograms.html) · [URP 基础 Shader](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/writing-shaders-urp-basic-unlit-structure.html) · [URP 的 Pass 标签](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/urp-shaders/urp-shaderlab-pass-tags.html)

## 叁、 经过 MVP 变换，顶点落在哪里<a id="_3"></a><a id="空间变换"></a>

### 1. 位置和方向为什么要多一个 w

假设球向右移动了 10 个单位。球心跟着移动，球顶朝上的方向会跟着向右偏吗？当然不会。

用齐次坐标表示时，给位置补一个 1，给方向补一个 0。下面只看平移，矩阵最后一列的平移量要乘上 w。

$$
M =
\begin{bmatrix}
1 & 0 & 0 & 10 \\
0 & 1 & 0 & 0 \\
0 & 0 & 1 & 0 \\
0 & 0 & 0 & 1
\end{bmatrix}
$$

| 输入 | 左乘 M 之后 | 结果 |
| --- | --- | --- |
| 位置 `(1, 0, 0, 1)` | `(1 + 10 × 1, 0, 0, 1)` | 向右移动 10 |
| 方向 `(1, 0, 0, 0)` | `(1 + 10 × 0, 0, 0, 0)` | 方向不变 |

这里的 0 和 1 是做仿射变换时的约定。经过透视投影以后，裁剪坐标里的 w 还有别的用处。

### 2. M、V、P 分别做什么

$$
p_{clip} = P V M p_{object}
$$

按列向量写，从右往左算。M 把模型摆到世界里，V 让我们站到相机的位置看它，P 决定视野有多大、近处和远处怎么投影。

| 所在空间 | 这时候坐标相对于什么 | URP 里常用的写法 |
| --- | --- | --- |
| 模型空间 OS | 模型自己的原点 | `v.positionOS` |
| 世界空间 WS | 场景的世界原点 | `TransformObjectToWorld` |
| 观察空间 VS | 相机，Unity 常用的观察空间中相机看向负 Z | `TransformWorldToView` |
| 裁剪空间 CS | 投影后的齐次坐标 | `TransformWorldToHClip` |
| NDC | 裁剪坐标 xyz 分别除以 w | 光栅化前由硬件处理 |
| 屏幕空间 | 当前视口上的位置 | 片元输入的 `SV_POSITION.xy` |

`TransformObjectToHClip` 把模型空间到齐次裁剪空间的几步合起来了。这里的 H 是 Homogeneous，函数返回 `float4`。**不要在顶点着色器返回前自己把 w 除掉再改成 1。** 后面裁剪和透视校正插值还要用它。

### 3. 算一下近大远小

为了方便手算，另取一台正方形视口的相机，分辨率 800 × 800，竖直 FOV 为 90°，近裁剪面 1，远裁剪面 9。相机在世界坐标 `(0, 0, -2)`，朝世界 +Z 看，向上是 +Y。模型没有旋转和缩放，只向右移了 0.5。

取模型上的一个顶点 `(0.5, 0, 0)`。下面用右手观察空间、NDC 深度从 0 到 1、近处为 0 的投影举例，便于看清每一项。真机使用的投影矩阵还可能包含 Y 翻转和反向 Z。

$$
M=\begin{bmatrix}
1&0&0&0.5\\
0&1&0&0\\
0&0&1&0\\
0&0&0&1
\end{bmatrix}
$$

$$
V=\begin{bmatrix}
1&0&0&0\\
0&1&0&0\\
0&0&-1&-2\\
0&0&0&1
\end{bmatrix}
$$

$$
P=\begin{bmatrix}
1&0&0&0\\
0&1&0&0\\
0&0&-9/8&-9/8\\
0&0&-1&0
\end{bmatrix}
$$

| 计算 | 结果 |
| --- | --- |
| 模型坐标补上 w | `(0.5, 0, 0, 1)` |
| 乘 M | `(1, 0, 0, 1)` |
| 乘 V | `(1, 0, -2, 1)` |
| 乘 P | `(1, 0, 1.125, 2)` |
| xyz 除以 w | `(0.5, 0, 0.5625)` |
| 映射到视口 | `x = (0.5 × 0.5 + 0.5) × 800 = 600`，`y = 400` |

现在把物体沿着相机的朝向推远 2 个单位。观察空间的 z 变成了 -4，裁剪坐标的 w 变成了 4。原来 x 除以 2，现在除以 4，屏幕横坐标就从 600 变成了 500。

![相机右侧相同的世界距离，在深度 2 和 4 时，投影位置距屏幕中心分别为 200 和 100 像素](image/Unity-Shader-Basics/projection.png)

两个点到画面中心的距离分别为 200 和 100 像素。同样大小的物体，距离加倍，投影宽度减半，这就是透视相机的近大远小。正交相机没有这个随距离变化的缩放。

## 肆、 光栅化与插值，RGB 和 UV 从哪里来

### 1. 图元装配、裁剪和背面剔除

Mesh 里有一组顶点，索引告诉 GPU 哪几个顶点组成一个三角形。一个四边形可以用四个顶点和两组三角形索引表示。两个三角形共用一条边，GPU 还有机会复用已经处理过的顶点结果。硬边、UV 接缝两边即使位置相同，法线或 UV 不同也往往需要拆成不同的顶点。

顶点处理后，按图元看它和视锥的关系。整个三角形都在某个裁剪平面外，可以丢掉。只有一个角伸出去呢？沿裁剪边界切开，保留里面的部分，交点也会生成相应的属性。

上一节为了算屏幕坐标直接做了除法。实际在除法前就可以用齐次坐标比较。以刚才的投影为例，保留下来的点要满足 `-w ≤ x ≤ w`、`-w ≤ y ≤ w`、`0 ≤ z ≤ w`。OpenGL 传统约定下 z 的范围是 `-w～w`。裁剪空间和除完 w 的 NDC 要分开看。

再看三角形的朝向。按 [Unity 网格的约定](https://docs.unity3d.com/2022.3/Documentation/Manual/AnatomyofaMesh.html)，从正面看，索引按顺时针排列。默认 `Cull Back` 剔除背面，`Cull Front` 剔除正面，`Cull Off` 两面都画。自建网格只有从背后才能看见，先检查索引顺序。改变法线的方向会影响光照，不能靠它修复三角形的绕序。

### 2. 顶点颜色是怎么插值的

![顺时针的 A、B、C 三个顶点分别为红、绿、蓝，右图显示三角形内部的插值，P 在重心](image/Unity-Shader-Basics/interpolation.png)

先让三个顶点深度相同。A、B、C 的颜色分别为红、绿、蓝。P 在三角形重心，三个顶点对 P 的权重都是 1/3。

```text
P = (1,0,0) × 1/3 + (0,1,0) × 1/3 + (0,0,1) × 1/3
  = (1/3, 1/3, 1/3)
```

所以 P 是灰色。P 越靠近 A，红色的权重就越大。这三个权重叫作重心坐标。换成 UV、世界坐标，也可以用类似的方法算出来。法线插值后长度可能不再是 1，做点积前还要重新归一化。

### 3. 为什么不能直接拿屏幕距离来插值

还是上一节那两个点。假设它们是一条边的两个端点，近端 U 为 0，远端 U 为 1，屏幕横坐标分别是 600 和 500。屏幕正中间的 550，U 是多少？

如果按屏幕距离平均，结果是 0.5。但取这条边在三维空间里的中点，深度是 3，投影到屏幕的位置为 `(1/3 × 0.5 + 0.5) × 800 ≈ 533.3`，根本不在 550。

默认的透视校正插值会用到各顶点的 w。屏幕中点两端的权重相同，分别为 0.5。

$$
u = \frac{0.5 \times 0 / 2 + 0.5 \times 1 / 4}
         {0.5 / 2 + 0.5 / 4}
  = \frac{1}{3}
$$

所以这里应该读到 U 为 1/3 的位置。在普通透视相机下，把 UV 通过 `TEXCOORD` 正常传下去就可以了，硬件会处理这一步。

光栅化确定三角形覆盖哪些采样点。**片元**可以理解为这次绘制在某个位置产生的一份候选结果。多个三角形都可能覆盖同一个像素，片元可能被丢弃，也可能跟原来的颜色混合。开启 MSAA 后，一个像素还可以有多个覆盖采样点。顶点数、片元着色器执行次数和最终像素数自然不会一一对应。

## 伍、 从 UV 到纹理采样和 Mipmap<a id="_6"></a><a id="纹理"></a>

### 1. 先输出 UV，再采样纹理

给球换回 `Steps.mat`，依次把 Step 设为 1、2、3。

![左图把 UV 写入红绿通道，中图采样瓷砖贴图，右图把世界空间法线映射为颜色](image/Unity-Shader-Basics/inputs.jpg)

把 U 当成红色，V 当成绿色，就能看出贴图在球上是怎样展开的。第三张图先放着，后面看法线的时候再用。

```hlsl
// 顶点阶段
o.uv = TRANSFORM_TEX(v.uv, _BaseMap);

// 片元阶段，先用这一行检查 UV
return half4(i.uv, 0, 1);

// 检查完，把上面的 return 换成下面这一行
// return SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.uv);
```

`TRANSFORM_TEX` 在这里相当于 `v.uv * _BaseMap_ST.xy + _BaseMap_ST.zw`。前两个数是 Tiling，后两个数是 Offset。假设原始 UV 是 `(0.3, 0.4)`，Tiling 设为 `(2, 1)`，Offset 设为 `(0.1, 0)`，得到的 UV 就是 `(0.7, 0.4)`。

把 Tiling 的 X 改成 2，球面横向能看到两遍瓷砖。第 1 步直接输出颜色时，大于 1 的部分在普通显示目标里会饱和。想看重复的 UV 可以临时输出 `frac(i.uv)`。第 2 步真正采样时，超出范围怎么办由采样器的 Wrap Mode 决定。

### 2. Wrap Mode、Filter Mode 和 Mipmap

| 现象 | 可以怎么试 |
| --- | --- |
| U 到了 1.2 | Repeat 回到 0.2，Clamp 停在右边缘，Mirror 折回到 0.8 |
| 放大一张很小的图 | Point 取最近的纹素，Bilinear 在同一层对相邻纹素插值 |
| 球离相机越来越远，瓷砖缝开始闪 | 开启 Mipmap，让采样器可以选择预先缩小的图 |
| 两层 Mipmap 的交界很明显 | Trilinear 还会在相邻两层之间插值 |
| 斜着看地面，远处一片模糊 | 提高各向异性过滤等级，对比清晰度和采样开销 |

屏幕上的一个像素，近看可能只覆盖半个纹素，远看可能覆盖十几个。普通片元采样会利用相邻片元 UV 的变化来估计覆盖范围。Mipmap 的选择和纹理的屏幕覆盖情况有关，同一个球的不同部位也可能用到不同层级。

### 3. 这些贴图里存的是什么

![同一套 UV 对应的瓷砖颜色贴图和切线空间法线贴图](image/Unity-Shader-Basics/maps.png)

| 纹理 | 读取后怎么用 |
| --- | --- |
| Base Map、Emissive | 提供表面基础颜色、自发光颜色 |
| Normal Map | 解码得到扰动后的法线，改变光照方向关系 |
| 金属度、粗糙度、平滑度、AO、遮罩 | 通道里存的是参数。AO 常用来近似凹角处间接光受到的遮蔽 |
| Height | 常见的视差映射用高度偏移 UV。要改变模型轮廓，还得真正移动几何顶点 |
| Ramp、LUT | 把计算结果当查找坐标，例如用明暗系数查一条卡通色带 |
| Cubemap | 用一个三维方向采样环境 |
| RenderTexture | 给相机或某个 Pass 做渲染目标，后续又可以把它当纹理读取 |

颜色纹理的 RGB、粗糙度贴图中的 R、法线贴图中的 R 都可以是 0.5。这三个 0.5 传到 Shader 中，用法完全不同。

### 4. float、half、fixed 怎么选<a id="_4"></a><a id="类型长度"></a>

这个例子里，位置和 UV 用 `float`，归一化的方向、颜色等用 `half`。`float` 通常是 32 位，`half` 的实际精度取决于硬件和编译设置。旧 Shader 里常见的 `fixed` 在许多后端会映射到 `half` 或 `float`，新写 URP Shader 可以先从前两种选。

举个容易看到差异的例子。一张 4096 宽的纹理，往右移动一个纹素，U 增加 `1/4096`。在 0.5 附近，真正的半精度浮点数往上相邻两个值就相差 `1/2048`。加了偏移量还有可能落回原值。碰到采样偏移不准、远处抖动或高光出现异常，先换成 `float` 对照，再决定哪些地方值得降低精度。

[URP 纹理采样示例](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/writing-shaders-urp-unlit-texture.html) · [Unity HLSL 数据类型](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-DataTypesAndPrecision.html)

## 陆、 贴图里的 0.5 到了 Shader 里还是 0.5 吗<a id="gammagamma-correct"></a><a id="gamma校正gamma-correct"></a>

### 1. Gamma、Linear 和 sRGB<a id="srgb"></a><a id="srgb纹理"></a><a id="linear"></a><a id="linear模式"></a>

美术给了一张中灰色的图，RGB 三个通道的 sRGB 编码值都是 0.5。在 Linear 工程中，给它勾上 `sRGB (Color Texture)`，用普通的 sRGB 纹理采样，拿到的 RGB 大约是 `(0.214, 0.214, 0.214)`。

| sRGB 编码值 | 解码后的线性值 |
| ---: | ---: |
| 0.00 | 0.000 |
| 0.25 | 0.051 |
| 0.50 | 0.214 |
| 0.75 | 0.523 |
| 1.00 | 1.000 |

平常说的 `pow(c, 2.2)` 只是近似。标准 sRGB 解码对每个 RGB 通道使用分段函数，低于或等于 0.04045 时直接除以 12.92，其余部分用 `pow((c + 0.055) / 1.055, 2.4)`。Alpha 通道不参与这种 sRGB 转换。

**为什么把贴图直接输出，看到的还是原来的灰色？** 对普通 SDR 输出，采样时 RGB 从 sRGB 解码到线性值，最后写入启用 sRGB 转换的颜色目标时又编码回去了。中间如果再手动做一次 `pow`，颜色就不对了。

把一束白光的强度调到一半，忽略其他光照。线性值从 0.214 变成 0.107，编码回 sRGB 约为 0.361。直接把贴图的 0.5 乘 0.5 得到 0.25，就会偏暗。这也是我们在线性空间里算光照的原因。

- 美术按 sRGB 制作的普通颜色图，通常勾选 sRGB。
- 粗糙度、金属度、AO、Flow Map 等数据图，通常关闭 sRGB。粗糙度写的是 0.5，就希望读到接近 0.5。
- 法线贴图选择 `Texture Type → Normal map`，配合对应的解码函数。贴图里存储的通道值还要还原成方向。

[Unity 颜色工作流](https://docs.unity3d.com/2022.3/Documentation/Manual/LinearRendering-LinearOrGammaWorkflow.html) · [sRGB 传递函数](https://www.w3.org/TR/css-color-4/#predefined-sRGB)

### 2. 开了 HDR，为什么没看到泛光<a id="linearsrgbhdr"></a><a id="linear和srgbhdr区别"></a><a id="hdrhigh-dynamic-range"></a>

假设灯泡中心的亮度是 4，外面一圈是 1.5。直接写进只保留 0～1 的普通归一化颜色缓冲，两个位置都变成 1，后面想单独提取大于 2 的位置已经来不及了。

**HDR 渲染**可以在中间缓冲里保留超过 1 的亮度。URP 要检查管线资源和相机上的 HDR 设置，Forward 也可以用。显示器是否支持 HDR 输出是另一件事。

<a id="tone-mapping"></a><a id="色调映射tone-mapping"></a>

**Tone Mapping** 把场景亮度映射到目标显示范围。用最简单的 `x / (1 + x)` 算一下，4 变成 0.8，1.5 变成 0.6，亮度差别还在。这是用来说明原理的曲线，和 URP 里的 ACES 模式有区别。

<a id="bloom"></a><a id="泛光-bloom"></a><a id="_18"></a><a id="光晕"></a>

**Bloom** 从画面中提取较亮的部分，模糊以后再叠回去，灯泡周围才会出现光晕。只打开 HDR 不会自动多出这道光。需要检查相机后处理、Volume 的作用范围、Bloom 的强度和阈值。本文的球体对照图关闭了后处理，白色亮斑来自光照或反射。

## 柒、 ZTest 和 Blend 怎样影响最终颜色

### 1. 深度测试和深度写入

在球和相机之间放一块半透明玻璃，再把一堵不透明的墙插在中间。相机离墙 2 米，离玻璃 3 米，离球 5 米。常规情况下，先画不透明物体，再画这块玻璃。

| 设置 | 控制什么 |
| --- | --- |
| `ZTest LEqual` | 按 Unity 的常用深度约定，当前片元比已有表面近或一样近时通过 |
| `ZWrite On / Off` | 通过测试后是否把当前深度写入深度缓冲 |
| `Stencil` | 用模板缓冲中的整数做比较或标记，例如只允许在指定区域绘制 |
| `ColorMask` | 哪些颜色通道允许写入。`ColorMask 0` 仍可写深度 |
| `Blend` | 通过测试的片元输出怎样与目标中已有的颜色组合 |

玻璃常用 `ZWrite Off`，为什么还要 `ZTest LEqual`？看两个位置。

- **墙挡住的位置**，深度缓冲里是墙，玻璃在墙后，测试失败。即使玻璃后画，也不能给墙染色。
- **墙旁边露出球的位置**，深度缓冲里是球，玻璃在球前，测试通过。玻璃的颜色可以和球混合，深度缓冲里仍保留球的深度。

这里用米说明远近，GPU 实际比较的是投影后的深度值。普通透视深度和相机距离不是线性关系。还有些平台会使用反向 Z，自己读深度纹理时要特别注意。

### 2. Blend 的两个参数分别乘谁<a id="_2"></a><a id="颜色混合"></a>

假设这块玻璃是透明阶段第一个绘制的物体。它要跟谁混合？

跟**当前颜色目标同一位置已经保存的颜色**混合。里面可能是球、天空盒，也可能只是清屏颜色。后面再画一块玻璃，读到的目标颜色已经包含第一块玻璃的混合结果。如果中途换了 RenderTexture，就要看新目标里有什么。

```hlsl
Blend SrcAlpha OneMinusSrcAlpha
```

默认 `BlendOp Add` 下，第一个因子乘源颜色 Src，也就是这次片元输出。第二个因子乘目标颜色 Dst，也就是当前颜色缓冲里已有的值。先只看 RGB。

$$
C_{out}=C_{src}\times A_{src}+C_{dst}\times(1-A_{src})
$$

假设球在这个位置是蓝色 `(0, 0, 1)`，玻璃是红色 `(1, 0, 0)`，Alpha 为 0.25。线性空间里算出来是 `(0.25, 0, 0.75)`。再覆盖一层 Alpha 为 0.5 的绿色玻璃，结果变成 `(0.125, 0.5, 0.375)`。两块玻璃交换顺序，结果就不同了。

| 常见用途 | ShaderLab 写法 | RGB 效果 |
| --- | --- | --- |
| 普通透明 | `Blend SrcAlpha OneMinusSrcAlpha` | 按源 Alpha 混合 |
| 预乘透明 | `Blend One OneMinusSrcAlpha` | 送进来的源 RGB 已乘过 Alpha |
| 粒子叠加 | `Blend SrcAlpha One` | 目标上加一份带权重的源颜色 |
| 相加 | `Blend One One` | 两份颜色相加 |
| 正片叠底 | `Blend DstColor Zero` | 源和目标逐通道相乘 |
| 滤色 | `Blend One OneMinusSrcColor` | 白色变白，黑色保持原图，假设输入在 0～1 |
| 变暗或变亮 | `Blend One One` 配合 `BlendOp Min` 或 `Max` | 逐通道取较小值或较大值 |

如果 RenderTexture 的 Alpha 后面还要用，就要单独检查 Alpha 的公式。普通非预乘源颜色想得到 `Aout = As + Ad × (1 - As)`，可以写 `Blend SrcAlpha OneMinusSrcAlpha, One OneMinusSrcAlpha`。逗号后面两个因子单独管 Alpha。

### 3. 树叶的透明和玻璃一样吗

树叶的空隙可以直接 `clip(alpha - cutoff)`，小于阈值就丢弃。保留下来的部分通常像不透明物体一样写深度。玻璃要透出后面的颜色，一般开启混合，关闭深度写入。只改 `Queue` 或只把返回值的 Alpha 改成 0.5，都不能保证半透明效果。

在本文的 URP Forward 常规颜色绘制中，队列 0～2500 进不透明阶段，然后按需画天空盒，再处理 2501～5000 的透明阶段。距离排序通常是不透明大致由近到远、透明由远到近，前面还有其他排序条件。详细例子见[《Unity 渲染顺序详解——从 Render Queue 到 Sorting Group》](Unity渲染顺序.md)。

[Blend](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-Blend.html) · [ZTest](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-ZTest.html) · [ZWrite](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-ZWrite.html)

## 捌、 从 Lambert 到法线贴图<a id="_5"></a><a id="法线"></a>

### 1. 顶点法线怎么变到世界空间

把 Step 调到 3，看到的是 `N * 0.5 + 0.5`。世界空间单位法线的分量在 -1 到 1 之间，直接当颜色输出，负数很容易全显示成黑色。所以先把范围映射到 0～1。球上朝世界 +Y 的位置，绿色通道最亮。

模型拉长以后，法线能跟顶点方向用相同的矩阵变换吗？拿一个二维截面来算。

| 操作 | 切线 | 法线 | 点积 |
| --- | --- | --- | ---: |
| 原来 | `(1, 1)` | `(-1, 1)` | 0 |
| X 拉长两倍，两个方向都乘相同的缩放 | `(2, 1)` | `(-2, 1)` | -3 |
| 法线改用逆转置矩阵 | `(2, 1)` | `(-0.5, 1)` | 0 |

原来法线垂直于表面，缩放完还得垂直。只做归一化改变不了点积不为 0 的问题。对于可逆的线性变换 M，法线一般用它的逆转置变换，再归一化。URP 里可以直接用 `TransformObjectToWorldNormal`。

### 2. 漫反射和高光<a id="_7"></a><a id="光照"></a>

![从左到右，球面先有明暗，再出现高光，最后高光沿瓷砖凹槽发生变化](image/Unity-Shader-Basics/direct.jpg)

先看第 4 步。取球面上的一点，下面的方向都在世界空间中，参与点积前先单位化。

| 符号 | 从哪里指向哪里 |
| --- | --- |
| N | 表面朝外的法线 |
| L | 表面指向光源。平行光用和光线传播相反的方向 |
| V | 表面指向观察者 |
| R | 入射光反射出去的方向，`reflect(-L, N)` |
| H | L 和 V 的半程向量，`normalize(L + V)`，两者相反时要处理零向量 |

两个单位向量点积得到夹角的余弦。光垂直照下来，同一束光覆盖的面积小。斜着照过来，摊到每单位面积的光就少了。

| N 和 L 夹角 | 0° | 30° | 60° | 90° | 120° |
| --- | ---: | ---: | ---: | ---: | ---: |
| `dot(N,L)` | 1 | 0.866 | 0.5 | 0 | -0.5 |
| `saturate(dot(N,L))` | 1 | 0.866 | 0.5 | 0 | 0 |

这里用 Lambert 的余弦项，暂时忽略物理单位和归一化常数。球面颜色是 `(0.8, 0.4, 0.2)`，单位白光与法线夹角是 60°，就得到 `(0.4, 0.2, 0.1)`。如果希望背光面也有一点亮度，风格化渲染里还有 `dot(N,L) * 0.5 + 0.5` 这样的 Half-Lambert 变体。

再切到第 5 步。相机移动时，亮斑在球面上移动。怎么计算这个亮斑？

```hlsl
// Phong，观察方向越靠近反射方向越亮
float phong = pow(saturate(dot(V, reflect(-L, N))), gloss);

// Blinn-Phong，法线越靠近半程向量越亮
half3 H = SafeNormalize(L + V);
float blinnPhong = pow(saturate(dot(N, H)), gloss);
```

两种写法选一种就可以了。示例用第二种，把 `Highlight Exponent` 从 16 改成 128，亮斑就收窄了。比如点积同样是 0.95，16 次方还剩 0.44，128 次方只剩 0.0014 左右。这个例子还给高光乘了 `NoL`，避免背光面出现直接光高光。

### 3. 法线贴图与 TBN

看第 6 步，最明显的是高光。原来高光从一块瓷砖连到下一块，现在到了接缝就拐弯。放大看外轮廓，球还是原来的球。

Mesh 里有顶点法线，为什么还要一张法线贴图？把瓷砖缝和铆钉全做成几何体要多出很多顶点。这里只想改变表面的光照，就可以在每个片元计算光照之前，换一根法线。

贴图里常用**切线空间**存储这根法线。沿表面 U 方向取切线 T，沿另一个纹理方向取副切线 B，表面法线是 N。贴图解码后的 `(0, 0, 1)` 代表沿原法线向外。模型转了，T、B、N 跟着转，表面的凹凸也会跟着转。

```hlsl
half3 N = normalize(i.normalWS);
half3 T = normalize(i.tangentWS.xyz - N * dot(N, i.tangentWS.xyz));
half3 B = cross(N, T) * i.tangentWS.w;
half3 n = UnpackNormal(SAMPLE_TEXTURE2D(_NormalMap, sampler_NormalMap, i.uv));
N = normalize(T * n.x + B * n.y + N * n.z);
```

把插值后的切线在 N 方向的分量去掉，再归一化，就得到与 N 垂直的 T。`i.tangentWS.w` 来自 `v.tangentOS.w * GetOddNegativeScale()`，用来处理镜像 UV 和物体负缩放带来的朝向变化。最后一行就是把切线空间法线按三个基向量展开，得到世界空间法线。

这也回答了开头的第二个问题。**第 6 步只改了参与光照计算的 N，顶点位置没动，轮廓当然不变。**

## 玖、 从 Shadow Map 到环境光

### 1. 直接光和光照衰减<a id="_9"></a><a id="光照衰减"></a>

想象一下，把一盏点光源从距离球 1 米的位置移到 2 米处。理想点光源的照度按距离平方的倒数衰减，表面朝向不变时只剩约 1/4。游戏里还要考虑光源范围，在范围边缘让光照平滑降到 0。平行光没有这种随距离变暗的效果。

早期 Built-in 的部分点光源分支用 `_LightTexture0` 查衰减值，带 Cookie 的分支还会用到 `_LightTextureB0`。URP 14 的 `RealtimeLights.hlsl` 中，`DistanceAttenuation` 直接计算距离平方倒数，再乘平滑衰减。本文只有一盏主平行光，使用 `GetMainLight` 返回的方向、光色和衰减信息。

### 2. 投射阴影和接收阴影是两件事<a id="shadow"></a><a id="阴影shadow"></a>

![第 6 步已有地面投影，第 7 步球面出现黑色斜带，第 8 步斜带内重新能分辨瓷砖](image/Unity-Shader-Basics/shadows.jpg)

场景里有个叫 `Shadow strip` 的长条，Cast Shadows 设成了 Shadows Only。相机画颜色时看不到它，光源绘制阴影时却能看到。选中它，取消激活，球上的斜带就消失了。

1. **从光源看**，用 `ShadowCaster` Pass 把能挡光的表面深度写进 Shadow Map。球、长条都可以参加。
2. **从相机看**，要画球上某一点时，拿到它的世界坐标，转换到光源的阴影坐标。
3. **做深度比较**，如果光源朝这个位置看，先遇到的是长条，那么这个点接收的主光会减弱。实际比较还涉及偏移和过滤，用来减少自阴影和锯齿。

```hlsl
Light sun = GetMainLight(TransformWorldToShadowCoord(i.positionWS));
direct *= sun.shadowAttenuation;
```

回头看开头的纯色球。`Steps.mat` 调到 0，改变的是球自己输出的颜色。它的 `ShadowCaster` 还在画，地面材质也还在接收阴影。换成只有一个颜色 Pass 的 `Solid.mat`，球的投影就消失了。场景里那根长条仍然可以投影。

反过来，Step 从 6 改到 7，球一直往地上投影，变化的是**球自身开始接收主光阴影**。这时我们只算了直接光，主光被挡住的地方就黑了。

<a id="_19"></a><a id="深度纹理和法线纹理"></a>

屏幕空间阴影也可以利用相机深度重建世界位置，再转换到阴影坐标查询 Shadow Map。相机的深度纹理和光源的 Shadow Map 用途不同。Built-in 中 `DepthTextureMode.Depth` 对应 `_CameraDepthTexture`，`DepthNormals` 对应打包了深度和观察空间法线的 `_CameraDepthNormalsTexture`。URP 14 的相机深度可在管线资产或相机上请求，法线按渲染 Pass 的需要另行提供。示例用普通主光阴影，无需打开屏幕空间阴影功能。

[URP 屏幕空间阴影](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/renderer-feature-screen-space-shadows.html) · [Built-in 深度](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/DepthTextureMode.Depth.html) · [Built-in 深度和法线](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/DepthTextureMode.DepthNormals.html)

### 3. 环境漫反射和镜面反射<a id="_8"></a><a id="环境贴图"></a>

把 Step 调到 8。长条挡住了平行光，但周围环境还有光照过来。所以在算完主光阴影之后，再加一项 `albedo * SampleSH(N)`，斜带里又能看清瓷砖了。

再从三张图里取同一个点看一下。我在缩图前读了 1080 × 1080 的原始画面，以左上角为原点，从 0 开始数，取斜带内的橙色瓷砖 `(710, 560)`。下面记录的是输出图的 8 位 sRGB 数值。

| Step | 这个位置的 RGB | 发生了什么 |
| --- | --- | --- |
| 2 | (255, 159, 56) | 原来的瓷砖颜色 |
| 6 | (176, 109, 36) | 算了法线和主光，还没接收阴影 |
| 7 | (0, 0, 0) | 这点的主光被长条完全挡住 |
| 8 | (105, 77, 29) | 有了环境漫反射 |
| 9 | (109, 88, 65) | 又叠上了环境反射，蓝色分量变化最明显 |

这里不能拿 109 减 105 就当成线性空间里加了多少红光。还记得前面那张 sRGB 转换表吗？要比较光照贡献，得先把读数归一化并解码到线性空间。网页图片经过缩放和压缩，直接在图上取色也会有偏差。

把常用的几项分开看，以后调材质就知道该去改哪里。

| 光照分量 | 取决于什么 | 常见做法 |
| --- | --- | --- |
| 直接光漫反射 | 光从哪里来，表面朝哪里 | Lambert |
| 直接光镜面反射 | 还要看观察方向和表面性质 | Blinn-Phong、微表面 BRDF |
| 间接光漫反射 | 表面从周围接收到的漫射光照 | Lightmap、Light Probe、环境球谐 |
| 间接光镜面反射 | 沿反射方向能看到怎样的环境 | Reflection Probe、预过滤 Cubemap |

静态场景可以把烘焙结果存在 Lightmap 里。移动的角色走进桥洞，通常需要用光照探针获取附近的光照。球谐函数（SH）适合用少量系数表示随方向缓慢变化的光照。`SampleSH(N)` 用世界空间法线求值。这个场景只设置了固定环境色，没有烘焙探针，所以球进了阴影还能看到颜色，也不会自动出现周围墙壁的局部反弹光。

第 9 步，沿观察方向的反向射到球面，再沿反射方向去查环境。示例使用自己画的摄影棚环境图，在 Unity 中导入为 Cubemap，做了镜面预过滤，指定为环境的自定义反射。

```hlsl
half3 R = reflect(-V, N);
half3 env = GlossyEnvironmentReflection(R, _Roughness, 1.0h);
half F = 0.12h + 0.88h * pow(1.0h - saturate(dot(N, V)), 5.0h);
color += env * F;
```

![同样在第 9 步，只改变反射粗糙度。左边能分辨窗格，右边反射边缘模糊](image/Unity-Shader-Basics/reflection.jpg)

把 Reflection Roughness 从 0.24 调到 0.82，观察球右上方的白色反射。越粗糙，反射越分散，预过滤的环境图就选更模糊的层级。这里按粗糙度取 Mip 是为了模拟**环境镜面反射**。把一张普通 Cubemap 按粗糙度取样，不能直接当成漫反射辐照度。

`F` 近似表示菲涅尔效应。正看球心时比较小，斜着看球边缘时增大。0.12 是为了让对比明显选的值。这里用单个环境反射的简化接口，没有做局部探针混合和盒投影。只用方向查图，观察点在房间内移动时，近处物体的反射容易对不上。URP 14 的 [Forward+](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/rendering/forward-plus-rendering-path.html) 还可以混合超过两个反射探针，不能把某条绘制路径的限制理解为整个场景只能放两个。

### 4. 跟 PBR 材质还有多少差别

试着把 `Reflection Roughness` 拉到最大，主光的白色高光为什么还那么集中？因为这个例子把环境反射的粗糙度和直接高光的指数拆开了，两项可以单独调。方便观察，也意味着它们没有遵循统一的材质模型。

常见的金属度工作流会把基础色、金属度、粗糙度等一起带入光照计算。非金属的基础色主要影响漫反射，纯金属的漫反射通常近似为 0，基础色主要影响镜面反射的颜色。URP Lit 面板常用 Smoothness，常见约定下感知粗糙度等于 `1 - Smoothness`。

微表面镜面反射常把法线分布 D、几何遮蔽 G、菲涅尔 F 配合起来计算。GGX 是常用的微表面法线分布，完整模型还要考虑不同分量之间的能量分配。要在项目中获得 URP Lit 的效果，建议继续读 `BRDF.hlsl`、`GlobalIllumination.hlsl` 和 `Lighting.hlsl`，这里做的简单相加不能替代完整 PBR。材质如果还有自发光，一般也单独加，别被主光的阴影一起乘黑了。

<a id="sphere-demo"></a>

## 拾、 十步实现完整的 Sphere.shader

[下载完整 Unity 工程](download/ShaderStudy.zip)。`Solid.shader` 是前面的纯色示例，接下来用 `Sphere.shader` 和 `Steps.mat`。两个材质都可以直接拖给 `Study Sphere`。贴图、环境、平行光和只投射阴影的长条都已经放好了。

### 1. 顺着 Step 看十次输出

| Step | 改动 | 可以顺手试一下 |
| ---: | --- | --- |
| 0 | 直接输出纯色 | 球没有明暗，地上还有球的影子 |
| 1 | 输出 UV | 把 Tiling X 改成 2，留意红色通道，再恢复为 1 |
| 2 | 采样颜色贴图 | 转动平行光，瓷砖的颜色保持不变 |
| 3 | 输出世界空间法线 | 看朝上的地方为什么偏绿 |
| 4 | 计算漫反射 | 转动平行光，明暗交界跟着移动 |
| 5 | 加上高光 | 改变 Highlight Exponent，观察亮斑大小 |
| 6 | 用法线贴图修改 N | 暂时移除 Normal Map，观察缝隙旁的高光 |
| 7 | 直接光乘阴影系数 | 关闭 Shadow strip，球面斜带消失 |
| 8 | 加上环境漫反射 | 恢复长条，阴影里的瓷砖能看清了 |
| 9 | 加上环境镜面反射 | 改变 Reflection Roughness，观察窗格的倒影 |

这是同一个颜色 Pass 里十种可选的输出，选一个 Step 看一次结果。选择第 9 步也只需要一次球体颜色绘制。`Step` 方便把中间值显示出来，实际项目里可以去掉这些调试分支。

### 2. 完整的 Sphere.shader

读代码时先找 `Vert` 和 `Frag`，再看最后的 `ShadowCaster`。前两个阶段负责相机颜色 Pass，投影 Pass 复用了 URP 14 的实现。两个 Pass 共用同一份材质常量布局。

```hlsl
Shader "CodingRiver/StepSphere"
{
    Properties
    {
        _Step ("Step (0-9)", Range(0,9)) = 9
        _BaseMap ("Base Map", 2D) = "white" {}
        [Normal] [NoScaleOffset] _NormalMap ("Normal Map", 2D) = "bump" {}
        _Gloss ("Highlight Exponent", Range(4,256)) = 64
        _Roughness ("Reflection Roughness", Range(0,1)) = 0.24
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Geometry" "RenderType"="Opaque" }
        Cull Back
        ZWrite On
        ZTest LEqual
        Blend Off

        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        CBUFFER_START(UnityPerMaterial)
            float4 _BaseMap_ST;
            float _Step, _Gloss, _Roughness;
        CBUFFER_END
        ENDHLSL

        Pass
        {
            Name "StudyForward"
            Tags { "LightMode"="UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            TEXTURE2D(_BaseMap);
            SAMPLER(sampler_BaseMap);
            TEXTURE2D(_NormalMap);
            SAMPLER(sampler_NormalMap);

            struct Attributes
            {
                float3 positionOS : POSITION;
                float3 normalOS   : NORMAL;
                float4 tangentOS  : TANGENT;
                float2 uv         : TEXCOORD0;
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                half3 normalWS    : TEXCOORD1;
                half4 tangentWS   : TEXCOORD2;
                float2 uv         : TEXCOORD3;
            };

            Varyings Vert(Attributes v)
            {
                Varyings o;
                o.positionWS = TransformObjectToWorld(v.positionOS);
                o.positionCS = TransformWorldToHClip(o.positionWS);
                o.normalWS = TransformObjectToWorldNormal(v.normalOS);
                half sign = v.tangentOS.w * GetOddNegativeScale();
                o.tangentWS = half4(TransformObjectToWorldDir(v.tangentOS.xyz), sign);
                o.uv = TRANSFORM_TEX(v.uv, _BaseMap);
                return o;
            }

            half4 Frag(Varyings i) : SV_Target
            {
                if (_Step < 0.5) return half4(0.08, 0.55, 0.66, 1);
                if (_Step < 1.5) return half4(i.uv, 0, 1);

                half3 albedo = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.uv).rgb;
                if (_Step < 2.5) return half4(albedo, 1);

                half3 N = normalize(i.normalWS);
                if (_Step < 3.5) return half4(N * 0.5h + 0.5h, 1);

                if (_Step >= 5.5)
                {
                    half3 T = normalize(i.tangentWS.xyz - N * dot(N, i.tangentWS.xyz));
                    half3 B = cross(N, T) * i.tangentWS.w;
                    half3 n = UnpackNormal(SAMPLE_TEXTURE2D(_NormalMap, sampler_NormalMap, i.uv));
                    N = normalize(T * n.x + B * n.y + N * n.z);
                }

                Light sun = GetMainLight(TransformWorldToShadowCoord(i.positionWS));
                half3 L = sun.direction;
                half3 V = GetWorldSpaceNormalizeViewDir(i.positionWS);
                half NoL = saturate(dot(N, L));
                half3 direct = albedo * NoL;
                if (_Step >= 4.5)
                {
                    half3 H = SafeNormalize(L + V);
                    float spec = pow(saturate(dot(N, H)), _Gloss);
                    direct += 0.65h * spec * NoL;
                }
                direct *= sun.color * sun.distanceAttenuation;
                if (_Step >= 6.5) direct *= sun.shadowAttenuation;

                half3 color = direct;
                if (_Step >= 7.5) color += albedo * SampleSH(N);
                if (_Step >= 8.5)
                {
                    half3 R = reflect(-V, N);
                    half3 env = GlossyEnvironmentReflection(R, _Roughness, 1.0h);
                    half F = 0.12h + 0.88h * pow(1.0h - saturate(dot(N, V)), 5.0h);
                    color += env * F;
                }
                return half4(color, 1);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode"="ShadowCaster" }
            ColorMask 0
            HLSLPROGRAM
            #pragma vertex ShadowPassVertex
            #pragma fragment ShadowPassFragment
            #pragma multi_compile_vertex _ _CASTING_PUNCTUAL_LIGHT_SHADOW
            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/CommonMaterial.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/Shaders/ShadowCasterPass.hlsl"
            ENDHLSL
        }
    }
}
```

示例只处理不透明表面、一个主平行光、普通主光阴影和环境光。相机使用 Forward，没启用屏幕空间阴影、深度预处理等额外功能。换成支持附加灯、Lightmap、雾、Alpha 裁剪或顶点动画的材质，还需要补相应的代码和 Pass。比如用顶点动画把球压扁，投影 Pass 也要做相同的顶点变换，否则影子还会是原来的形状。

## 拾壹、 用 Frame Debugger 看这个球画了几次<a id="_23"></a><a id="渲染优化"></a>

### 1. 找到颜色和阴影两次绘制

在编辑器中打开 `Window → Analysis → Frame Debugger`，选择 Game 视图对应的帧，点 Enable。把 Step 设为 9，沿着左边的事件往下找，具体事件组名称随版本和设置会有变化。

1. 在主光阴影贴图的事件组里找 `Study Sphere`，核对 Shader、Mesh 和 `ShadowCaster`。这时要看的是深度目标，还没画球面的瓷砖。
2. 在不透明物体绘制里找同一个球的 `StudyForward`。如果外面套着 SRP Batch，可以展开或查看事件详情。这里能查材质、纹理、关键字和当前渲染目标。
3. 退出抓帧，把 `Steps.mat` 的 Step 从 9 改成 0，再抓一帧。球变成纯色，但投影 Pass 仍在。最后换上 `Solid.mat` 再抓，比较阴影贴图里的变化。

只数这个球，不把地面、长条和最终拷贝算进去。示例使用一级主光阴影，排除了其他相机和额外绘制阶段。换成多级阴影、深度预处理或多台相机，同一个 Renderer 还可能在更多地方出现。所以问一个物体要画几次，先说清在看哪个相机、哪个阶段、哪个 Pass。

### 2. 性能问题从哪里查<a id="_24"></a><a id="开销成因"></a>

| 先做一次对照 | 有变化时继续查什么 |
| --- | --- |
| 降低渲染分辨率，保持物体数量不变 | GPU 的片元计算、重叠绘制、后处理和读写带宽 |
| 降低网格细分，保持屏幕覆盖范围相近 | 顶点处理、蒙皮、几何吞吐和小三角形 |
| 保持画面内容相近，减少材质或绘制切换 | CPU 渲染线程、SetPass、批处理和实际 Draw 数 |
| 关掉实时阴影再比较 | 阴影贴图绘制、级联数量和接收端的阴影采样 |

相同位置被画了很多次，常说 Overdraw。先画近处不透明物体并写深度，后面被挡住的片元就有机会通过 Early-Z 提前排除。透明物体通常要读目标并混合，层层叠加的粒子尤其值得检查。`clip`、自定义深度输出等都会影响硬件可以采用的提前测试策略，要看实际 GPU。

### 3. 几个名字相似的优化选项<a id="_25"></a><a id="优化方案"></a>

- **Shader Variant**。示例里的 `#pragma multi_compile` 生成主光阴影等关键字组合，`_Step` 是材质参数，改成 9 不会因此生成十个编译变体。新增独立的关键字组会增加潜在组合数，构建时还会有裁剪。只在打包后丢效果，要核对实际用到的变体。
- **Shader LOD、模型 LOD、纹理 Mipmap**。`Shader.maximumLOD` 和 `Shader.globalMaximumLOD` 限制可选 SubShader 的 LOD。要先写好不同实现，单改这个值不会凭空生成低配 Shader。LOD Group 切换模型，Mipmap 改变纹理采样层级。
- **Mesh Compression** 主要缩小存储体积。想减少三角形，要改网格或模型 LOD。关闭纹理 Read/Write 主要省 CPU 可读副本。具体数字见[同一张 1024 纹理的打包和内存对比](../u3d/unity性能优化总结.md#texture-test)。
- **顶点还是片元**。固定的 UV 缩放和平移可以提到顶点阶段。高斯模糊可以提前算部分采样坐标，具体每个像素周围的纹理颜色仍要按位置采样。把整段模糊挪到全屏三角形的三个顶点，插值不出原来的图。

Frame Debugger 适合查绘制顺序和状态，耗时要结合 Profiler 和目标设备的 GPU 工具确认。[Frame Debugger 手册](https://docs.unity3d.com/2022.3/Documentation/Manual/FrameDebugger.html) · [Mesh 压缩](https://docs.unity3d.com/2022.3/Documentation/Manual/mesh-compression.html) · [Shader.maximumLOD](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Shader-maximumLOD.html)

<a id="debug-shader"></a>

### 4. 自己写 Shader 时，画面不对怎么查

| 现象 | 先看哪一步 |
| --- | --- |
| 整个模型变成粉色 | 看 Console 的第一条 Shader 编译错误，核对项目管线、包版本和 include 路径 |
| 什么都看不见 | 先找有没有 Draw。有 Draw 就输出纯色，检查顶点位置、索引绕序、Cull 和深度测试 |
| 贴图变形、接缝不对 | 看 Step 1 的 UV，再查 Tiling、Offset、Wrap Mode 和模型展开 |
| 模型一转，亮面也跟着转错了 | 看 Step 3，检查 N、L、V 是否在同一坐标空间 |
| 法线凹凸方向相反 | 检查贴图类型、绿通道约定、切线数据和镜像 UV |
| 有投影但不接收阴影 | 分开查 ShadowCaster、接收端关键字、阴影坐标和灯光设置 |
| 编辑器正常，换平台颜色就不对 | 检查 Color Space、纹理 sRGB、渲染目标格式和着色精度 |

### 5. 从 Built-in 切到 URP 时常碰到的区别

| 目的 | Built-in 常见写法 | 本文 URP 14 写法 |
| --- | --- | --- |
| 基础函数 | `UnityCG.cginc` | `Core.hlsl` |
| 模型到裁剪空间 | `UnityObjectToClipPos` | `TransformObjectToHClip` |
| 采样 2D 纹理 | `sampler2D`、`tex2D` | `TEXTURE2D`、`SAMPLER`、`SAMPLE_TEXTURE2D` |
| 前向光照 | `ForwardBase`、`ForwardAdd` | `UniversalForward`，附加灯通常在着色程序中遍历 |
| 环境球谐 | `ShadeSH9` | `SampleSH` |
| 主光阴影 | `AutoLight.cginc` 中的宏 | `TransformWorldToShadowCoord`、`GetMainLight` |

URP 不支持 Built-in 的 `ForwardAdd` 标签。移植时要看原来每个 Pass 负责什么，直接替换头文件和函数名还不够。Unity 6 的项目先到 Package Manager 核对 URP 版本，特别是附加灯遍历、探针和自定义渲染 Pass，按安装版本的源码核对。

## 拾贰、 从 Mesh 到屏幕像素，回顾与延伸

最开始看到的圆，其实已经经过顶点变换、三角形装配、裁剪和光栅化。只不过每个片元都返回了同一种颜色。地上还有影子，是因为球体另外参与了主光的阴影绘制。瓷砖有了凹槽，轮廓没变，是因为改变的只是光照计算用的法线。

**排查时也可以倒着来。** 颜色不对就直接输出贴图，贴图不对就输出 UV，光照不对就输出法线。只要能判断从哪一步开始和预期不同，剩下需要查的代码就少很多。

### 1. 继续做几个效果

<a id="_10"></a><a id="角色渲染"></a><a id="_21"></a><a id="卡通风格渲染"></a>

**角色和卡通渲染**可以从第 4 步开始。把连续的漫反射系数当成 U，去采样一条分成明暗几段的 Ramp 纹理，再用 `1 - saturate(dot(N,V))` 找出边缘。可以对照[渐变纹理](ShaderLearn-(三)RampTex.md)和[边缘光与流光](边缘光和流光特效.md)。

<a id="_11"></a><a id="动画"></a><a id="uv"></a><a id="uv动画"></a><a id="_12"></a><a id="顶点动画"></a><a id="_13"></a><a id="关键帧动画"></a><a id="_14"></a><a id="骨骼动画"></a>

**动画**先看希望移动什么。让水面纹理流动，可以随时间偏移 UV。让旗帜真的摆起来，要改变顶点位置。VAT 可以逐帧存顶点数据，骨骼动画则可以采样关键帧姿势，按骨骼权重变换顶点。两种烘焙数据的含义也不同。延伸阅读见[纹理动画](Shader纹理动画.md)和[Unity GPUSkin 的骨骼动画烘焙与播放原理](../u3d/Unity-GPUSkin-bone-animation-texture.md)。

<a id="_15"></a><a id="屏幕后处理"></a><a id="_16"></a><a id="边缘检测"></a><a id="_20"></a><a id="全局雾效"></a><a id="_22"></a><a id="素描风格渲染"></a>

**屏幕后处理**把输入换成一张已经画好的图。按深度控制雾的浓度，比较周围深度或法线的变化可以提取边缘，再用明暗分段和笔触纹理做素描效果。记得先确认读到的深度纹理覆盖了哪些物体。

<a id="blur"></a><a id="模糊blur"></a><a id="box-blur"></a><a id="方框模糊box-blur"></a><a id="gaussian-blur"></a><a id="高斯模糊gaussian-blur"></a><a id="dual-blur"></a><a id="双重模糊dual-blur"></a><a id="kawasedualkawaseblur"></a><a id="kawase模糊dualkawaseblur"></a><a id="_17"></a><a id="运动模糊"></a>

**模糊和泛光**可以从[《模糊实现》](模糊实现.md)里的方框模糊和高斯模糊开始，再看[《泛光（Bloom）实现》](Bloom实现.md)怎样把亮部叠回来。运动模糊还需要运动方向和前后帧的信息。这里链接的早期效果文章使用了 Built-in 写法，移植到 URP 时要另外处理渲染目标和执行时机。

### 2. 从哪里看 Unity 的实现

打开工程的 `Packages`，在 Universal RP 包下查下面几个文件。对照对应函数看，比只记住函数名方便。

| 要查的内容 | 包内路径 |
| --- | --- |
| 空间变换 | Core RP 包的 `ShaderLibrary/SpaceTransforms.hlsl` |
| 主光、附加灯和距离衰减 | `ShaderLibrary/RealtimeLights.hlsl` |
| 阴影坐标和阴影采样 | `ShaderLibrary/Shadows.hlsl` |
| 投影 Pass 的顶点处理和深度偏移 | `Shaders/ShadowCasterPass.hlsl` |
| 球谐、烘焙光照与环境反射 | `ShaderLibrary/GlobalIllumination.hlsl` |
| 直接光和间接光如何合在一起 | `ShaderLibrary/Lighting.hlsl` |

[Unity Graphics 2022.3 分支](https://github.com/Unity-Technologies/Graphics/tree/2022.3/staging/Packages/com.unity.render-pipelines.universal/ShaderLibrary) · [URP Asset 配置](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/universalrp-asset.html) · [Catlike Coding 渲染教程](https://catlikecoding.com/unity/tutorials/rendering/)

流程图、投影图和插值图为示意图。球体对比图用文中工程在 macOS 的 Unity 编辑器中通过 Metal 渲染，使用同一台相机和 1080 × 1080 的 sRGB 颜色目标，缩小后并排展示。
