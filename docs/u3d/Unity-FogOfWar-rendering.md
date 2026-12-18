---
title: "Unity 战争迷雾的实现原理"
date: "2026-12-18"
categories:
  - u3d
tags:
  - Unity
  - Shader
  - 战争迷雾
  - Texture2D
  - 地图渲染
tableOfContents:
  minHeadingLevel: 2
  maxHeadingLevel: 4
---

# Unity 战争迷雾的实现原理

点击「解锁街区」之后，这块地在逻辑上已经探索完成。屏幕上却还能看见原来的云雾，直到一团团云从街区里散开。这次操作牵涉两件事。探索状态需要立即更新，画面需要从刚才的状态过渡到更新后的状态。两者在不同的时间完成，交接处用到的是同一张遮罩在两次上传之间的差值。

![内城街区从完全遮蔽到局部预览，再按溶解进度逐渐露出地面](image/Unity-FogOfWar-rendering/city-reveal.gif)

全文以 Fog of War `0.1.0` 为准。先跟踪内城示例里的一个格子，再把视野源与世界探索接到同一套理解上。源码可以从包入口顺着读。[Fog of War 源码](https://github.com/codingriver/fogofwar/tree/311a89c532abc7c8a7e4da10201c40ded48396a3) · [内城示例](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Samples~/05_CityFogReveal/CityFogRevealDemo.cs)

## 壹、 三种迷雾各自需要什么数据

| 场景 | 游戏传给包的数据 | 何时更新 | 片元阶段的输入 |
| --- | --- | --- | --- |
| 世界地图探索 | 已探索的格子或省份矩形 | 取得探索进度时 | 探索遮罩 |
| 内城开雾 | 已探索的格子、本次解锁矩形 | 预览、确认解锁时 | 探索遮罩、前后像素、溶解进度 |
| 实时视野 | 单位的世界坐标和半径 | 视野源变化时 | 圆心和半径的浮点数组 |

世界地图与内城共用 `ExplorationFogMask`。游戏负责保存省份或街区的解锁记录，渲染组件在载入时按记录重建遮罩。实时视野用 `DynamicVisionRenderer` 提交当前这批圆。源清空后，原先被单位照亮的地面重新被雾覆盖。把两项叠起来做“已探索且当前不可见”的第三种视觉状态，需要给项目自己的合成层同时提供两项输入。[探索遮罩](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Mask/ExplorationFogMask.cs) · [动态视野提交](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Vision/DynamicVisionRenderer.cs)

```mermaid
flowchart LR
    Save["解锁记录"] --> Mask["探索遮罩"]
    Block["街区解锁"] --> Mask
    Mask --> Current["当前 Alpha8 纹理"]
    Mask --> Before["上一次上传的像素"]
    Current --> Base["底层迷雾"]
    Before --> Dissolve["溶解覆盖层"]
    Current --> Dissolve
    Sources["单位坐标与半径"] --> Packed["15 个 float"]
    Packed --> Vision["实时视野 Shader"]
```

## 贰、 一张 Alpha8 纹理怎样表示地图

### 1. 地图格子怎样落到第 75 个索引

内城示例给底层迷雾平面铺满从 $(0,0)$ 到 $(1,1)$ 的 UV。逻辑格子的原点可以是负数。地图范围是 `RectInt(-12, -8, 24, 16)`，首个街区是 `RectInt(-9, -5, 6, 6)`。

每行有 $W$ 个格子，从左下角开始逐行存储。先减去地图原点得到本地格子坐标，再按行展开。

$$
i=(x-x_{\min})+(y-y_{\min})W
$$

首个街区的左下角 $(-9,-5)$ 对应本地格子 $(3,3)$，索引为 $3+3\times24=75$。街区覆盖 $x=-9$ 到 $-4$、$y=-5$ 到 $0$，它的右边界 $x=-3$ 和上边界 $y=1$ 都是开区间。与地图相交的部分才会进入 `RevealRect` 的循环。

同一个格子有两组有用的 UV。用来判断片元是否在矩形内的，应该是 texel 的边界。用来查看该格写入的原值的，应该是 texel 的中心。

$$
\begin{aligned}
uv_{\text{rect,min}}&=(3/24,\thinspace3/16)\\
uv_{\text{rect,max}}&=(9/24,\thinspace9/16)\\
uv_{\text{cell,center}}&=(3.5/24,\thinspace3.5/16)
\end{aligned}
$$

如果把矩形边界再向内移半个 texel，临时预览和真实解锁在边缘会对不齐。反过来，在 texel 边上观察双线性纹理，采样会混入隔壁格子的值。[格子索引、矩形裁剪和 UV 转换](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Mask/ExplorationFogMask.cs#L40-L75) · [线性索引](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Mask/ExplorationFogMask.cs#L130)

![负坐标地图减去原点后，格子三、三在线性数组中的索引为七十五](image/Unity-FogOfWar-rendering/grid-index.png)

### 2. 哪些字节是状态，哪些字节会进 Shader

| 数据 | 单格有效载荷 | 生命周期 |
| --- | ---: | --- |
| 托管数组 `covered` | 1 B | 迷雾存在期间，供游戏逻辑查询 |
| 托管数组 `previousPixels` | 1 B | 最近一次有效上传前的渲染像素 |
| 当前可读 `Texture2D` 的像素 | 1 B | CPU 上可读写，上传后由 Shader 采样 |
| 溶解层的旧遮罩纹理 | 1 B | 首次播放时创建，同尺寸的后续播放复用 |

`covered` 只用两个值。初始是 `255`，解锁后写成 `0`。纹理用 `Alpha8`，Shader 从 Alpha 通道读出归一化覆盖率。色彩纹理有 RGB 数据，遮罩只需要一个分量，因此同样尺寸的有效载荷可以压到 RGBA32 的四分之一。

| 地图尺寸 | 一份 Alpha8 | 一份 RGBA32 |
| --- | ---: | ---: |
| 256 × 256 | 64 KiB | 256 KiB |
| 512 × 512 | 256 KiB | 1 MiB |
| 1024 × 1024 | 1 MiB | 4 MiB |
| 2048 × 2048 | 4 MiB | 16 MiB |
| 4096 × 4096 | 16 MiB | 64 MiB |

表中只计算像素的理论有效载荷。计算实际内存时，托管数组、可读纹理的 CPU 数据、GPU 资源各有一份成本，纹理还有平台存储与分配开销。对内城的 $24\times16$ 地图来说，表中每个一字节缓冲区有 384 个有效字节。运行时若创建多张大地图的可读遮罩，这几份数据会同时存在。[纹理创建](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Mask/ExplorationFogMask.cs#L18-L37) · [溶解旧纹理](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Effects/FogRevealDissolve.cs#L22-L48)

### 3. 一次 Apply 怎样交接两批像素

游戏可以连续修改多个矩形，再调用一次 `Apply()`。这个阶段有三个方向的数据移动。

1. 通过 `GetRawTextureData<byte>()` 取得当前可读纹理的 CPU 数据视图，将其中的旧渲染像素复制到 `previousPixels`。
2. 将 `covered` 整体复制进纹理数据，再按需要写入四邻域软边。只修改渲染像素。
3. 调用 `Texture.Apply(false)` 提交数据。第一个参数关闭 mipmap 更新，可读数据继续保留。接下来的溶解组件可以把暂存的旧像素上传到另一张纹理。

重复解锁同一个已探索格时，值保持为零，`dirty` 也保持原值。若自上次提交以来没有变化，`Apply()` 直接返回，旧遮罩的暂存内容仍归属于上一次实际上传。注意批次之间的边界。一次上传里包含多个解锁区域时，旧遮罩对应的是整个批次之前的像素。[像素复制与上传](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Mask/ExplorationFogMask.cs#L78-L115) · [Texture2D 原始数据读写笔记](Unity-Texture2D的SetPiexl严重耗时的优化方案.md)

## 叁、 格子的硬边怎样变软

### 1. CPU 先改一圈相邻格

一个 $5\times5$ 遮罩只有中心格被解锁。它的四个正交邻格虽然仍处于未探索状态，渲染值已经从 `255` 降到了 `191`。

```text
255 255 255 255 255
255 255 191 255 255
255 191   0 191 255
255 255 191 255 255
255 255 255 255 255
```

遍历过程中，邻居判断始终读 `covered`，因此某个格子刚被写成 `191` 时，软化不会从它继续向外扩散。图中两块相邻街区连续解锁，右侧列出了实际从纹理读到的像素。

![内城遮罩读回。相邻街区解锁前，旧边缘字节为一百九十一。解锁后旧边缘归零，新的软边移到更远的一列](image/Unity-FogOfWar-rendering/mask-readback.png)

### 2. GPU 再在四个 texel 之间插值

设 $s,t$ 是采样点在相邻四个 texel 中心之间的两个局部比例，先沿 X 插值再沿 Y 插值。

$$
\begin{aligned}
M(s,t)={}&(1-t)\big[(1-s)M_{00}+sM_{10}\big]\\
&+t\big[(1-s)M_{01}+sM_{11}\big]
\end{aligned}
$$

在一条平直的开雾边界上，取两个相邻 texel 中心的中点。两端分别是 `0` 和 `191`，就会采到 $95.5/255\approx0.375$ 的覆盖率。下一个中点在 `191` 和 `255` 之间，值为 $223/255\approx0.875$。CPU 决定过渡经过哪几个格子，GPU 过滤让格子之间出现连续值。

### 3. 世界地图 Shader 的五点采样

`WorldExplorationFog.shader` 的 LOD 300 分支在双线性采样基础上，再读取中心的四个轴向偏移值。

$$
M=0.6M_c+0.1(M_l+M_r+M_b+M_t)
$$

`_BlurOffset` 是 $0.5/\max(W,H)$。对 $24\times16$ 的贴图，同一个 UV 偏移在 X 上是 0.5 个 texel，在 Y 上是约 0.333 个 texel。这个设置在较长轴上将偏移限制在半个 texel。LOD 200 分支读取一次中心遮罩。此处的 Shader LOD 是两个 SubShader 的品质分支，它和相机距离的关系由项目的着色器 LOD 设置决定。[五点遮罩计算](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Shaders/WorldExplorationFog.shader#L201-L220) · [LOD 200 采样](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Shaders/WorldExplorationFog.shader#L375-L389) · [偏移参数](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Mask/ExplorationFogRenderer.cs)

## 肆、 云纹、遮罩和预览怎样合在一起

### 1. 云纹 UV 随时间移动，遮罩 UV 固定在地图上

世界地图 Shader 先让两套云纹坐标绕纹理中心旋转，再乘平铺参数，最后各自加上风速乘以时间。颜色分支把两张纹理的 RGB 与各自的颜色相乘后合成，并对结果做 `normalize`。Alpha 分支对两张纹理的 Alpha 加权后钳制为零到一，云纹的形状也受 `pow(a, 1 - _CloudSoftness)` 调制。对 $0<a<1$，减小指数会抬高半透明像素的 Alpha。

包内两张云纹来自固定种子的生成脚本。脚本先生成几层不同密度的随机格点，在每层四周补上从另一侧环绕过来的格点，给双三次插值留下跨接缝的采样范围。四层频率逐级翻倍，权重从 0.53 降到 0.06。低频决定云的大形状，高频补上小纹理，叠加结果经过 `smoothstep` 再映射到较亮的灰度和 Alpha。纹理可平铺，移动 UV 经过纹理边界时仍能接续上一周期。[云纹生成脚本](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Tools~/generate_package_textures.py#L32-L55)

遮罩另有一套从地图网格 UV 得到的坐标，与风速无关。世界地图 Shader 最后执行 `col *= maskAlpha.a`，所以遮罩同时调制 RGB 和 Alpha。内城的对应分支把覆盖值乘到 Alpha 上。在 `Blend SrcAlpha OneMinusSrcAlpha` 下，片元合成的 RGB 如下。

$$
C_{\text{out}}=\alpha_s C_s+(1-\alpha_s)C_d
$$

当 $C_s$ 与 $\alpha_s$ 都已被遮罩乘过，雾颜色对 RGB 的贡献会随遮罩衰减两次。阅读某一材质的边缘表现时，需要连着看 Shader 写出值和混合状态。[世界地图云纹双层采样与合成](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Shaders/WorldExplorationFog.shader#L132-L220) · [内城云纹与遮罩](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Shaders/CityExplorationFog.shader#L172-L217)

### 2. 预览是同一个材质上的矩形参数

`ShowTemporaryReveal` 将街区转换为 $(u_0,v_0,u_1,v_1)$，由 `MaterialPropertyBlock` 交给当前 Renderer。片元先算到四条边的最小带符号距离。

$$
d=\min(u-u_0,\thinspace u_1-u,\thinspace v-v_0,\thinspace v_1-v)
$$

矩形内部的 $d$ 为正。用 `smoothstep(0, 0.012, d)` 得到一个从边界渐变到内部的系数，再将底层 Alpha 乘以 $1-\text{strength}\cdot\text{inRect}$。示例传入的预览强度为 $0.85$，所以内部仍保留一部分云雾。预览和关闭预览的操作只改 Renderer 的参数，同一个材质可以被不同地图实例共用。[预览参数绑定](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Mask/ExplorationFogRenderer.cs#L35-L50) · [内城片元预览公式](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Shaders/CityExplorationFog.shader#L213-L217)

## 伍、 实时视野怎样合并多个圆

![五个视野源沿椭圆轨迹移动，圆形视野交叠和分离时软边连续变化](image/Unity-FogOfWar-rendering/dynamic-vision.gif)

### 1. 每个片元计算到圆心的相对距离

圆心以世界 XZ 坐标传入。物体坐标经过 `unity_ObjectToWorld` 变换后，片元用同一世界平面上的坐标做距离计算。

$$
\begin{aligned}
d_i &= \sqrt{(x-x_i)^2+(z-z_i)^2}\\
q_i &= d_i/(r_i+\varepsilon)\\
q &= \min(1,\thinspace q_1,\ldots,q_n)
\end{aligned}
$$

取最小值意味着任意一个视野源都能降低当前位置的迷雾。举例来说，点 $P$ 距第一个圆心 $3.5$，半径为 $4$，距第二个圆心 $2$，半径为 $3$。两项分别约为 $0.875$ 和 $0.667$。如果软边从 $0.75$ 开始，第二个圆把该点完全照亮，即使第一个圆的边缘还留着半透明雾。

### 2. smoothstep 控制过渡宽度

`SetSoftness(0.25f)` 将 Shader 的下阈值设为 $1-0.25=0.75$。对归一化距离 $q$，Shader 先把区间 $[0.75,1]$ 映射到 $[0,1]$，再计算 $3t^2-2t^3$。最后用它调制现有雾的 Alpha。

| 到圆心距离 $d$（半径 4） | $q$ 近似值 | Alpha 倍率 |
| ---: | ---: | ---: |
| 2 | 0.5 | 0 |
| 3 | 0.75 | 0 |
| 3.5 | 0.875 | 0.5 |
| 4 | 1 | 约 1 |

![半径为四、软边比例为四分之一时，迷雾倍率从距离三开始增加，在三点五处达到一半](image/Unity-FogOfWar-rendering/vision-curve.png)

### 3. 每个视野源占三个 float

`_PlayerPosArray` 固定提交 15 个浮点数，依次排列五组 `[x, z, radius]`。C# 沿输入顺序接受前五个有效源，过滤非正半径、非有限半径和非有限 XZ 坐标，然后清零未占用的槽位。Shader 跳过半径小于等于零的项。如果业务要优先保证玩家所在小队的视野，就在调用 `SetSources` 之前先排列这些单位。

![暂停视野后比较五个源、两个源与清空视野，地面开口随有效源数减少](image/Unity-FogOfWar-rendering/vision-count.png)

工程验算向组件提交了六个有效源，返回五，最后一个半径槽等于第五个源的半径。清空后 15 个浮点数均为零。这个实现在片元上最多循环五次，适合视野源数量较小、还需要每帧移动的场景。若把上限扩为几十个源，覆盖像素数和每像素遍历次数会一起决定成本。可以进一步评估把圆预先画到视野 RenderTexture，再由地面 Shader 查一次遮罩的做法。[视野源写入](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Vision/DynamicVisionRenderer.cs#L23-L64) · [片元视野循环](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Shaders/DynamicVisionFog.shader#L235-L249)

## 陆、 既然已经开雾，溶解层怎样还原上一帧

### 1. 先提交探索结果，再读取前后的遮罩

下面用内城示例的调用顺序表达交接。底层此时立刻切换到新遮罩，叠在上面的第二个 Renderer 开始播放。

```csharp
fog.ClearTemporaryReveal();
fog.Mask.RevealRect(block);
fog.Mask.Apply();
dissolve.Play(fog.Mask, block, 1.7f);
```

在第一块街区解锁后，$x=-3$、$y=-5$ 对应索引 $81$，位于它右侧第一列。那时纹理值为 `191`。解锁右侧的第二块街区以后，该格成为已探索，变成 `0`。更远的 $x=4$ 则从 `255` 变成新的软边 `191`。一层只在解锁矩形里绘制的过渡，会漏掉这条移动了一格的软边。[连续解锁的示例顺序](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Samples~/05_CityFogReveal/CityFogRevealDemo.cs#L35-L58)

### 2. 裁到矩形及相邻软边，再筛掉未减弱的雾

溶解 Shader 先把矩形边界在每轴扩张 1.5 个 texel。扩张范围包含一格软边，也给双线性采样留出半个 texel。然后读取两张纹理中的 $M_{\text{before}}$ 和 $M_{\text{after}}$。只有它们的差大于约 $10^{-5}$ 时才绘制叠层。原本已探索的格子对应 $0-0$，它们保持露出；旁边仍完全覆盖的格子对应 $1-1$，可以交给底层继续显示。[溶解区域与差值裁剪](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Shaders/FogRevealDissolve.shader#L178-L185)

### 3. 解一次 source-over 公式

设同一片元上云纹本身的不透明度是 $p$，底层更新前后分别为 $A_{\text{old}}=pM_{\text{before}}$ 和 $A_{\text{new}}=pM_{\text{after}}$。要在动画刚开始时还原旧的总覆盖率，需要满足：

$$
\begin{aligned}
A_{\text{old}} &= A_{\text{overlay}}+(1-A_{\text{overlay}})A_{\text{new}}\\
A_{\text{overlay}} &= \frac{p(M_{\text{before}}-M_{\text{after}})}{1-pM_{\text{after}}}
\end{aligned}
$$

如果底层从 $0.6$ 降到 $0.2$，叠层初始 Alpha 应为 $(0.6-0.2)/(1-0.2)=0.5$。检验一下，$0.5+(1-0.5)\cdot0.2=0.6$。直接使用差值 $0.4$ 只会恢复到 $0.52$。Shader 对分母做最小值保护，再将结果钳到 $[0,1]$。这里推导的是两层雾覆盖地面时的总系数，底层和叠层颜色是否吻合还取决于材质参数、云纹和 UV 对齐。[补雾层的 Alpha](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Shaders/FogRevealDissolve.shader#L237-L243)

### 4. 噪声让不同片元在不同时间散开

在解锁矩形内重新计算局部 UV $q$。代码用 $N(q)-N(1-q)$ 得到有正有负的云纹偏移，并以 $\sqrt{2}\lVert q-0.5\rVert$ 给中心到外缘加上径向趋势。这两部分得到每个片元各自的阈值。接近边界时，阈值进一步抬高，软边可以等到云雾前沿到达才散开。

以矩形中心为例，$q$ 与 $1-q$ 相等，两次采样相减刚好为零，径向项也是零。混合基准 $0.5$ 与径向项时使用权重 $0.35$，所以中心阈值是 $0.325$。在进度 $0.5$ 时前沿是 $0.5$，中心阈值低于前沿下界 $0.4$，覆盖系数已经降到零。边缘片元则可以因为较高阈值而继续保留旧雾。两个样本相减也会抵消它们共有的亮度偏置。

`front` 随时间从 $-0.1$ 到 $1.1$。对固定的阈值，`smoothstep(front - 0.1, front + 0.1, threshold)` 会从一逐渐降到零。初始补偿乘以该覆盖因子，就是这一帧的叠层 Alpha。样例在 `Update` 内用 `Time.unscaledTime` 计算经过的秒数，时间到达 1.7 秒时关闭叠层 Renderer。

![同一街区按零、四分之一、二分之一、四分之三和完成五个阶段渲染的溶解过程](image/Unity-FogOfWar-rendering/dissolve-stages.png)

开头的 GIF 与这张分解图由同一 Shader 按指定进度渲染，用来观察阈值前沿。示例运行时按真实经过的时间驱动进度。若同一个溶解组件在动画结束前又收到下一次 `Play`，它会改用新批次的旧纹理和矩形。需要同时表现多个街区时，项目侧需要决定合批或管理多个效果实例。[噪声、径向项与前沿](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Shaders/FogRevealDissolve.shader#L195-L204) · [时间推进](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Runtime/Effects/FogRevealDissolve.cs#L57-L92)

## 柒、 工程验算与更新成本

### 1. 逐次开雾与恢复探索

![世界地图示例依次解锁三个省份，开雾区域随解锁进度扩大](image/Unity-FogOfWar-rendering/world-exploration.gif)

世界地图只需保存解锁数据，即可重建同样的渲染遮罩。接入时令遮罩平面的 UV 与格子范围对齐，读完存档后批量提交。

```csharp
var mask = fogRenderer.Initialize(mapBounds);
foreach (var province in unlockedProvinces)
    mask.RevealCells(province.Cells);
mask.Apply();
```

![逐批解锁和按同一进度重建的世界地图画面对照，开雾区域一致](image/Unity-FogOfWar-rendering/exploration-replay.png)

在测试工程逐次解锁三个省份，再按相同进度重建，两个 Alpha8 遮罩的 384 个字节逐一相同，其中 239 格已探索。内城示例的 `(-9,-5)` 在预览时 `IsExplored` 仍为 `false`。第二次解锁确认前后，索引 `81` 的像素从 `191` 变为 `0`，索引 `88` 从 `255` 变为 `191`。本包 8 项 EditMode 测试全部通过，覆盖负坐标、预览隔离、软边、视野源筛选、溶解快照与 Shader 支持情况。[Fog of War 测试](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/Tests/EditMode/FogOfWarRenderingTests.cs)

### 2. 软边循环和纹理提交各花多少时间

`RevealRect` 的工作量取决于与地图相交的解锁格数。发生变化的 `Apply()` 随整张遮罩的像素数增长，因为它复制整张纹理。打开软边后还要遍历格子，按需读取邻居。把许多解锁合进同一批，能减少这些全图操作的次数。

测量环境为 Unity 2022.3.62f3c1 Editor、URP 14.0.12、Direct3D 11，硬件为 i7-6700K 和 GTX 970。每次重置遮罩，解锁居中的矩形，其宽和高各占全图一半。每项预热 10 次，正式计时 50 次，分别用主线程计时包住 `RevealRect()` 与组件的 `Apply()`。后者包含 CPU 复制、可选软化和 Unity 的纹理提交调用。

| 遮罩尺寸 | `RevealRect`，开启软边（ms） | `Apply`，关闭软边（ms） | `Apply`，开启软边（ms） |
| --- | ---: | ---: | ---: |
| 256 × 256 | 0.153 / 0.229 | 0.011 / 0.018 | 0.211 / 0.317 |
| 512 × 512 | 0.612 / 0.928 | 0.045 / 0.097 | 0.869 / 1.411 |
| 1024 × 1024 | 2.448 / 3.152 | 0.313 / 0.518 | 3.629 / 5.049 |
| 2048 × 2048 | 10.188 / 13.091 | 1.819 / 2.372 | 14.992 / 18.151 |

每个单元格依次列出中位数和 P95。2048 × 2048 的软边上传中位数约为 15 ms，在大地图上，全图更新的频率会直接影响主线程开销。GPU 在提交后的实际执行时间需要另行捕获。

如果地图尺寸增大且每批只改动极少格子，可以按地图块管理独立遮罩。边界处依然需要读取相邻块的探索状态，否则四邻域软化在块边会断开。一个项目还可以按更新频率分别管理静态探索遮罩与每帧移动的视野源，让重建探索、更新当前位置和播放局部溶解拥有各自的时机。

## 捌、 复现示例与接入

在 Unity Package Manager 中通过 Git URL 安装对应提交，导入 `Fog of War Samples`。打开 `01_WorldFogExploration`、`02_BattleRoyaleVision` 或 `05_CityFogReveal` 后进入 Play Mode，按界面操作。

![UPilot 捕获的内城开雾操作区与同一示例的地图相机画面](image/Unity-FogOfWar-rendering/city-game-view.png)

```text
https://github.com/codingriver/fogofwar.git#311a89c532abc7c8a7e4da10201c40ded48396a3
```

读源码时可以从场景脚本跟到 `ExplorationFogMask.Apply()` 和两层 Shader。如果要在同一张地图上绘制占领边界、圈区预警或小地图，区域状态纹理还可以保留离散状态，并从格子集合生成网格描边。[Fog of War 安装和样例](https://github.com/codingriver/fogofwar/blob/311a89c532abc7c8a7e4da10201c40ded48396a3/README.md) · [Unity 地图区域渲染的实现原理](Unity-MapRegions-rendering.md)
