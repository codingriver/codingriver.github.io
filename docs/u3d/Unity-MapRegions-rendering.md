---
title: "Unity 地图区域渲染的实现原理"
date: "2026-12-18"
categories:
  - u3d
tags:
  - Unity
  - Shader
  - Mesh
  - 计算几何
  - 地图渲染
tableOfContents:
  minHeadingLevel: 2
  maxHeadingLevel: 4
---

# Unity 地图区域渲染的实现原理

两块联盟领土中间原本隔着一段空地。连接它们之后，外围边线要变成一个闭合轮廓，原有孔洞仍要单独画出来。把格子的四条边直接画出来，会看到许多内部网格线。让边线沿占领区的外露边走一圈，再从走过的路径构建 Mesh，才能把共享边从最终画面中去掉。

![联盟领土由两块分离地形变成一块连通区域，左侧领土的孔洞边线始终保留](image/Unity-MapRegions-rendering/territory-merge.gif)

全文以 Map Regions `0.1.1` 为准。先用九个占领格解释轮廓，再沿同一条边推导 Mesh 的顶点和 UV。最后回到大逃杀示例，看 Shader 怎样直接从区域状态纹理推导边界。[Map Regions 源码](https://github.com/codingriver/mapregions/tree/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22) · [联盟领土示例](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Samples~/04_AllianceTerritoryOutline/AllianceTerritoryOutlineDemo.cs)

## 壹、 区域数据有两条渲染路径

| 表现 | 输入 | 输出 |
| --- | --- | --- |
| 地面填色、预警与小地图 | 每格的区域状态 | 共享纹理和片元颜色 |
| 联盟领土描边 | 占领格子或闭合轮廓 | 有宽度的三角带 |
| 内城街区边框 | 正交闭合轮廓 | 直线、外角与内角 Sprite |

状态纹理把边界计算留在 Shader，每个片元可以按当前位置判断颜色和描边。Mesh 和 Sprite 都从 CPU 算好的闭合轮廓开始，区别在于后续怎样给轮廓增加宽度、纹理和拐角。大逃杀示例同时演示了这两条路径。地面和小地图共用遮罩；可选的 Mesh 边框则来自安全区的占用格子。[圈区示例的状态与轮廓更新](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Samples~/03_BattleRoyaleRegionOverlay/BattleRoyaleRegionOverlayDemo.cs#L25-L65)

```mermaid
flowchart LR
    State["区域状态"] --> Mask["RegionStateMask"]
    Mask --> Shader["RegionStateOverlay Shader"]
    Shader --> Ground["地面和小地图"]
    Cells["占领格子"] --> Trace["GridContourBuilder"]
    Trace --> Ring["闭合轮廓"]
    Ring --> Mesh["Mesh 三角带"]
    Ring --> Sprite["Sprite 直线与转角"]
```

## 贰、 从格子提取有孔洞的轮廓

### 1. 有邻居的边留在区域内部

在整数格坐标中，格子 $(x,y)$ 表示以该点为左下角的单位方格。取一个 $3\times3$ 的环，把中心 $(1,1)$ 空出来，再在 $(4,1)$ 放一个岛格。示意图里顶行是 $y=2$，底行是 $y=0$。

```text
■■■··
■·■·■
■■■··
```

每个格子的四条候选边按下、右、上、左的顺序定向。以格子 $(0,0)$ 为例，下边是 $(0,0)\to(1,0)$，右边是 $(1,0)\to(1,1)$。沿着边的方向走，当前占领格总在左边。仅当边另一侧没有占领格时，这条边才进入邻接表。

有 $N$ 个格子、$S$ 对共享边时，外露单位边的数量为 $E=4N-2S$。环形区域有八对共享边，加上岛格一共九格，因此 $E=36-16=20$。这 20 条边分别属于外圈 12 条、孔边 4 条和岛边 4 条。格子先进入 `HashSet<Vector2Int>` 去重，再按坐标排序，由此固定起始边和轮廓生成顺序。[去重、排序与外露边](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Geometry/GridContourBuilder.cs#L50-L73)

![空心区域与独立格的外露有向边。连接格填入后，外部轮廓合并，中心孔洞保留](image/Unity-MapRegions-rendering/contour-rings.png)

### 2. 对角接触时，用叉积选择下一条边

如果只有 $(0,0)$ 和 $(1,1)$ 两格，它们在 $(1,1)$ 共用一个顶点。沿第一格的右边从 $(1,0)$ 向上走到这个顶点，下一条边可能向左，也可能向右。前者沿第一格的上边继续，后者会绕到第二格的下边。

代码求当前方向 $a$ 和后继方向 $b$ 的二维叉积，并选择尚未使用且叉积最大的一条边。

$$
\operatorname{cross}(a,b)=a_xb_y-a_yb_x
$$

此时 $a=(0,1)$。向左的 $b=(-1,0)$ 给出 $+1$，向右的 $b=(1,0)$ 给出 $-1$，于是先闭合第一格。第二格会从自己的未使用边开始追踪。对正交单位边，叉积 $+1$、$0$、$-1$ 分别对应左转、共线、右转。一个暴露的单位边只朝一个方向加入，反向沿同一路径返回没有候选边。[沿邻接表追边](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Geometry/GridContourBuilder.cs#L74-L97) · [最大叉积选边](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Geometry/GridContourBuilder.cs#L112-L125)

### 3. 有符号面积决定外环或孔洞

闭合轮廓的有符号面积由鞋带公式计算，最后一个顶点与第一个顶点相连。

$$
A=\frac12\sum_{i=0}^{n-1}
(x_i y_{i+1}-x_{i+1}y_i)
$$

外环一直把占领区放在移动方向的左侧，沿标准 XY 坐标逆时针走，面积为正。孔边也保持同样的左右关系，但占领区环绕着孔，因此孔边顺时针走，面积为负。

| 轮廓 | 分离时的面积 | 填入连接格 $(3,1)$ 后 |
| --- | ---: | ---: |
| 主外环 | 9 | 与岛格外环合成一个面积为 11 的环 |
| 岛格外环 | 1 | 纳入主外环 |
| 孔洞 | −1 | −1 |
| 合计 | 9 | 10 |

鞋带公式还可用来验证轮廓是否把格子完整包住。单个格子贡献面积一，内部共享边在有向面积求和中会相互抵消。现有测试遍历 $3\times3$ 网格的 512 种占用组合，把所有轮廓的有符号面积相加，与占用格数比较。

### 4. GPU 只需要拐角

追踪过程中，位置以单位边为步长变化。闭合后比较每个顶点前后的方向，方向相同就省去该点。比如一个宽 32 格、高 32 格的矩形有 128 条外露单位边，输出却只有四个拐角。边追踪仍需访问这 128 条边，Mesh 构建只需处理压缩后的四点。以去重后的格子数 $N$ 和外露边数 $E$ 计，排序与查边的预期时间复杂度是 $O(N\log N+E)$，额外空间为 $O(N+E)$。如果原始输入有大量重复项，读入和去重还要计入输入的完整长度。[面积与环方向](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Geometry/GridContourBuilder.cs#L8-L31) · [共线点压缩](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Geometry/GridContourBuilder.cs#L86-L97) · [面积相关测试](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Tests/EditMode/MapRegionRenderingTests.cs#L11-L55)

## 叁、 从闭合轮廓生成有宽度的 Mesh

### 1. 用每格尺寸把二维点放到 XZ 平面

轮廓保留输入格子坐标。构建描边时，先把每个点乘每格尺寸 $(s_x,s_y)$，在这个已缩放的二维空间中求方向、线宽偏移和沿线长度，最后映射为 Mesh 局部坐标 $(xs_x,0,ys_y)$。非正方形格子因此会改变沿线长度。整个地图的位置和朝向可以通过 Renderer 的 Transform 对齐。

在直边上，方向单位向量是 $d$，法线为 $n=(-d_y,d_x)$。将中心线点 $P$ 沿法线偏移半个线宽，可得两侧顶点 $P\pm(w/2)n$。拐角同时属于两条边，不能同时沿两条不同的法线偏移同一个点。

### 2. 在拐角求斜接偏移

设拐点入边、出边的单位法线为 $n_0,n_1$。取两法线的和并归一化得到斜接方向 $m$。令该方向上的偏移长度为 $L$，它在出边法线上投影后，应等于半个线宽。

$$
\begin{aligned}
m &= \frac{n_0+n_1}{\lVert n_0+n_1\rVert}\\
L(m\cdot n_1) &= w/2\\
L &= \frac{w/2}{m\cdot n_1}
\end{aligned}
$$

联盟示例的近景线宽为 $0.35$。在 $90^\circ$ 转角处，斜接方向与两条法线各成 $45^\circ$，因此两侧顶点各沿 $m$ 偏移 $0.175/\cos45^\circ\approx0.2475$。当投影很小时，除法会放大尖角。源码在投影大于 $0.25$ 时使用斜接，否则沿出边法线偏移半个线宽。格子生成的常规轮廓是直角轮廓，这一分支也覆盖调用者直接传入的更尖轮廓。[斜接与退化处理](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Geometry/ContourStrokeMeshBuilder.cs#L29-L49)

![轮廓转弯后，两条法线的角平分线形成斜接偏移。中心线两侧顶点连接成同一条三角带](image/Unity-MapRegions-rendering/mesh-miter.png)

### 3. 闭合处的顶点为什么要重复

一个拐点生成两个顶点。它们同下一个拐点的两个顶点构成两片三角形，索引按 `(v, v+1, v+2)` 和 `(v+2, v+1, v+3)` 填入。生成最后一段时再写一对与起点位置相同的顶点，闭合处可以保留不同的 U，从而使三角带沿整圈连续采样。

对一个有 $n$ 个拐点的环，总计 $2(n+1)$ 个顶点、$2n$ 个三角形、$6n$ 个索引。四个拐点的矩形对应 10 个顶点、8 个三角形、24 个索引。包检查整张 Mesh 的顶点数，超过 65,535 时使用 32 位索引。一个 Mesh 可以包含多个外环和孔洞，各环分别开启和闭合自己的三角带。[顶点、索引和格式](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Geometry/ContourStrokeMeshBuilder.cs#L26-L64)

### 4. U 沿路径累加，V 横跨描边

从第一个顶点开始，累计每一段的长度。贴图每隔 $L_{\text{repeat}}$ 个局部单位重复一次。

$$
s_i=\sum_{k=1}^{i}\lVert P_k-P_{k-1}\rVert,\qquad
u_i=s_i/L_{\text{repeat}}
$$

一对顶点共享同一个 U，分配 $v=0$ 和 $v=1$。以联盟场景的重复长度 $1.4$ 为例，一段长 $7$ 的直线会让 U 增加 $5$。闭合点从空间上回到了起点，但 U 会继续增长到周长除以重复长度。若项目希望闭合处的纹理花纹完全对齐，可以按周长选择恰好重复整数次的长度。[累计长度和 UV](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Geometry/ContourStrokeMeshBuilder.cs#L27-L47)

## 肆、 远景线条怎样在缩小后仍可辨认

对于正对屏幕的描边，一个高度为 $H_{\text{px}}$ 像素、正交尺寸为 $s$ 的相机，竖直方向每个世界单位约有 $H_{\text{px}}/(2s)$ 个像素。线宽乘这个比例，得到近似的屏幕线宽。地图拉远后，当线只覆盖一两个像素，纹理横截面的亮峰很容易被采样平均掉。

`MeshRegionOutlineRenderer` 为近景和远景分别缓存 Mesh。联盟例子将远景线宽放大到 $1.7$ 倍，即从 $0.35$ 变成 $0.595$。切换策略由调用方触发 `SetFarLod`。第一次切换时会为该档构建网格，切回已构建的一档可直接换回原网格。格子、轮廓或样式变化时标记 `dirty`，下次重建会同时清理两档缓存。

远景材质也改变了横截面的采样方式。从 $v$ 计算离线心的对称距离 $d=|2v-1|$，再将中心一小段压到纹理轮廓的峰值附近。

$$
v'=\operatorname{lerp}\left(
\frac{3.5}{64},\thinspace1,\thinspace
\operatorname{saturate}\left(\frac{d-0.12}{1-0.12}\right)
\right)
$$

这样一来，中心附近 $d\le0.12$ 的区域使用同一个峰值采样，外侧继续沿纹理的衰减曲线过渡。几何变宽和采样加粗可以在同机位下分别观察。

这张 64 像素高的横截面纹理用两个不同宽度的高斯项构造 Alpha。窄项权重为 $0.76$，决定线心实色部分，宽项权重为 $0.24$，负责余辉。两项都以距纹理 UV 原点 3.5 个 texel 的位置为峰值。远景 Shader 采样的常量随这张纹理而定，替换描边贴图时，峰值位置要随贴图一起核对。[横截面纹理生成](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Tools~/generate_package_textures.py#L68-L77)

![同一领土与同一相机下，近景线宽和远景线宽的画面对比](image/Unity-MapRegions-rendering/territory-lod.png)

工程验算中，近景切到远景再切回后，`MeshFilter.sharedMesh` 恢复为第一次构建的近景对象。[远近 Mesh 缓存](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Renderers/Mesh/MeshRegionOutlineRenderer.cs#L43-L89) · [远景纹理横截面采样](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Shaders/RegionOutlineMeshLod.shader#L51-L59)

## 伍、 用 Sprite 拼出内城街区边界

![从左侧街区逐区占领，绿色已占领边界合并，红色边界移动到后续目标](image/Unity-MapRegions-rendering/district-claim.gif)

### 1. 一条边对应线段，一个转弯对应角件

正交轮廓的相邻两段可以用叉积判断左转或右转。当前代码将正的叉积映射为外角，负的映射为内角。美术资源中的两种角件都以朝左、朝下为基准，外角用中心枢轴，内角用右上角枢轴。代码根据出边方向旋转角件，将外角和内角分别加上 $180^\circ$ 与 $90^\circ$ 的偏移。替换美术资源时，方向和枢轴要与这一约定相符。

### 2. 给端点留出角件的位置

设经过拐点的两段长度为 $L_0,L_1$，描边宽度为 $w$，每条相邻边预留的长度为 $t$。

$$
t=\min(w,\tfrac12\min(L_0,L_1))
$$

将一段长度为 $L$ 的边两端裁去 $t_{\text{start}}$、$t_{\text{end}}$，实际直线长度为 $L-t_{\text{start}}-t_{\text{end}}$，它的中心也按两端裁剪差移动。若边长为 $0.6$，线宽为 $0.43$，且两端的另一条相邻边都更长，则每端最多留出 $0.3$，这一段只显示角件。超过零长度的直段才会创建或复用一个直线 SpriteRenderer。

![内城街区合并后的绿色边界局部，外凸角和向内凹入的转角由不同 Sprite 接入直线](image/Unity-MapRegions-rendering/sprite-corners.png)

组件在 `SetContours()` 中从池头开始分配显示对象，隐藏超过当前使用数量的对象。内城例子把全部已占领格子重新交给轮廓生成器。相邻街区变成同一片已占区域后，共享边在提取有向边那一步消失，之后便不会生成内部的 Sprite。[角件、裁剪和对象复用](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Renderers/Sprite/SpriteRegionOutlineRenderer.cs#L38-L112) · [内城街区刷新](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Samples~/06_CityDistrictOutline/CityDistrictOutlineDemo.cs#L43-L61)

## 陆、 状态纹理怎样画出区块颜色和边线

![推进圈区阶段时，地图与右下方小地图的安全区同时收缩](image/Unity-MapRegions-rendering/region-overlay.gif)

### 1. R 通道保存离散状态

| 状态 | 字节 | Shader 中的归一化值 |
| --- | ---: | ---: |
| Empty | 0 | 0 |
| Hazard | 127 | 约 0.498 |
| Warning | 204 | 0.8 |
| Safe | 255 | 1 |

包优先使用双通道 `RG16`，每格占 2 字节。不支持时用 `RGBA32`，每格占 4 字节。Shader 只读取 R，因此两种布局对应相同的业务状态。以范围左下角 $(-4,-2)$、宽度 $13$ 为例，格子 $(-3,0)$ 相对原点是 $(1,2)$，线性索引为 $27$。R 通道的起始字节偏移在两种布局下分别是 $54$ 与 $108$。

$$
i_{\mathrm{byte}}=\big[(y-y_{\min})W+(x-x_{\min})\big]\mathrm{Stride}
$$

两个 texel 的值如果双线性混合，就可能得到另一个状态的编码附近的值。使用点采样可以保留离散状态。后续边上的平滑来自计算出的线条距离。用于世界探索的迷雾纹理则能直接对连续覆盖率做插值，对应两种数据的不同含义。[状态编码和纹理格式](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Renderers/Mask/RegionStateMask.cs) · [战争迷雾遮罩](Unity-FogOfWar-rendering.md)

### 2. 一份坐标用于找格子，一份坐标用于描边

从地面或小地图的 UV 乘以纹理宽高，得到连续格子坐标 $p$。片元用两种方式处理这个坐标。

```hlsl
float2 p = i.uv * _MaskTex_TexelSize.zw;
float2 local = frac(p);
float2 cellCenter = floor(p) + 0.5;
```

$\mathrm{local}$ 给后续逻辑使用，是片元相对于所在格子左下角的位置。$\mathrm{cellCenter}$ 用于读取整个格子的状态。Shader 再给中心坐标加上八个偏移，读出上下左右与四个对角。一个格和八个邻居对同一状态标记的乘积为一时，中心格所在位置没有该类别的边线。警告状态会同时参与安全范围和警告两项掩码计算，因此遇到嵌套的安全区、预警区、危险区时，Shader 能在不同类别的边界分别计算颜色。[状态读取及八邻域](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Shaders/RegionStateOverlay.shader#L74-L169)

### 3. 用到边的距离补出凹角

设当前格的局部坐标为 $(u,v)$。它到上、下、左、右边的距离依次为 $1-v,v,u,1-u$。如果正北邻格的状态不属于当前轮廓，就把 $1-v$ 纳入最近边距的计算，其余三个方向同理。

凹角发生在正北和正东都属于同一状态，而东北对角缺失的时候。按前一条规则，上边和右边都不会形成直边。Shader 用 $d_{\text{NE}}=\max(1-u,1-v)$ 补上东北角。条件 $d_{\text{NE}}<r$ 要求水平和竖直距离都小于 $r$，所以角落是一个方形区域，能接上两条直边。取最小值会把两个方向任一满足的区域都纳入，使边线延伸到整条边上。

![状态纹理的八邻域采样和缺失东北对角时的方形补角范围](image/Unity-MapRegions-rendering/region-sampling.png)

### 4. 像素足迹、光晕与预警闪烁

Shader 在 `floor`、`frac` 和分支处理之前，对连续的 $p$ 求 `fwidth`。对单个标量分量，`fwidth` 是屏幕 X、Y 方向导数绝对值的和。代码取两个格子坐标分量中较大的足迹的一半，并限制在 $[0.0001,0.25]$，作为抗锯齿宽度 $a$。用连续坐标做导数可以避免格子边缘的锯齿跳变参与足迹估计。

$$
\begin{aligned}
w &= \max(0.07\,\texttt{\_Ammount},\thinspace a)\\
C_{\text{core}} &= 1-\operatorname{smoothstep}(w-a,\thinspace w+a,\thinspace d)\\
C_{\text{edge}} &= \operatorname{lerp}\left(0.7(1-d)^3,\thinspace1,\thinspace C_{\text{core}}\right)
\end{aligned}
$$

边缘距离 $d$ 选用直边或凹角补线计算出的最近值。临近边缘时实线覆盖趋近一，离开核心后按三次曲线衰减为光晕。预警分支还用 $(\sin(\texttt{\_Time.y}\cdot\texttt{\_Frequency})+1)/2$ 驱动随时间变化的颜色。文章开头的圈区帧序列主要展示空间边界的同步变化，预警在正常运行时按时间推进。[描边和抗锯齿](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Shaders/RegionStateOverlay.shader#L95-L147) · [预警线和安全区线](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Runtime/Shaders/RegionStateOverlay.shader#L171-L197)

同一个 `RegionStateMask` 可以绑定给两个 UV 对齐的 Renderer。大逃杀样例每推进一阶段，就先把整图填为危险，再写入预警区与安全区，然后批量上传一次。地面和小地图的实体尺寸不同，但同一 UV 对应的是同一个格子。

![UPilot 捕获的大逃杀阶段操作界面和同阶段的相机画面，地面与小地图的边界同步](image/Unity-MapRegions-rendering/region-game-view.png)

## 柒、 工程数据怎样验证算法

### 1. 联盟领土合并前后

![联盟领土分离和连接的同机位对照。连接后外环数量减少一个，内孔仍清晰可见](image/Unity-MapRegions-rendering/territory-hole.png)

在联盟领土示例读取了运行时轮廓，以及实际挂到 `MeshFilter` 的网格。有符号面积之和与唯一占领格数一致。

| 指标 | 分离 | 连接 |
| --- | ---: | ---: |
| 占领格数与有符号面积 | 113 | 122 |
| 外环 / 孔洞 | 2 / 1 | 1 / 1 |
| 压缩后拐点数 | 14 | 14 |
| Mesh 顶点 / 三角形 / 索引 | 34 / 28 / 84 | 32 / 28 / 84 |

地面与小地图在四个圈区阶段都引用同一张 `24×16` 的 `RG16` 状态纹理。本包 10 项 EditMode 测试全部通过，包含 512 种占用组合、孔洞与对角接触、Mesh 闭环和缓存，以及单格和四个凹角方向的像素验证。[Map Regions 测试](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/Tests/EditMode/MapRegionRenderingTests.cs)

有三个环时，每个环都补写一对首尾重叠的顶点。合并后如果拐点总数相同而环数少一个，三角形数保持相同，顶点数则少两个。这也是为什么比较轮廓规模时，需要同时看格子数、环数和压缩后的拐点数。

### 2. 相同格子数，边界复杂度不同

四组输入均为 1,024 个占用格。测试使用 Unity 2022.3.62f3c1 Editor、URP 14.0.12、i7-6700K 和 GTX 970。输入预先建立，两项操作分别预热 10 次，正式测 50 次，报告主线程中位数和 P95。轮廓提取包含去重、排序和追边。Mesh 阶段在预先生成轮廓的基础上重建并设置顶点与索引，复用同一个 Mesh 对象。

| 格子形状 | 闭合环 | 拐点 | 顶点 | 轮廓提取（ms） | Mesh 构建（ms） |
| --- | ---: | ---: | ---: | ---: | ---: |
| 32 × 32 实心矩形 | 1 | 4 | 10 | 0.420 / 0.607 | 0.008 / 0.009 |
| 40 × 40 空心环，墙厚 8 格 | 2 | 8 | 20 | 0.466 / 0.687 | 0.011 / 0.015 |
| 32 × 16 底座接 16 道锯齿 | 1 | 66 | 134 | 0.867 / 1.351 | 0.042 / 0.047 |
| 独立单格岛屿 | 1024 | 4096 | 10240 | 3.942 / 16.426 | 2.562 / 5.641 |

实际领土的两档 LOD 都建好以后，交替切换的主线程调用处于微秒量级，测到的中位数约为 0.5 µs。该计时覆盖缓存切换调用。若要比较场景的实际渲染开销，还需要记录相机覆盖的像素和 GPU 时间。

轮廓提取要读输入的格子与所有外露单位边。随后的三角带构建则受拐点数影响更明显。地图上若有许多彼此分离的小岛，即使占用格数与一个矩形相同，也会因为闭合环数和转角数增加而输出更多顶点。决定哪套渲染方式合适时，可以先判断变化的来源。以地面和小地图同步显示状态为主的区域仍可走状态纹理；沿边走向需要独立样式、世界宽度和远景线型时，轮廓数据能将这些需求交给 Mesh 或 Sprite。

## 捌、 复现示例与接入

在 Unity Package Manager 中通过 Git URL 安装对应提交，导入 `Map Regions Samples`。打开 `03_BattleRoyaleRegionOverlay` 查看区域状态与可选网格边线，打开 `04_AllianceTerritoryOutline` 验证领土连接和远近线宽，打开 `06_CityDistrictOutline` 逐区占领并观察边界合并。

```text
https://github.com/codingriver/mapregions.git#ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22
```

项目已有占领格集合时，可从 `SetCells` 开始。已有外环和孔洞时，可以通过 `SetContours` 提供带正确绕向的点序列，再按项目的相机策略切换远景样式。

```csharp
outline.SetCells(ownedCells);
outline.SetStyle(Vector2.one, 0.35f, Color.cyan, 1.4f);
outline.Rebuild();
```

如果同一地图还要记录探索进度，迷雾可以保有自己的 Alpha 遮罩，让区域状态纹理继续只做状态解码与边线计算。[Map Regions 安装与接入](https://github.com/codingriver/mapregions/blob/ebb8c2ae1b2f53bb409061ffebbf11c6dd0cef22/README.md) · [Unity 战争迷雾的实现原理](Unity-FogOfWar-rendering.md)
