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
  maxHeadingLevel: 2
---

# Unity GPUSkin 的骨骼动画烘焙与播放原理

一个角色有几千个顶点。它从站立变成跑步时，动画纹理要为每个顶点存一个新位置吗？骨骼蒙皮利用了网格本身已有的信息。顶点在绑定姿势下的位置、影响它的骨骼及权重都可以复用。每帧变化的是骨骼姿势。把各帧的骨骼变换写进纹理，顶点着色器就能用同一份网格算出当前姿势。两个角色共享这份数据时，也可以各选各的帧。

下面以 Unity 2022.3、URP 14 和 GPUSkin 0.1.0 的实现为准。先推导一个顶点从绑定姿势到世界空间的计算，再对照 C# 写入与 HLSL 读取，最后用一组手算、一只跑步的 Skel 和 1000 个实例验证。源码文件名均相对于 GPUSkin 包根目录，节选对应提交 `7c19914`。

## 壹、骨骼蒙皮基础

### 1. 顶点保存哪些骨骼编号和权重<a id="_2"></a>

从原始 `SkinnedMeshRenderer` 取出 `sharedMesh`。它的 `vertices[v]` 是顶点 `v` 在网格局部空间的位置。`boneWeights[v]` 给出这个顶点受哪些骨骼影响、分别占多少权重。编号 `i` 配对引用 `renderer.bones[i]` 和 `mesh.bindposes[i]`。权重和为 1，所以一根骨骼可以完整驱动一个顶点，关节附近的顶点也可以在几根骨骼的结果之间平滑过渡。

同一个网格播放待机、跑步或攻击时，这些编号和权重都保持固定。GPUSkin 在编辑器中读取 `Mesh.boneWeights` 的四组编号和权重，重映射编号并归一化。这条导出和 Shader 路径每顶点使用四个槽。如果源文件给一个顶点分配了更多影响，应检查导入后关节处的变形。Unity 另有 `GetAllBoneWeights` 接口用于读取可变数量的影响。[Unity Mesh.boneWeights](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Mesh-boneWeights.html)

### 2. 关节和顶点分别用哪个矩阵<a id="_3"></a>

以下采用列向量，矩阵从右向左作用。在第 $f$ 帧，令 $W_i(f)$ 为骨骼 `i` 的 `localToWorldMatrix`，$R(f)$ 为模型根的 `localToWorldMatrix`。先用 $W_i$ 进入世界空间，再用 $R^{-1}$ 回到模型根局部空间，两步合起来就是 $A_i$。

$$
A_i(f)=R(f)^{-1}W_i(f)
$$

骨骼原点在自己的坐标系中是 $(0,0,0,1)$。把它乘以 $A_i$ 就得到关节在模型内的位置。如果要找骨骼末端的挂点，就代入末端在这根骨骼局部空间里的偏移，或使用末端子骨骼的原点。再左乘角色实例的世界矩阵即可得到世界坐标。包里的绑点轨迹正是逐帧保存 $A_i$。

网格顶点的输入空间不同。`bindposes[i]` 记为 $P_i$，它把**网格局部空间的绑定顶点**换算成**这根骨骼在绑定姿势下的局部坐标**。例如在绑定时刻，$P_i$ 等于骨骼的世界逆矩阵乘以网格对象当时的世界矩阵。把这一步接到 $A_i$ 前面，就得到写入动画纹理的蒙皮矩阵 $M_i$。[Unity Mesh.bindposes](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Mesh-bindposes.html)

$$
M_i(f)=A_i(f)P_i
$$

设顶点的齐次坐标为 $p=(x,y,z,1)^{T}$，四个骨骼编号为 $b_j$，对应权重为 $w_j$。每根骨骼先各自变换**同一个绑定顶点**，再对所得位置加权。$T$ 表示实际绘制的角色实例从模型到世界的变换。

$$
\begin{aligned}
p_{\rm model}(f)&=\sum_{j=0}^{3} w_j\,M_{b_j}(f)\,p \\
p_{\rm world}(f)&=T\,p_{\rm model}(f)
\end{aligned}
$$

烘焙时用 $R(f)^{-1}$ 消去采样对象在世界中的摆放，播放时用当前实例的 $T$ 把结果放回场景。因此同一张纹理可以同时驱动站在不同位置、朝向不同方向的角色。[从模型空间到屏幕空间的矩阵变换](unity矩阵变换从模型空间到屏幕空间的转换.md)

## 贰、编辑器烘焙：从 FBX 动画到骨骼纹理<a id="_4"></a>

`Editor/Baking/GpuSkinBaker.cs` 在预览场景里采样 FBX。`BakeSkeleton.BuildMesh` 先把各网格的骨骼映射到统一的槽位。这里以“骨骼 Transform、bind pose”这一对数据去重，所以两个子网格引用同名骨骼时，也要核对绑定矩阵。后文的 $B$ 一律指烘焙后的**骨骼槽数**。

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

### 1. 建立骨骼槽，把编号和权重写入网格

每个源网格都有自己的骨骼编号。导出时，烘焙器把同一骨骼和同一绑定矩阵映射到同一个全局槽。例如某网格的局部编号 5 若映射到槽 2，引用它的顶点就在 UV2 的对应分量写 2，UV3 的同一分量写归一化后的权重。这一步对该网格的所有动作都有效。

Unity 的 `mesh.uv2` 便捷属性返回 `Vector2[]`。UV **通道本身**可以用 `SetUVs(channel, List<Vector4>)` 写成四分量。这使普通 Mesh 的顶点着色器可以通过通用顶点输入取得四组索引与权重。下面这几行来自 `BakeSkeleton.BuildMesh`。原 FBX 保留蒙皮信息，烘焙出的那份网格随后清掉了原权重和绑定矩阵。[Unity Mesh.SetUVs](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Mesh.SetUVs.html)

```csharp
mesh.SetUVs(1, ids); mesh.SetUVs(2, weights);
if (smooth) WriteSmoothNormals(mesh);
mesh.boneWeights = Array.Empty<BoneWeight>();
mesh.bindposes = Array.Empty<Matrix4x4>();
```

### 2. 逐动作计算采样时刻和全局帧号<a id="_5"></a>

烘焙器用 `floor(clip.averageDuration × fps + 0.5)` 计算每段的采样帧数，至少取一帧。若一段有 $N$ 帧，它在 `clip.length × j / N` 时刻采样，$j$ 从 0 到 $N-1$。各动作的帧首尾相接，动作表保存各自的起点。`GpuSkinBaker.BakeFrames` 的内层循环节选如下。

```csharp
clip.SampleAnimation(root, clip.length * j / entry.frameCount);
var inverse = root.transform.worldToLocalMatrix;
skeleton.WriteFrame(texture, (entry.startFrame + j) * data.boneCount * 3, inverse);
```

假设教学动作有 0.5 秒，采样率为 4 FPS，且 C# 读到的 `averageDuration` 和 `length` 都是 0.5。烘焙器采两帧，动作内帧 $j=0,1$ 分别对应 0 秒和 0.25 秒。若这个动作从纹理第 0 帧开始，第 0.25 秒便是全局帧 $f=0+1=1$。下面跟踪这一帧的骨骼槽 2。帧号、槽号和 texel 序号都从 0 开始。

### 3. 计算这一帧、这根骨骼的蒙皮矩阵

取网格中的绑定顶点 $p=(2,0,0,1)^T$。关节在模型内的绑定位置为 $(1,0,0)$，绑定时各坐标轴方向一致，网格与模型根重合。当前帧骨骼绕自己的 Z 轴转了 $90^\circ$。烘焙时故意把整个模型摆在世界 X = 10，便于看清模型根的变换如何抵消。

#### 3.1 读取绑定矩阵 P，把顶点换到骨骼局部空间

绑定时网格原点的世界 X 是 10，骨骼原点的世界 X 是 11。用 $T_x(d)$ 表示沿 X 平移 $d$，源网格的 `bindposes` 已经保存 $P_2=T_x(-11)T_x(10)=T_x(-1)$。`BuildMesh` 建槽时保存这份矩阵，以后每个采样帧都读取同一个 `binds[i]`。

$$
P_2=
\begin{bmatrix}1&0&0&-1\\0&1&0&0\\0&0&1&0\\0&0&0&1\end{bmatrix}
$$

左乘绑定顶点得到 $P_2p=(1,0,0,1)^T$。结果的 $x=1$ 表示顶点位于关节沿局部 X 轴向外一个单位的位置。

#### 3.2 计算 A，把当前骨骼姿势换到模型根空间

`SampleAnimation` 把骨骼摆到当前帧。此时 `bones[i].localToWorldMatrix` 给出 $W_2$，关节的世界 X 仍为 11，但它的局部 X 轴已经指向世界 Y 轴。`root.transform.worldToLocalMatrix` 给出 $R^{-1}$，其中 X 平移为 $-10$。从左相乘可得

$$
W_2=
\begin{bmatrix}0&-1&0&11\\1&0&0&0\\0&0&1&0\\0&0&0&1\end{bmatrix}
$$

$$
A_2=T_x(-10)\,W_2=
\begin{bmatrix}0&-1&0&1\\1&0&0&0\\0&0&1&0\\0&0&0&1\end{bmatrix}.
$$

可用骨骼原点验算最后一列。$A_2(0,0,0,1)^T=(1,0,0,1)^T$，关节回到了模型内的 X = 1。若导出器配置了这根骨骼作绑点，此帧的绑点轨迹就保存这个 $A_2$。

#### 3.3 计算 M，把绑定顶点变到当前模型空间

`BakeSkeleton.WriteFrame` 执行 `inverse * bones[i].localToWorldMatrix * binds[i]`。代入前两步，就是把固定的 $P_2$ 乘在当前 $A_2$ 的右侧。将 $A_2$ 写成旋转 $Q$ 加平移 $t=(1,0,0)^T$，$P_2$ 的平移记作 $d=(-1,0,0)^T$，乘积的平移列便是 $Qd+t=(0,-1,0)^T+(1,0,0)^T=(1,-1,0)^T$。完整结果为

$$
M_2=A_2P_2=
\begin{bmatrix}0&-1&0&1\\1&0&0&-1\\0&0&1&0\\0&0&0&1\end{bmatrix}.
$$

把同一顶点沿两条路径算一遍：先乘 $P_2$ 得到的局部偏移 $(1,0,0)$，旋转后指向 $(0,1,0)$，加上关节位置得到 $(1,1,0)$。直接用 $M_2p$ 也得到 $(1,1,0,1)^T$。烘焙器对这一帧的每个槽各做一次矩阵乘法，所有引用槽 2 的顶点共用这个 $M_2$。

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

取 $f=1$、$B=22$、$b=2$、纹理宽度 256。前一帧占 $22\times3=66$ 个 texel，本帧的槽 0 和 1 再占 6 个，所以槽 2 从序号 72 开始。三行分别写在 $(72,0)$、$(73,0)$、$(74,0)$。运行时只要知道帧号和槽号，就能找到刚才的三个四元组。

### 5. 汇总供播放器使用的烘焙资产

| 数据 | 采集频率 | 烘焙结果和用途 |
| --- | --- | --- |
| 绑定顶点、法线、表面 UV、三角形与子网格 | 每份 Mesh 一次 | 继续作为绘制用网格。表面 UV 用于采样角色的颜色贴图。 |
| 骨骼编号、权重 | 每顶点一次 | UV2 → `TEXCOORD1`，UV3 → `TEXCOORD2`。两条通道都用 `SetUVs` 写入四分量。 |
| 骨骼和 bind pose | 每个骨骼槽一次 | 建立槽位映射，绑定矩阵参加每帧的 $M_i$ 计算。 |
| 所选动作、采样率和循环属性 | 每段动作一次 | `BakedClip` 记录名称、`startFrame`、`frameCount`、`loop`，资产记录 `fps`。 |
| 当前骨骼姿势、可选绑点姿势 | 每个采样帧 | 蒙皮矩阵写入纹理。配置过的绑点另外保存 $A_i$ 轨迹，供 CPU 查询。 |
| 源材质、表面贴图引用 | 每份配置一次 | 生成 GPUSkin 材质，绑定骨骼纹理和槽数。表面贴图仍由材质采样。 |

总采样帧数为 $F$ 时，需要 **$F\times B$ 个蒙皮矩阵**，有效区域占 $3FB$ 个 texel。增加同一骨架上的网格顶点会增加顶点数据和 Shader 工作量。提高采样率、增加动作或新增骨骼槽会增加纹理用量。当前烘焙器选择能容纳数据的二次幂矩形，创建线性、Point 过滤、Clamp、无 mipmap 的纹理。超过平台 `SystemInfo.maxTextureSize` 会报告所需容量。此时可降低采样率、删减片段，或把动作拆成多份独立烘焙资产。当前播放器按所绑定资产读取一张动画纹理。

## 叁、运行时播放：Shader 如何从纹理还原顶点<a id="_6"></a>

### 1. CPU 根据播放时间选帧

`BakedClip.FrameAt` 先计算 `floor(max(0, 播放秒数) × fps)`。循环动作对 `frameCount` 取余，非循环动作停在最后一个采样帧，再加 `startFrame`。`GpuSkinPlayer` 将得到的整数帧号写入 `_SkinFrames`。这条路径直接选择离散帧，低采样率会体现在动作的步进感上。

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

### 2. 组装共享数据与实例参数

| 播放时取什么 | 数据从哪里来 | 使用者 |
| --- | --- | --- |
| 绑定位置、法线、普通 UV、四个编号与四个权重 | 当前 LOD 的共享 Mesh | 顶点 Shader 的 `POSITION`、`NORMAL` 及 `TEXCOORD` 通道 |
| `_BoneTexture`、`_BoneCount`、纹理宽度 | 烘焙资产、材质与纹理尺寸参数 | 按绝对帧号和骨骼槽计算整数 texel 坐标 |
| 身体帧、上半身帧 | 每实例的动作、时间、播放速度和动作表 | `_SkinFrames.xy`。配置上半身 Mask 时，编号加 1000 标记使用上层帧，实际槽号对 1000 取余。 |
| 模型到世界的矩阵、可选外观参数 | 当前实例 | 顶点进入场景时使用实例变换，各实例也可单独指定着色参数。 |

### 3. 顶点着色器读三行，按权重累加

`Runtime/Shaders/Includes/Skin.hlsl` 用整数像素坐标和固定 LOD 0 取矩阵行。下面节选自 `ReadRow` 与 `SkinVertex`，保留了写入端同样的乘三、取余和整除。`v.positionOS.w` 为 1，因此每行的 A 通道自然加进平移量。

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

沿用第贰章的教学动作，播放到 0.25 秒时，CPU 选出全局帧 1。对于 UV2 指向槽 2 的那个分量，Shader 从序号 72 开始连续读三行。下面把这次读回的结果与另一根骨骼的影响合起来，算出可以和图中对照的顶点位置。

## 肆、手算一帧蒙皮：两根骨骼按 3∶1 混合<a id="_7"></a>

### 1. 分别计算两根骨骼驱动的顶点位置

模型、帧和顶点继续沿用第贰章的例子。顶点的 UV2 为 `(2, 3, 0, 0)`，UV3 为 `(0.75, 0.25, 0, 0)`。对槽 2，Shader 把读取的矩阵行分别与绑定顶点做点积。第二行的计算是 $1\times2+0\times0+0\times0-1\times1=1$，所以变形后的 $y=1$。

| 像素坐标 | RGBA 值 | 对顶点 $(2,0,0,1)$ 做点积 |
| --- | --- | ---: |
| `(72, 0)` | `(0, -1, 0, 1)` | 1 |
| `(73, 0)` | `(1, 0, 0, -1)` | 1 |
| `(74, 0)` | `(0, 0, 1, 0)` | 0 |

槽 3 在此例中保持绑定姿势，它的蒙皮矩阵为单位矩阵，变换同一个绑定顶点得到 $(2,0,0)$。两项都已处于模型根局部空间，可以混合。

### 2. 按权重混合，再乘实例的世界矩阵

$$
0.75(1,1,0)+0.25(2,0,0)=(1.25,0.75,0)
$$

![绑定姿势和当前姿势的平面图。骨骼 2 把顶点从 (2,0) 转到 (1,1)，与骨骼 3 的结果混合后落在 (1.25,0.75)。](image/Unity-GPUSkin-bone-animation-texture/bind-pose-blend.png)

若将播放实例摆在世界 X = 10，最终顶点为 $(11.25,0.75,0)$。同一时刻，槽 2 的关节在模型内仍为 $(1,0,0)$，放进世界后是 $(11,0,0)$。图中的混合点会随顶点权重变化，关节的位置只取决于骨骼姿势与实例变换。

## 伍、Skel 真实数据验算

### 1. 查看烘焙资产与七个动作的帧表

![两只 Skel 播放同一段 Running_A。左侧角色叠加火焰，右侧角色使用基础材质，可对照腿和手臂的摆动。](image/Unity-GPUSkin-bone-animation-texture/skel-running.gif)

`GPUSkinTest` 中的示例源文件是 `Packages/io.github.codingriver.gpuskin/Samples/Skel/Models/Skel.fbx`。在 **Window → GPUSkin → 示例 → 烘焙示例模型** 生成 `Assets/GPUSkinSamples/CrowdBenchmark/Generated/Skeleton_Warrior/Skeleton_Warrior.asset`。这份资产的 LOD0 有 9 个网格，采用 30 FPS、123 个骨骼槽。七个动作共用一张 512 × 256 的 RGBAHalf 纹理。

| 动作 | 起始帧 | 帧数 | 烘焙的循环标记 |
| --- | ---: | ---: | --- |
| `Idle` | 0 | 32 | 是 |
| `Walking_A` | 32 | 32 | 是 |
| `Running_A` | 64 | 24 | 是 |
| `1H_Melee_Attack_Chop` | 88 | 32 | 是 |
| `1H_Melee_Attack_Stab` | 120 | 48 | 是 |
| `Hit_A` | 168 | 20 | 否 |
| `Death_A` | 188 | 24 | 否 |

合计 212 帧，共 **26,076 个蒙皮矩阵**，有效数据占 $212\times123\times3=78\,228$ 个 texel。整张纹理实际分配 $512\times256\times8=1\,048\,576$ 字节，即 **1 MiB**，其中包含二次幂尺寸留下的空余空间。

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

## 陆、1000 实例性能对比

### 1. 三种模式如何提交绘制

共享纹理解决了动作数据复用。如何把角色提交给渲染管线，还取决于绘制路径。在 `GpuSkinPlayer.Submit` 中，**GPUSkin SRP** 给每个播放器的材质实例设置当前帧，再逐网格、逐子网格调用 `Graphics.DrawMesh`。SRP Batcher 可以降低兼容绘制之间的状态切换开销。**GPUSkin Instancing** 把网格、子网格、材质、图层、阴影设置等条件相容的提交分组，给每个实例上传自己的变换和帧参数。以下节选来自 `Runtime/Rendering/GpuSkinDraw.cs` 的 `Flush`。单批数组容量为 1023，场景的总 Draw Calls 还受网格、材质和实际渲染 Pass 影响。[SRP Batcher 和 GPU Instancing](../ANote/SRPBatcher和GPUInstance.md)

```csharp
batch.properties.SetVectorArray(GpuSkinPlayer.FrameProperty, batch.frames);
Graphics.DrawMeshInstanced(key.mesh, key.sub, key.mat, batch.matrices, batch.count,
    batch.properties, key.shadow, true, key.layer);
```

### 2. 在同一场景验证播放

示例菜单 **Window → GPUSkin → 示例 → 性能对比（1000 实例）** 打开 40 列 × 25 行的固定阵列。进入 Play 后，在 `CrowdBenchmark` 上切换模式。三种模式使用同一动作和阵列位置，可以先看角色是否都在跑，再看 Profiler 记录的开销。

![GPUSkinTest 的 Game 视图。40 列、25 行骷髅正在使用 GPUSkin Instancing 播放 Running_A，阵列四边完整可见。](image/Unity-GPUSkin-bone-animation-texture/skel-1000-game-view.png)

2026-12-11 用 UPilot Flow 复验时，Animator 模式有 1000 个活动角色 Animator，两种 GPUSkin 模式各有 1000 个播放器。检查逐个核对了跑步状态或帧号，并在阵列的六个抽样位置比较两次渲染，三种模式都检测到姿势变化。上图取自 Instancing 的 Game 视图最终帧，裁去了上下纯色留白。

### 3. 比较帧耗时和绘制调用

![同一千人场景三种绘制方式的 CPU 整帧耗时，P50 和 P95 均以毫秒计。](image/Unity-GPUSkin-bone-animation-texture/skel-1000-frame-time.png)

表中 Animator 使用 Unity 的 SkinnedMeshRenderer，SRP 和 Instancing 使用 GPUSkin。两项 CPU 指标均为毫秒 / 帧。

| 指标 | Animator | SRP | Instancing |
| --- | ---: | ---: | ---: |
| CPU 整帧 P50 | 124.4 | 31.0 | 17.5 |
| CPU 整帧 P95 | 218.5 | 49.3 | 39.0 |
| Draw Calls 中位数 | 18,005 | 9,005 | 23 |
| SetPass 中位数 | 19 | 12 | 6 |

数据来自 2026-12-10 的 `GPUSkinTest`，场景对应 GPUSkin 提交 `466e352`。测试机为 Windows 10、i7-6700K、GTX 970、D3D11，使用 Unity 2022.3.62f3c1 **Editor PlayMode**、URP 14.0.12 High Fidelity，Game 视图 1080 × 1920，关闭 VSync，帧率上限为 -1。每种模式预热至少 5 秒，第一轮按表格顺序采集，第二轮反向。每轮跳过开头 10 个样本，取随后连续 300 帧。表中分位数用每种模式合并后的 600 帧计算，P95 表示 95% 的采样帧耗时在该值以内。

从 Animator 切到 GPUSkin SRP，同时更换了动画求值、蒙皮和绘制路径，两列之差包含多项成本。两条 GPUSkin 路径使用相同的骨骼纹理和着色器蒙皮算法，绘制提交从逐实例切换为分组实例化，Draw Calls 中位数从 9005 降到 23。图中测量的是 Unity Profiler 的 `CPU Total Frame Time`，其中包含等待。Instancing 两轮各自的 P95 为 23.8 和 62.1 ms，Editor 慢帧有明显波动。评估手机上的收益时，还需要在目标 Player 上分别采 CPU、GPU 时间。

Skel 模型和原始调色板来自 Kay Lousberg 的 *KayKit Character Pack: Skeletons*，采用 CC0。示例裁剪了动作集合，跑步动图中的火焰通过附加材质绘制。它和骨骼动画各自使用自己的纹理。[KayKit Skeletons](https://kaylousberg.itch.io/kaykit-skeletons) · [CC0 许可](https://creativecommons.org/publicdomain/zero/1.0/)
