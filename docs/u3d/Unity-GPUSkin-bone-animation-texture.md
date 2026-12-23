---
title: "Unity GPUSkin 的骨骼动画烘焙与播放原理"
date: "2026-12-11"
categories:
  - u3d
tags:
  - Unity
  - Shader
  - GPU Instancing
  - 骨骼动画
tableOfContents:
  minHeadingLevel: 2
  maxHeadingLevel: 4
---

# Unity GPUSkin 的骨骼动画烘焙与播放原理

一个角色有几千个顶点。它从站立变成跑步时，动画纹理要为每个顶点存一个新位置吗？骨骼蒙皮利用了网格本身已有的信息。顶点在绑定姿势下的位置、影响它的骨骼及权重都可以复用。每帧变化的是骨骼姿势。把各帧的骨骼变换写进纹理，顶点着色器就能用同一份网格算出当前姿势。两个角色共享这份数据时，也可以各选各的帧。

下面用一个顶点把整条链路走一遍。先在纸上算出它的位置，再看编辑器把哪几个数写进纹理，最后跟着 Shader 把同一个位置读回来。真实角色使用 Skel 的跑步动画验算。本文讲解对应 GPUSkin 0.1.0 的 [`7c19914`](https://github.com/codingriver/gpuskin/commit/7c19914160b8175fc52a3102d1161ae0beb9de68) 提交，源码链接也指向该版本。

> **源码与安装**
>
> GPUSkin 源码已公开。在 Unity 2022.3 LTS、URP 14 工程中打开 **Window → Package Manager → + → Add package from git URL**，输入 `https://github.com/codingriver/gpuskin.git`。
>
> 安装后打开 **Window → GPUSkin → 示例 → 角色特效**，等待示例资产生成，再进入 Play Mode，即可看到两只 Skel 同步跑步。[GPUSkin 源码仓库](https://github.com/codingriver/gpuskin) · [模型烘焙与播放操作手册](https://github.com/codingriver/gpuskin/blob/main/Documentation~/QuickStart.md)

## 壹、 骨骼蒙皮的数学原理<a name="壹骨骼蒙皮的数学原理"></a><a id="壹--骨骼蒙皮的数学原理"></a>

### 1. 绑定顶点 p 在哪个空间

假设一根骨骼的关节在模型的 $(1,0,0)$，顶点在 $(2,0,0)$。骨骼绕自己的 Z 轴转 90°，如果它完全控制这个顶点，顶点会落在哪里？看动图时先盯住关节，再看从关节伸出去的那一段。关节没有移动，一单位长的偏移从 X 方向转到了 Y 方向，所以答案是 $(1,1,0)$。

![固定视角的三维关节动画。骨骼绕 Z 轴从 0° 转到 90°，先显示单骨骼驱动的点，再显示与保持原姿势的第二根骨骼按 3 比 1 混合的点。](image/Unity-GPUSkin-bone-animation-texture/joint-skinning-3d.gif)

这段动画用了四套坐标。**网格局部空间**给出绑定顶点的起点，**骨骼局部空间**描述顶点相对关节的偏移，**模型根空间**让不同骨骼驱动的点可以相加，**世界空间**决定角色在场景里站在哪里。例子中，网格原点与模型根重合，两者的轴也重合。实际 FBX 中，网格节点可以有自己的变换。

### 2. 一根骨骼怎样带动顶点<a id="_3"></a>

以下用列向量 $p=(x,y,z,1)^T$ 表示一个位置。矩阵从右向左作用。整个计算分为两段：先以绑定姿势为基准，求出相对关节的偏移；再按当前姿势，把这个偏移放回模型中。

#### 2.1 绑定矩阵 P：求相对关节的偏移<a id="31-p"></a>

记 $W_{\mathrm{mesh,bind}}$ 为绑定时网格到世界的矩阵， $W_{i,\mathrm{bind}}$ 为同一时刻骨骼 $i$ 到世界的矩阵。先把绑定顶点放进世界，再用骨骼的世界逆矩阵把它换到骨骼局部空间。这两步合成的矩阵已保存在网格的 `bindposes[i]` 中。[Unity Mesh.bindposes](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Mesh-bindposes.html)

$$
P_i=W_{i,\mathrm{bind}}^{-1}\thinspace W_{\mathrm{mesh,bind}}
$$

将整个模型摆在世界 X = 10。绑定时网格位于 X = 10，骨骼 2 的关节位于 X = 11。用 $T_x(d)$ 表示沿 X 平移 $d$，就有 $P_2=T_x(-11)T_x(10)=T_x(-1)$。

$$
P_2=
\begin{bmatrix}
1 & 0 & 0 & -1 \\
0 & 1 & 0 & 0 \\
0 & 0 & 1 & 0 \\
0 & 0 & 0 & 1
\end{bmatrix}
$$

网格顶点 $p=(2,0,0,1)^T$ 乘上这份矩阵得到 $P_2p=(1,0,0,1)^T$。第一个分量正好是动图中从关节伸出去的一个单位。

#### 2.2 姿势矩阵 A：将骨骼放回模型<a id="32-a"></a>

现在让骨骼绕 Z 轴转 90°。记 $W_i(f)$ 为第 $f$ 帧骨骼到世界的矩阵， $R(f)$ 为同一帧模型根到世界的矩阵。 $W_i$ 把当前骨骼局部点带入世界， $R^{-1}$ 把结果换到模型根空间，因此 $A_i(f)=R(f)^{-1}W_i(f)$。

$$
W_2=
\begin{bmatrix}
0 & -1 & 0 & 11 \\
1 & 0 & 0 & 0 \\
0 & 0 & 1 & 0 \\
0 & 0 & 0 & 1
\end{bmatrix}
$$

$$
A_2=T_x(-10)\thinspace W_2=
\begin{bmatrix}
0 & -1 & 0 & 1 \\
1 & 0 & 0 & 0 \\
0 & 0 & 1 & 0 \\
0 & 0 & 0 & 1
\end{bmatrix}
$$

矩阵的第一列告诉我们，骨骼的局部 X 轴现在指向模型的 Y 轴。最后一列告诉我们，骨骼原点在模型里的位置仍是 $(1,0,0)$。要找一个挂点，也只需把它在骨骼局部空间的位置乘以 $A_i$；若要取骨骼末端，就代入末端的局部偏移。

#### 2.3 蒙皮矩阵 M：合并两次变换<a id="33-m"></a>

顶点的起点是网格局部坐标，所以先乘 $P_i$，再乘 $A_i(f)$。这两次变换合成每根骨骼在当前帧的**蒙皮矩阵** $M_i(f)=A_i(f)P_i$。在本例中， $P_2$ 的平移 $(-1,0,0)$ 被 $A_2$ 旋转为 $(0,-1,0)$，再加上关节位置 $(1,0,0)$，因此乘积的平移列是 $(1,-1,0)$。

$$
M_2=A_2P_2=
\begin{bmatrix}
0 & -1 & 0 & 1 \\
1 & 0 & 0 & -1 \\
0 & 0 & 1 & 0 \\
0 & 0 & 0 & 1
\end{bmatrix}
$$

现在可以检查动图的第一个答案。矩阵第一行给出 $x=-y_{\rm bind}+1=1$，第二行给出 $y=x_{\rm bind}-1=1$，第三行给出 $z=z_{\rm bind}=0$。顶点正好落在 $(1,1,0)$。用 $A_2$ 作用于骨骼局部原点会得到关节位置，用 $M_2$ 作用于绑定顶点会得到该骨骼驱动的顶点位置。

### 3. 两根骨骼按 3∶1 混合<a id="31"></a><a id="_7"></a><a id="1_2"></a><a id="2_3"></a><a id="1"></a><a id="_2"></a>

在关节附近，一个顶点可以同时受几根骨骼牵引。网格为每个顶点保存一组骨骼编号 $b_j$ 和权重 $w_j$。每根骨骼都独立变换**同一个绑定顶点**。把这些位置变到同一模型根空间以后，再按权重求和，权重之和为 1。这就是线性混合蒙皮。实例的模型到世界矩阵记作 $T$。

$$
\begin{aligned}
p_{\rm model}(f)&=\sum_j w_j\thinspace M_{b_j}(f)\thinspace p \\
p_{\rm world}(f)&=T\thinspace p_{\rm model}(f)
\end{aligned}
$$

让骨骼 2 占 75%，另一根保持绑定姿势的骨骼 3 占 25%。本例的网格和模型根重合，骨骼 3 的蒙皮矩阵是单位矩阵，因而它给出原位置 $(2,0,0)$。混合点应落在两个结果的连线上，更靠近骨骼 2 给出的位置。

$$
0.75(1,1,0)+0.25(2,0,0)=(1.25,0.75,0)
$$

![动图终帧的平面验算。骨骼 2 单独驱动时顶点在 (1,1)，骨骼 3 单独驱动时在 (2,0)，两者的加权点在 (1.25,0.75)。](image/Unity-GPUSkin-bone-animation-texture/bind-pose-blend.png)

把播放实例摆在世界 X = 10，最终顶点在 $(11.25,0.75,0)$。换一个实例的位置只需换 $T$，前面的蒙皮结果仍然可用。[从模型空间到屏幕空间的矩阵变换](unity矩阵变换从模型空间到屏幕空间的转换.md)

### 4. 哪些量随帧 f 变化

| 数据 | 什么时候取值 | 哪些地方共用 |
| --- | --- | --- |
| 绑定顶点 $p$、骨骼编号 $b_j$、权重 $w_j$ | 网格绑定时确定 | 同一网格的所有动作和帧 |
| 绑定矩阵 $P_i$ | 骨骼与网格绑定时确定 | 同一骨骼槽的所有帧 |
| 当前姿势 $A_i(f)$、蒙皮矩阵 $M_i(f)$ | 对每个采样帧、每个骨骼槽求一次 | 当前帧引用该槽的所有顶点 |
| 实例变换 $T$ | 播放时取当前实例的变换 | 这个实例在本次绘制中的所有顶点 |

有了这个区分，就能决定哪些工作放到编辑器里。给定 $F$ 个采样帧、 $B$ 个骨骼槽，烘焙器只需计算 $F\times B$ 个蒙皮矩阵。哪怕上千个顶点都受同一根骨骼影响，这根骨骼在同一帧的矩阵依然只写一次。

## 贰、 编辑器烘焙：从 FBX 动画到骨骼纹理<a id="_4"></a><a name="贰编辑器烘焙从-fbx-动画到骨骼纹理"></a><a id="贰--编辑器烘焙从-fbx-动画到骨骼纹理"></a>

`Editor/Baking/GpuSkinBaker.cs` 在预览场景中实例化模型。烘焙器先遍历网格，建立固定的编号和权重，再逐动作、逐帧采样骨骼。图中的两条路径最终汇入同一个 `GpuSkinData` 资产。[GpuSkinBaker.cs](https://github.com/codingriver/gpuskin/blob/7c19914160b8175fc52a3102d1161ae0beb9de68/Editor/Baking/GpuSkinBaker.cs) · [BakeSkeleton.cs](https://github.com/codingriver/gpuskin/blob/7c19914160b8175fc52a3102d1161ae0beb9de68/Editor/Baking/BakeSkeleton.cs)

```mermaid
---
config:
  flowchart:
    rankSpacing: 22
    nodeSpacing: 18
    padding: 8
---
flowchart TB
    accTitle: 编辑器烘焙的数据流
    accDescr: 网格的顶点数据一次性写入 UV 通道。动作片段决定帧表。每帧采样骨骼，写入矩阵纹理，最后把网格、帧表和纹理绑定到同一资产。
    Mesh["FBX 网格、骨骼与 bind pose"] --> Slots["统一骨骼槽编号"]
    Slots --> UV["导出 Mesh<br/>UV2 编号、UV3 权重"]
    Clips["选入的 AnimationClip 和采样率"] --> Table["动作表<br/>起始帧、帧数、循环"]
    Table --> Sample["逐动作、逐帧采样姿势"]
    Slots --> Matrix["计算每个槽的蒙皮矩阵"]
    Sample --> Matrix
    Matrix --> Tex["动画纹理<br/>每矩阵写三个 texel"]
    UV --> Data["GpuSkinData"]
    Table --> Data
    Tex --> Data
```

### 1. 建立骨骼槽并导出 Mesh<a id="1_1"></a>

`BakeSkeleton.BuildMesh` 从每个 `SkinnedMeshRenderer` 读取 `sharedMesh`。源网格的局部编号 `i` 同时指向 `renderer.bones[i]` 和 `mesh.bindposes[i]`，这对数据决定一个烘焙槽。多个网格引用同一骨骼且绑定矩阵相同时共用槽；绑定矩阵不同则各占一槽。下文 $B$ 指这张槽表的长度。

对每个顶点，烘焙器读取 `Mesh.boneWeights` 的四组编号与权重，先映射到烘焙槽，再归一化权重。第一章的顶点最终会有 UV2 = `(2, 3, 0, 0)`、UV3 = `(0.75, 0.25, 0, 0)`。同一个分量位置上的编号和权重配对。若源文件有更多骨骼影响，这条四分量路径最多能表达其中四组。[Unity Mesh.boneWeights](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Mesh-boneWeights.html)

Unity 的 `mesh.uv2` 便捷属性返回 `Vector2[]`。UV **通道本身**可以用 `SetUVs(channel, List<Vector4>)` 写成四分量。这使普通 Mesh 的顶点着色器可以通过通用顶点输入取得四组索引与权重。下面这几行来自 `BakeSkeleton.BuildMesh`。原 FBX 保留蒙皮信息，烘焙出的那份网格随后清掉了原权重和绑定矩阵。[Unity Mesh.SetUVs](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Mesh.SetUVs.html)

```csharp
mesh.SetUVs(1, ids); mesh.SetUVs(2, weights);
if (smooth) WriteSmoothNormals(mesh);
mesh.boneWeights = Array.Empty<BoneWeight>();
mesh.bindposes = Array.Empty<Matrix4x4>();
```

### 2. 逐动作采样 Clip<a id="2_1"></a><a id="_5"></a>

#### 2.1 计算动作内帧与采样时刻

设采样率是 `fps`，`BakeFrames` 计算每段动作的帧数 $N=\max(1,\lfloor\mathrm{averageDuration}\times\mathrm{fps}+0.5\rfloor)$。动作内帧 $j$ 从 0 数到 $N-1$，对应的采样时刻是 `clip.length × j / N`。假设教学动作长 0.5 秒，`averageDuration` 同样为 0.5 秒，以 4 FPS 烘焙，就在 0 秒和 0.25 秒各采一次。

#### 2.2 采样骨骼姿势，换算全局帧

每段动作有自己的 `startFrame`，所有动作按顺序共用一张纹理。进入新动作时，先恢复采样模型各节点的初始局部变换，再调用 `SampleAnimation` 把模型摆到动作内的时刻。写纹理时换用**全局帧** $f=\mathrm{startFrame}+j$。

```csharp
clip.SampleAnimation(root, clip.length * j / entry.frameCount);
var inverse = root.transform.worldToLocalMatrix;
skeleton.WriteFrame(texture, (entry.startFrame + j) * data.boneCount * 3, inverse);
```

让这个教学动作排在整批动作的最前面，并在 0.25 秒时达到第一章的 90° 姿势。它从全局帧 0 开始，此时 $j=1$、 $f=1$。后文假设整批动作使用 22 个骨骼槽，分配到的纹理宽度是 256。若把这个动作排到其他动作后面，采样时刻照旧，写入纹理的起始位置会随 `startFrame` 改变。

### 3. 为每帧每槽计算 M<a id="3"></a>

在 `Editor/Baking/BakeSkeleton.cs` 的 `WriteFrame` 中，烘焙器遍历所有槽。`var matrix = inverse * bones[i].localToWorldMatrix * binds[i];` 对应第一章的 $M_i(f)=R(f)^{-1}W_i(f)P_i$。三个因子的来源如下。

| 代码读取的值 | 数学含义 | 从哪里取 |
| --- | --- | --- |
| `inverse` | $R(f)^{-1}$，世界到模型根 | 采样后读取模型根的 `worldToLocalMatrix`，这一帧的所有槽共用 |
| `bones[i].localToWorldMatrix` | $W_i(f)$，骨骼到世界 | 采样后读取第 $i$ 个槽所引用骨骼的当前变换 |
| `binds[i]` | $P_i$，绑定网格到骨骼 | 建槽时从源网格保存，后续直接复用 |

对全局帧 1、槽 2，这行代码的产物就是第一章的 $M_2$。烘焙器到这里已经算完骨骼的变换。对各个顶点做点积和加权的工作留给播放时的 Shader。若配置了绑点，烘焙器另外保存 `inverse * point.localToWorldMatrix`，CPU 查询该挂点时需要的是 $A$。

### 4. 把矩阵写入动画纹理

#### 4.1 将矩阵前三行拆成三个 RGBA texel

蒙皮包含旋转、缩放和**平移**。采用齐次坐标后，一个仿射矩阵是 4×4，最后一行恒为 $(0,0,0,1)$。只需存前三行，每行四个数。`RGBAHalf` 的 R、G、B、A 每个通道存一个 16 位浮点数，因此一个矩阵占 **3 个 texel、12 个分量、24 字节**。下表按实际写入顺序展开。

| 纹理位置 | R | G | B | A | 与顶点点积得到 |
| --- | ---: | ---: | ---: | ---: | --- |
| `s` | $m_{00}$ | $m_{01}$ | $m_{02}$ | $t_x$ | 变换后的 $x$ |
| `s + 1` | $m_{10}$ | $m_{11}$ | $m_{12}$ | $t_y$ | 变换后的 $y$ |
| `s + 2` | $m_{20}$ | $m_{21}$ | $m_{22}$ | $t_z$ | 变换后的 $z$ |

对上一步的 $M_2$，三次 `GetRow` 依次取出 `(0, -1, 0, 1)`、`(1, 0, 0, -1)`、`(0, 0, 1, 0)`。RGB 保存每一行的线性变换系数，A 保存该行对应的平移。第二个 texel 的 A 为 $-1$，正是矩阵相乘得到的 Y 平移。

#### 4.2 用全局帧号和骨骼槽计算像素坐标

帧号 $f$ 是**整张纹理的绝对帧号**。槽 $b$ 的首个 texel 序号为 $s=(fB+b)\times3$。给定任意一行的序号 $k=s+r$ 和纹理宽度 $W$，其像素坐标为 $(k\bmod W,\lfloor k/W\rfloor)$。即使三行跨越纹理行尾，分别换算三个坐标也能读回来。`BakeSkeleton.WriteFrame` 写入的实际代码如下。

```csharp
var matrix = inverse * bones[i].localToWorldMatrix * binds[i];
for (int row = 0; row < 3; row++, pixel++)
    texture.SetPixel(pixel % texture.width, pixel / texture.width, matrix.GetRow(row));
```

取 $f=1$、 $B=22$、 $b=2$、纹理宽度 256。前一帧占 $22\times3=66$ 个 texel，本帧的槽 0 和 1 再占 6 个，所以槽 2 从序号 72 开始。三行分别写在 $(72,0)$、 $(73,0)$、 $(74,0)$。运行时只要知道帧号和槽号，就能找到刚才的三个四元组。

![矩阵读写对照。矩阵前三行各写入一个 RGBA texel。Shader 依次读取 (72,0)、(73,0)、(74,0) 与同一绑定顶点 (2,0,0,1) 做点积，得到 x=1、y=1、z=0。](image/Unity-GPUSkin-bone-animation-texture/matrix-texture-readback.png)

从左往右跟踪图中的第二行：编辑器读出 `(1, 0, 0, -1)`，把它写到 `(73, 0)`。播放时 Shader 读回的 A 分量为 $-1$，所以顶点的 $y=1\times2+0\times0+0\times0-1\times1=1$。这个数可以和关节动图的终帧对照。

### 5. 组装 GpuSkinData<a id="5"></a>

| 数据 | 采集频率 | 烘焙结果和用途 |
| --- | --- | --- |
| 绑定顶点、法线、表面 UV、三角形与子网格 | 每份 Mesh 一次 | 继续作为绘制用网格。表面 UV 用于采样角色的颜色贴图。 |
| 骨骼编号、权重 | 每顶点一次 | UV2 → `TEXCOORD1`，UV3 → `TEXCOORD2`。两条通道都用 `SetUVs` 写入四分量。 |
| 骨骼和 bind pose | 每个骨骼槽一次 | 建立槽位映射，绑定矩阵参加每帧的 $M_i$ 计算。 |
| 所选动作、采样率和循环属性 | 每段动作一次 | `BakedClip` 记录名称、`startFrame`、`frameCount`、`loop`，资产记录 `fps`。 |
| 当前骨骼姿势、可选绑点姿势 | 每个采样帧 | 蒙皮矩阵写入纹理。配置过的绑点另外保存 $A_i$ 轨迹，供 CPU 查询。 |
| 源材质、表面贴图引用 | 每份配置一次 | 生成 GPUSkin 材质，绑定骨骼纹理和槽数。表面贴图仍由材质采样。 |

总采样帧数为 $F$ 时，需要 **$F\times B$ 个蒙皮矩阵**，有效区域占 $3FB$ 个 texel。增加同一骨架上的网格顶点会增加顶点数据和 Shader 工作量。提高采样率、增加动作或新增骨骼槽会增加纹理用量。当前烘焙器选择能容纳数据的二次幂矩形，创建线性、Point 过滤、Clamp、无 mipmap 的纹理。超过平台 `SystemInfo.maxTextureSize` 会报告所需容量。此时可降低采样率、删减片段，或把动作拆成多份独立烘焙资产。当前播放器按所绑定资产读取一张动画纹理。

## 叁、 运行时播放：Shader 如何从纹理还原顶点<a id="_6"></a><a name="叁运行时播放shader-如何从纹理还原顶点"></a><a id="叁--运行时播放shader-如何从纹理还原顶点"></a>

### 1. CPU 根据播放时间选帧

`BakedClip.FrameAt` 先计算 `floor(max(0, 播放秒数) × fps)`。循环动作对 `frameCount` 取余，非循环动作停在最后一个采样帧，再加 `startFrame`。`GpuSkinPlayer` 将得到的整数帧号写入 `_SkinFrames`。这条路径直接选择离散帧，低采样率会体现在动作的步进感上。[GpuSkinData.cs](https://github.com/codingriver/gpuskin/blob/7c19914160b8175fc52a3102d1161ae0beb9de68/Runtime/Data/GpuSkinData.cs) · [GpuSkinPlayer.cs](https://github.com/codingriver/gpuskin/blob/7c19914160b8175fc52a3102d1161ae0beb9de68/Runtime/Components/GpuSkinPlayer.cs)

```mermaid
---
config:
  flowchart:
    rankSpacing: 22
    nodeSpacing: 18
    padding: 8
---
flowchart TB
    accTitle: CPU 选帧与顶点着色器蒙皮
    accDescr: CPU 由时间和动作表选帧，提交变换及材质。GPU 对网格每个顶点读取编号和权重，从共享纹理取矩阵，做点积并加权，得到模型坐标，再变到世界空间。
    Clock["每实例的 CPU 输入<br/>播放时间、速度、动作表"] --> Frame["选出绝对帧号<br/>提交帧号和实例变换"]
    Shared["实例间共享<br/>Mesh、骨骼纹理、材质"] --> Read["顶点 Shader<br/>用帧号和 UV2 编号寻址"]
    Frame --> Read
    Read --> Rows["读取三个 RGBA texel"]
    Rows --> Dot["三行分别与绑定顶点做点积"]
    Dot --> Mix["按 UV3 权重加权求和"]
    Mix --> World["乘实例变换得到世界坐标"]
```

### 2. 组装 Mesh、材质和实例参数<a id="2_2"></a>

| 播放时取什么 | 数据从哪里来 | 使用者 |
| --- | --- | --- |
| 绑定位置、法线、普通 UV、四个编号与四个权重 | 当前 LOD 的共享 Mesh | 顶点 Shader 的 `POSITION`、`NORMAL` 及 `TEXCOORD` 通道 |
| `_BoneTexture`、`_BoneCount`、纹理宽度 | 烘焙资产、材质与纹理尺寸参数 | 按绝对帧号和骨骼槽计算整数 texel 坐标 |
| 身体帧、上半身帧 | 每实例的动作、时间、播放速度和动作表 | `_SkinFrames.xy`。配置上半身 Mask 时，编号加 1000 标记使用上层帧，实际槽号对 1000 取余。 |
| 模型到世界的矩阵、可选外观参数 | 当前实例 | 顶点进入场景时使用实例变换，各实例也可单独指定着色参数。 |

### 3. Shader 读三行并加权<a id="3_1"></a>

沿用第一章的绑定顶点 `p = (2, 0, 0, 1)`。播放到 0.25 秒时，CPU 已选好全局帧 1。动图把这一帧内的顶点计算放慢：先跟着高亮位置看 Shader 读哪三个像素，再看它们怎样分别算出顶点的 X、Y、Z。

![全局帧固定为 1。Shader 读取像素 72 至 74，算出槽 2 的顶点 (1,1,0)；再读取像素 75 至 77，算出槽 3 的顶点 (2,0,0)。两点按 0.75 和 0.25 加权得到模型坐标 (1.25,0.75,0)。](image/Unity-GPUSkin-bone-animation-texture/shader-vertex-readback.gif)

`Runtime/Shaders/Includes/Skin.hlsl` 用整数像素坐标和固定 LOD 0 取矩阵行。下面节选自 `ReadRow` 与 `SkinVertex`，保留了写入端同样的乘三、取余和整除。`v.positionOS.w` 为 1，因此每行的 A 通道自然加进平移量。[Skin.hlsl](https://github.com/codingriver/gpuskin/blob/7c19914160b8175fc52a3102d1161ae0beb9de68/Runtime/Shaders/Includes/Skin.hlsl)

```hlsl
// ReadRow
uint width = (uint)_BoneTexture_TexelSize.z;
return LOAD_TEXTURE2D_LOD(_BoneTexture, uint2(index % width, index / width), 0);
```

```hlsl
// SkinVertex 的四槽循环内
uint bone = (uint)v.bones[i];
uint frame = (uint)(bone >= 1000u ? frames.y : frames.x);
uint row = (frame * (uint)_BoneCount + bone % 1000u) * 3u;
float4 a = ReadRow(row), b = ReadRow(row + 1u), c = ReadRow(row + 2u);
position += v.weights[i] * float3(dot(a,v.positionOS), dot(b,v.positionOS), dot(c,v.positionOS));
```

一个顶点在这段循环里最多对应 12 次矩阵行读取。着色器用同一组三行的 `xyz` 分量变换法线方向，避免加上平移。循环结束后，`TransformObjectToWorld(position)` 把蒙皮位置变到世界空间。这个计算发生在一次绘制的顶点阶段，CPU 端的共享 `Mesh.vertices` 仍保存绑定姿势。

在动图的第一组读取中，UV2 给出槽 2。每帧有 22 个槽，每槽占三个像素，因此首序号是 `(1 × 22 + 2) × 3 = 72`。纹理宽 256，这三行都落在纹理的第 0 行。每次点积都使用同一个绑定顶点。

| 像素坐标 | RGBA 值 | 对顶点 $(2,0,0,1)$ 做点积 |
| --- | --- | ---: |
| `(72, 0)` | `(0, -1, 0, 1)` | 1 |
| `(73, 0)` | `(1, 0, 0, -1)` | 1 |
| `(74, 0)` | `(0, 0, 1, 0)` | 0 |

轮到槽 3 时，首序号变为 `(1 × 22 + 3) × 3 = 75`。第 75、76、77 个像素保存单位矩阵的前三行，同一个绑定顶点经这根骨骼变换后仍在 $(2,0,0)$。UV3 给出的两个非零权重是 0.75 和 0.25，累加结果正好落在动图中两个点的连线上：

$$
0.75(1,1,0)+0.25(2,0,0)=(1.25,0.75,0).
$$

这个结果是模型坐标，与第一章的手算结果一致。下面用同样的读法检查真实角色的一个左腿顶点。

## 肆、 Skel 真实数据验算<a name="肆skel-真实数据验算"></a><a id="肆--skel-真实数据验算"></a>

### 1. 查看 Skel 的七个动作<a id="1_3"></a>

![两只 Skel 播放同一段 Running_A。左侧角色叠加火焰，右侧角色使用基础材质，可对照腿和手臂的摆动。](image/Unity-GPUSkin-bone-animation-texture/skel-running.gif)

包内的示例源文件是 `Samples/Skel/Models/Skel.fbx`。在 **Window → GPUSkin → 示例 → 烘焙示例模型** 生成 `Assets/GPUSkinSamples/CrowdBenchmark/Generated/Skeleton_Warrior/Skeleton_Warrior.asset`。本文用这份资产验算。它的 LOD0 有 9 个网格，采用 30 FPS、123 个骨骼槽。七个动作共用一张 512 × 256 的 RGBAHalf 纹理。[Skel 示例说明](https://github.com/codingriver/gpuskin/blob/7c19914160b8175fc52a3102d1161ae0beb9de68/Samples/Skel/README.md)

| 动作 | 起始帧 | 帧数 | 烘焙的循环标记 |
| --- | ---: | ---: | --- |
| `Idle` | 0 | 32 | 是 |
| `Walking_A` | 32 | 32 | 是 |
| `Running_A` | 64 | 24 | 是 |
| `1H_Melee_Attack_Chop` | 88 | 32 | 是 |
| `1H_Melee_Attack_Stab` | 120 | 48 | 是 |
| `Hit_A` | 168 | 20 | 否 |
| `Death_A` | 188 | 24 | 否 |

合计 212 帧，共 **26,076 个蒙皮矩阵**，有效数据占 $212\times123\times3=78\thinspace 228$ 个 texel。整张纹理实际分配 $512\times256\times8=1\thinspace 048\thinspace 576$ 字节，即 **1 MiB**，其中包含二次幂尺寸留下的空余空间。

### 2. 解码跑步第 70 帧的左腿顶点

现在播放 `Running_A`。在 0.2 秒时，动作内帧号为 6，全局帧号为 `64 + 6 = 70`。从导出网格 `LOD0_7` 读取顶点 **156**（从 0 计数），绑定位置约为 `(-0.167812, 0.134235, -0.101959)`。它的 UV2 是 `(17, 16, 0, 0)`，UV3 约为 `(0.522406, 0.477595, 0, 0)`。按前面的 Shader 公式读取实际半精度纹理，可以得到以下中间结果。表中位置是模型局部坐标，保留六位小数。

| 骨骼槽 | 三个 texel 的位置 | 单独变换这个顶点的结果 |
| --- | --- | --- |
| 17 | `(281, 50)` 至 `(283, 50)` | `(-0.167812, 0.230681, -0.279430)` |
| 16 | `(278, 50)` 至 `(280, 50)` | `(-0.167812, 0.269282, -0.246101)` |

例如槽 17 的首序号是 `(70 × 123 + 17) × 3 = 25881`，用 512 除，商 50、余 281。将表中两个位置按原始权重求和，结果为 **`(-0.167812, 0.249116, -0.263512)`**。同一顶点在跑步首帧 64 的位置为 `(-0.167812, 0.202966, 0.290365)`。两次计算使用相同的一组 UV2、UV3，只换了取矩阵的帧号。

### 3. 用 Unity 原生蒙皮复核误差

怎样独立检查这个数？在 Unity 预览场景实例化**原始 FBX**，让 `Running_A` 采样到同一时刻，然后调用原生 `SkinnedMeshRenderer.BakeMesh`。该接口输出渲染器局部坐标，要换到模型根局部空间才能与纹理结果比较。下面用 `TransformPoint` 写出本次 UPilot 校验中相同的坐标变换。[Unity SkinnedMeshRenderer.BakeMesh](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/SkinnedMeshRenderer.BakeMesh.html)

```csharp
clip.SampleAnimation(instance, clip.length * 6f / 24f);
renderer.BakeMesh(cpuMesh);
Vector3 world = renderer.transform.TransformPoint(cpuMesh.vertices[156]);
Vector3 reference = instance.transform.InverseTransformPoint(world);
```

原网格 `Skeleton_Warrior_LegLeft` 和烘焙网格 `LOD0_7` 各有 898 个顶点。原生蒙皮给出 `(-0.1678120, 0.2491536, -0.2635610)`，与上述半精度纹理计算结果的三维距离约为 **0.0000612 个模型单位**。这是第 70 帧这一个顶点的误差，其他骨骼、尺度和帧可以用同样的方法检查。

## 伍、 1000 实例性能对比<a name="伍1000-实例性能对比"></a><a id="伍--1000-实例性能对比"></a>

### 1. Animator、SRP 与 Instancing<a id="1_4"></a>

共享纹理解决了动作数据复用。如何把角色提交给渲染管线，还取决于绘制路径。在 `GpuSkinPlayer.Submit` 中，**GPUSkin SRP** 给每个播放器的材质实例设置当前帧，再逐网格、逐子网格调用 `Graphics.DrawMesh`。SRP Batcher 可以降低兼容绘制之间的状态切换开销。**GPUSkin Instancing** 把网格、子网格、材质、图层、阴影设置等条件相容的提交分组，给每个实例上传自己的变换和帧参数。以下节选来自 `Runtime/Rendering/GpuSkinDraw.cs` 的 `Flush`。单批数组容量为 1023，场景的总 Draw Calls 还受网格、材质和实际渲染 Pass 影响。[GpuSkinDraw.cs](https://github.com/codingriver/gpuskin/blob/7c19914160b8175fc52a3102d1161ae0beb9de68/Runtime/Rendering/GpuSkinDraw.cs) · [Unity 绘制优化说明](https://docs.unity3d.com/2023.2/Documentation/Manual/optimizing-draw-calls.html) · [SRP Batcher 和 GPU Instancing](../shader/SRP-Batcher-and-GPU-Instancing.md)

```csharp
batch.properties.SetVectorArray(GpuSkinPlayer.FrameProperty, batch.frames);
Graphics.DrawMeshInstanced(key.mesh, key.sub, key.mat, batch.matrices, batch.count,
    batch.properties, key.shadow, true, key.layer);
```

### 2. 核对 1000 个实例的播放状态<a id="2_4"></a>

示例菜单 **Window → GPUSkin → 示例 → 性能对比（1000 实例）** 打开 40 列 × 25 行的固定阵列。进入 Play 后，在 `CrowdBenchmark` 上切换模式。三种模式使用同一动作和阵列位置，可以先看角色是否都在跑，再看 Profiler 记录的开销。

![GPUSkinTest 的 Game 视图。40 列、25 行骷髅正在使用 GPUSkin Instancing 播放 Running_A，阵列四边完整可见。](image/Unity-GPUSkin-bone-animation-texture/skel-1000-game-view.png)

2026-12-11 用 UPilot Flow 复验时，Animator 模式有 1000 个活动角色 Animator，两种 GPUSkin 模式各有 1000 个播放器。检查逐个核对了跑步状态或帧号，并在阵列的六个抽样位置比较两次渲染，三种模式都检测到姿势变化。上图取自 Instancing 的 Game 视图最终帧，裁去了上下纯色留白。

### 3. 比较 CPU 帧耗时和绘制调用<a id="3_2"></a>

![同一千人场景三种绘制方式的 CPU 整帧耗时，P50 和 P95 均以毫秒计。](image/Unity-GPUSkin-bone-animation-texture/skel-1000-frame-time.png)

表中 Animator 使用 Unity 的 SkinnedMeshRenderer，SRP 和 Instancing 使用 GPUSkin。两项 CPU 指标均为毫秒 / 帧。

| 指标 | Animator | SRP | Instancing |
| --- | ---: | ---: | ---: |
| CPU 整帧 P50 | 124.4 | 31.0 | 17.5 |
| CPU 整帧 P95 | 218.5 | 49.3 | 39.0 |
| Draw Calls 中位数 | 18,005 | 9,005 | 23 |
| SetPass 中位数 | 19 | 12 | 6 |

数据来自 2026-12-10 的 `GPUSkinTest`，场景对应 GPUSkin 提交 [`466e352`](https://github.com/codingriver/gpuskin/commit/466e35253417ab07923e49643424f9f67af117d9)。测试机为 Windows 10、i7-6700K、GTX 970、D3D11，使用 Unity 2022.3.62f3c1 **Editor PlayMode**、URP 14.0.12 High Fidelity，Game 视图 1080 × 1920，关闭 VSync，帧率上限为 -1。每种模式预热至少 5 秒，第一轮按表格顺序采集，第二轮反向。每轮跳过开头 10 个样本，取随后连续 300 帧。表中分位数用每种模式合并后的 600 帧计算，P95 表示 95% 的采样帧耗时在该值以内。[复现步骤与逐轮结果](https://github.com/codingriver/gpuskin/blob/7c19914160b8175fc52a3102d1161ae0beb9de68/Documentation~/Benchmarks/Skel-1000.md) · [1,800 帧原始数据 CSV](https://github.com/codingriver/gpuskin/blob/7c19914160b8175fc52a3102d1161ae0beb9de68/Documentation~/Benchmarks/skel-1000-frames.csv)

从 Animator 切到 GPUSkin SRP，同时更换了动画求值、蒙皮和绘制路径，两列之差包含多项成本。两条 GPUSkin 路径使用相同的骨骼纹理和着色器蒙皮算法，绘制提交从逐实例切换为分组实例化，Draw Calls 中位数从 9005 降到 23。图中测量的是 Unity Profiler 的 `CPU Total Frame Time`，其中包含等待。Instancing 两轮各自的 P95 为 23.8 和 62.1 ms，Editor 慢帧有明显波动。评估手机上的收益时，还需要在目标 Player 上分别采 CPU、GPU 时间。

Skel 模型和原始调色板来自 Kay Lousberg 的 *KayKit Character Pack: Skeletons*，采用 CC0。示例裁剪了动作集合，跑步动图中的火焰通过附加材质绘制。它和骨骼动画各自使用自己的纹理。GPUSkin 代码的许可说明见仓库 README。[KayKit Skeletons](https://kaylousberg.itch.io/kaykit-skeletons) · [CC0 许可](https://creativecommons.org/publicdomain/zero/1.0/) · [GPUSkin 素材与许可](https://github.com/codingriver/gpuskin#素材与许可)
