---
title: "Unity Draw Call 与合批优化原理"
date: "2025-10-13"
categories:
  - u3d
tags:
  - Unity
  - 性能优化
  - Draw Call
  - 合批优化
  - 渲染
comments: true
---

# Unity Draw Call 与合批优化原理

三个 Cube 排成一行，左边两个是蓝色，右边一个是橙色。现在有两种做法。可以复制一份蓝色材质，把副本调成橙色，也可以让三个 Cube 继续共用一份材质，单独给第三个传入颜色。

两张画面看起来一样。在下面的实验里，第一种做法提交了两次绘制，第二种做法只提交了一次。颜色到底放在哪里，为什么会影响绘制次数？

## 壹、 从三个 Cube 开始

### 1. 固定相机和渲染条件

用 Unity 2022.3 LTS 的 Built-in Render Pipeline 新建一个空场景。在支持 GPU Instancing 的平台上做实验，先把可能影响计数的因素排除掉。

1. 相机放在 `(0, 0, -10)`，旋转归零，Projection 选 Orthographic，Size 设为 3。背景选 Solid Color，Game 视图用 16∶9。
2. 新建一个 Cube，复制两次。三个物体依次命名为 A、B、C，X 坐标分别是 -2、0、2，Y 和 Z 都是 0。三者共用 Unity 内置的 Cube 网格，保持默认缩放。
3. 三个物体都取消 Static，Mesh Renderer 的 Cast Shadows 选 Off，关闭 Receive Shadows。在 Player Settings 的 Other Settings 中关闭 Dynamic Batching，避免它提前把小网格合并。
4. 新建 `ThreeCubes.shader`，填入下面的代码。创建一份材质，选择 `DrawCallLab/ThreeCubes`，将它拖到三个 Cube 上。先取消勾选材质的 **Enable GPU Instancing**。

这个 Shader 只画一个不透明的颜色 Pass。顶点程序负责取每个实例的变换和颜色，片元程序把颜色写到屏幕上。特意留一个普通的亮度参数 `_Brightness`，后面用它和实例颜色做对照。

```hlsl
Shader "DrawCallLab/ThreeCubes"
{
    Properties
    {
        _Tint ("Tint", Color) = (0.1, 0.45, 1, 1)
        _Brightness ("Brightness", Range(0, 1)) = 1
    }

    SubShader
    {
        Tags { "RenderType"="Opaque" "Queue"="Geometry" }
        Pass
        {
            CGPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile_instancing
            #include "UnityCG.cginc"

            struct Attributes
            {
                float4 vertex : POSITION;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 position : SV_POSITION;
                float4 color : COLOR0;
            };

            UNITY_INSTANCING_BUFFER_START(Props)
                UNITY_DEFINE_INSTANCED_PROP(float4, _Tint)
            UNITY_INSTANCING_BUFFER_END(Props)

            float _Brightness;

            Varyings Vert(Attributes input)
            {
                UNITY_SETUP_INSTANCE_ID(input);
                Varyings output;
                output.position = UnityObjectToClipPos(input.vertex);
                output.color = UNITY_ACCESS_INSTANCED_PROP(Props, _Tint);
                return output;
            }

            float4 Frag(Varyings input) : SV_Target
            {
                return float4(input.color.rgb * _Brightness, 1);
            }
            ENDCG
        }
    }
}
```

正对相机的三个 Cube 看起来像三个纯色方块。这里省去了光照，换材质时比较颜色会方便一些。

<a id="frame-events"></a>

### 2. 在 Frame Debugger 里数一遍

打开 **Window → Analysis → Frame Debugger**，点 **Enable**。展开目标相机，找到绘制不透明物体的那一段。选中一条绘制事件，在右侧确认 Mesh 是 Cube，Shader 是 `DrawCallLab/ThreeCubes`。

把事件滑块退到第一个方块出现之前，再逐步向前。关闭实例化时，预期每前进一步就多一个方块。记下涉及这三个物体的绘制事件数。相机清屏、其他相机、编辑器叠加图形都单独处理。

退出 Frame Debugger，勾选材质上的 **Enable GPU Instancing**，重新捕获一帧。找到实例化绘制事件，查看详情中的 Instances。三个方块同时出现，实例数为 3，意味着这一次绘制使用了三份实例数据。

### 3. 哪个条件改变了绘制次数

每次只改一个条件，重新捕获一帧。后两行的操作用[第四章的脚本](#instance-color)完成。

下面是用这份 Shader 在 Unity 2022.3.62f3c1 的 Windows Development Player 中测得的结果。使用 Direct3D 11 和 GTX 970，场景中只有一台相机，每帧手动渲染一次到 320 × 180 的 RenderTexture。关闭三个 Renderer 时，绘制计数为 0。每组运行 12 帧，读取 ProfilerRecorder 最后连续 3 帧的计数，三帧读数一致。

| 实验 | 三个 Cube 的设置 | Draw Calls | 实例化批次 |
|---|---|---:|---:|
| 1 | 共享材质，关闭实例化 | 3 | 0 |
| 2 | 共享材质，开启实例化 | 1 | 1 |
| 3 | C 改用橙色材质副本 | 2 | 2 |
| 4 | C 恢复共享材质，单独传入实例颜色 | 1 | 1 |
| 5 | 再给 C 覆盖普通亮度参数 | 2 | 2 |

这里读的是 `Draw Calls Count` 和 `Instanced Batches Count`。比较实验 3 和 4，只有 C 的颜色来源变了，三块颜色在两次渲染中逐一对应。再看实验 5，绘制从一次变成两次，Unity 仍将两批都计入实例化批次。要知道一批里究竟有几个对象，可以在 Frame Debugger 中展开这条事件查看 Instances。

如果实验 2 里三个方块还是逐个出现，先看 `SystemInfo.supportsInstancing`、材质的实例化开关，以及三个 Renderer 是否引用了同一个材质资源。再检查当前选中的 Pass 有没有编译实例化变体。[Unity 的 GPU Instancing 手册](https://docs.unity3d.com/2022.3/Documentation/Manual/GPUInstancing.html)

## 贰、 一次 Draw Call 经历了什么

### 1. CPU 与 GPU 怎样分工

在第一组实验里，Cube 的顶点坐标都存在同一份网格里。要把它们画到屏幕的左、中、右三个位置，还需要三份不同的变换矩阵。

CPU 侧先确定这台相机能看到哪些 Renderer，按照当前渲染阶段的要求排序，再准备网格、Shader、纹理和需要传给 Shader 的参数。渲染线程或图形后端将绘制命令交给图形 API。GPU 读取这些数据，执行顶点变换、光栅化、片元着色和深度测试等工作。

```mermaid
flowchart TD
    A["相机可见的 Renderer"] --> B["按渲染阶段筛选和排序"]
    B --> C["准备网格、Pass 和参数"]
    C --> D["绑定需要更新的状态"]
    D --> E["提交绘制命令"]
    E --> F["GPU 处理顶点与片元"]
```

这张图描述的是一次绘制依赖哪些工作。实际运行时，主线程、渲染线程和 GPU 可以并行处理不同阶段的任务。

### 2. 渲染状态与绘制指令

一条 Draw Call 指示图形 API 按当前绑定的状态绘制一段几何数据。以带索引的 Cube 为例，命令需要确定从索引缓冲区的哪里开始、读多少个索引、画多少个实例。当前的顶点缓冲区、Shader、纹理、混合方式和深度写入设置共同决定绘制结果。

普通绘制时，可以连续使用同一个 Pass，依次更新 A、B、C 的矩阵，再分别提交绘制。实例化绘制时，把三份矩阵放到 GPU 可以按实例编号读取的缓冲区里。对同一份网格发出一次实例化绘制，Shader 便能按编号取到对应的矩阵。

```mermaid
flowchart TD
    M["同一份 Cube 网格"] --> Plain["普通绘制"]
    M --> Instanced["实例化绘制"]
    Plain --> A["矩阵 A，画 A"]
    A --> B["矩阵 B，画 B"]
    B --> C["矩阵 C，画 C"]
    Instanced --> P["传入三份矩阵"]
    P --> Draw["一次画三个实例"]
```

### 3. 时间花在了哪里

即使两次绘制使用相同的 Shader，CPU 仍要组织参数、记录命令并完成必要的状态检查。如果中间还要换 Shader 变体、纹理或其他资源，准备工作会随之变化。大量小物体容易在这里花掉一段可观的 CPU 时间。

拿三个 Cube 来说，实例化减少了重复提交的次数。GPU 仍然要为三个位置分别执行顶点变换，三个方块覆盖的像素也一样多。把这个例子放大到几千个物体，才能更容易从 Profiler 里看出提交开销的差别。

### 4. Draw Call 越少越好吗

假设一条街的两端各有一排房子。原来相机只看得见街头，街尾的房子能被剔除。为了省绘制次数，把两排房子手动合成一个大网格，只要合并后的包围盒还在视野里，街尾那些三角形也会跟着提交。

这时批次可能下降，提交的顶点却增加了。要决定是否值得合并，可以固定一条从街头走向街尾的相机路径，同时比较渲染线程耗时、GPU 耗时和提交的几何量。

<a id="render-stats"></a>

## 叁、 看懂 Unity 的渲染统计数据

### 1. Draw Calls 与 Batches

打开 Game 视图的 **Stats**，再和 Profiler 的 Rendering 模块对照。Draw Calls 记录绘制调用，Batches 记录 Unity 在一帧中处理的绘制批次。Batch 指一批绘制工作，Batcher 指负责组织这些工作的机制。

在只有一个颜色 Pass 的实验中，三个物体的事件很容易数清楚。换到带实时阴影的场景，同一个 Renderer 还可能出现在阴影贴图、深度预处理和颜色绘制里。先圈定相机与 Pass，再用整帧数字检查其他部分是否也发生了变化。

### 2. SetPass Calls

SetPass Calls 统计 Unity 设置 Shader Pass 的次数。连续三次普通绘制可以沿用相同的 Pass。看到三条 Draw 事件时，SetPass 的计数可能只增加一次。切换材质时具体要重新设置哪些状态，还取决于 Shader、变体和后端。

### 3. Saved by Batching

如果原本要分别提交的三个对象能合成一批，这一组就节省了两次提交。Stats 的 Saved by Batching 汇总整帧内 Unity 统计到的合批节省量。它的单位是次数，节省了多少毫秒要看 Profiler。

### 4. Tris 与 Verts

Tris 和 Verts 分别反映提交的三角形和顶点数量。一个立方体只有八个几何角点，但相邻面的法线和 UV 常常不同。同一角点因此会对应多条顶点记录。判断动态合批是否适用时，还要看每个顶点携带了哪些属性。

### 5. 三个工具各看什么

| 要回答的问题 | 打开的工具 | 先看什么 |
|---|---|---|
| 加一个物体，整帧多了多少工作 | Game 视图 Statistics | Batches、SetPass、Tris、Verts 的增量 |
| 这几次绘制具体画了谁 | Frame Debugger | 相机、Pass、Mesh、实例数和事件顺序 |
| 优化后每帧节省了多少时间 | Profiler | CPU Timeline、Rendering 和平台支持的 GPU 数据 |

编辑器适合快速找出哪一步发生变化。需要决定是否上线某个优化时，在目标设备的 Player 上复测。[Rendering Statistics](https://docs.unity3d.com/2022.3/Documentation/Manual/RenderingStatistics.html) · [Frame Debugger](https://docs.unity3d.com/2022.3/Documentation/Manual/FrameDebugger.html)

## 肆、 为什么有些物体可以合批

### 1. 先看哪些数据可以共用

回到三个 Cube。相同的 Mesh 让它们能使用同一段顶点和索引数据，相同的材质让它们引用同一个 Shader、纹理和一组材质参数。不同的空间位置由实例变换表示。

GPU Instancing 要求同一组实例在这次绘制中使用相同的网格和子网格。若把 C 换成 Sphere，即使三者还共用同一份蓝色材质，C 也要另行绘制。换回 Cube 后再进行下一步。

### 2. 复制材质会发生什么

在 Project 中复制蓝色材质，把副本的 Tint 调成橙色，只给 C 使用。两份材质都开启 GPU Instancing。再看 Frame Debugger，A、B 可以共用一组实例数据，C 使用了另一个材质对象。即使把副本的颜色也调回蓝色，两份资源仍有各自的身份。

代码也可能引入这种差异。读取 `renderer.material` 时，如果材质由多个 Renderer 共享，Unity 会为当前 Renderer 创建一份独立实例。要检查资源引用，可以读取 `renderer.sharedMaterial`。直接修改共享材质的属性会影响所有使用者，编辑器中还可能修改材质资源。

```csharp
// 两个参数都来自场景中的 MeshRenderer，每个物体只有一个材质槽。
static bool CanShareMeshAndMaterial(MeshRenderer a, MeshRenderer b)
{
    return a.sharedMaterial == b.sharedMaterial
        && a.GetComponent<MeshFilter>().sharedMesh == b.GetComponent<MeshFilter>().sharedMesh;
}
```

这个检查只回答两个引用是否一致。下一步还要检查 Pass、实例化开关和属性块。[Renderer.material](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Renderer-material.html) · [Renderer.sharedMaterial](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Renderer-sharedMaterial.html)

<a id="instance-color"></a>

### 3. 只给第三个 Cube 改颜色

把 C 的材质槽重新指向 A、B 使用的蓝色材质。创建 `CubeTint.cs`，将下面的脚本挂到 C 上。这个实验里由它独占 C 的属性块。

```csharp
using UnityEngine;

[RequireComponent(typeof(MeshRenderer))]
public sealed class CubeTint : MonoBehaviour
{
    [SerializeField] private Color tint = new Color(1f, 0.35f, 0.05f, 1f);
    [SerializeField] private bool overrideBrightness;

    private static readonly int Tint = Shader.PropertyToID("_Tint");
    private static readonly int Brightness = Shader.PropertyToID("_Brightness");

    private void OnEnable()
    {
        var block = new MaterialPropertyBlock();
        block.SetColor(Tint, tint);
        if (overrideBrightness)
        {
            block.SetFloat(Brightness, 0.6f);
        }

        GetComponent<MeshRenderer>().SetPropertyBlock(block);
    }

    private void OnDisable()
    {
        GetComponent<MeshRenderer>().SetPropertyBlock(null);
    }
}
```

先让 **Override Brightness** 保持关闭，进入 Play 模式。看 C 是否变成橙色，接着检查三者能否继续共用一条实例化绘制命令。退出 Play 模式，勾选 **Override Brightness** 再运行一次。两次进入 Play 模式都会重新构造属性块，第二次多写了一个普通浮点属性。

### 4. 同一个 MaterialPropertyBlock，为什么结果不同

`MaterialPropertyBlock` 让 Renderer 覆盖材质中的部分取值。Unity 在调用 `SetPropertyBlock` 时复制传入的数据。循环处理许多 Renderer 时，可以复用同一个块，每次写入前调用 `Clear()`，或用 `GetPropertyBlock` 取得该对象已有的数据再修改。项目中如果有几个组件都要改同一个块，就要约定谁负责合并、更新和清理属性。

再看第一章的 Shader。`_Tint` 由 `UNITY_DEFINE_INSTANCED_PROP` 声明，A、B 使用材质默认值，C 从属性块取得橙色。顶点程序根据实例编号读取对应颜色。`_Brightness` 则是同一条绘制命令共享的普通参数。让 C 单独使用 0.6，就需要把它和使用 1.0 的物体分开处理。

在这组实验里，写入非实例化的亮度属性后，C 无法和 A、B 共用同一条实例化绘制命令。换到 Unity 2022.3 的 SRP Batcher 路径，使用属性块的对象会失去该路径的兼容性。排查时先确认对象实际使用的渲染方式。[实例化 Shader 的编写规则](https://docs.unity3d.com/2022.3/Documentation/Manual/gpu-instancing-shader.html)

<a id="transparent-order"></a>

### 5. 相同材质也可能被绘制顺序隔开

把想象中的方块换成三层半透明烟雾。远处和近处用材质 A，中间一层用材质 B。常见的 Alpha 混合依赖目标颜色，远处的烟要先画。排序后形成 `A → B → A`，把两个 A 提前画完可能改变重叠区域的颜色。

对许多不透明物体，深度测试和深度写入给了引擎更多排序空间。透明物体要考虑先后关系。检查粒子特效时，沿着实际绘制列表看两组粒子之间插入了什么，再回到 Inspector 检查材质队列、排序层、层内顺序和相机距离。

## 伍、 Unity 常见的五种合批与绘制优化技术

### 1. Static Batching

一条街上的路灯底座、围墙和路缘石都固定在场景里。可以给这些物体勾选 **Batching Static**，在 Player Settings 中开启 Static Batching。Unity 能预先把符合条件的几何数据变换到共同空间，放入共享的顶点和索引缓冲区，仍能对各个原始 Renderer 做可见性判断。

代价在内存。成百上千个物体复用同一套网格时，静态合批会为不同位置保存变换后的几何数据。要是路灯数量很多，先和 GPU Instancing 的内存占用做一次对比。[Static Batching](https://docs.unity3d.com/2022.3/Documentation/Manual/static-batching.html)

### 2. Dynamic Batching

动态合批可以在 CPU 上把小网格的顶点转换到共同空间，合并符合条件的绘制。网格顶点越多、需要的顶点属性越多，越容易超出限制。可以在 Built-in 管线的 Player Settings 开启它，在 URP 中查看管线资源的设置。Unity 2022.3 的 HDRP 不支持这项功能。

如果驱动提交一次绘制已经很便宜，CPU 变换顶点的时间就可能超过节省的提交时间。粒子系统等动态几何还有自己的缓冲区组织方式，看到 Frame Debugger 中的 `Draw Dynamic` 时，要继续数实际绘制事件。[Dynamic Batching](https://docs.unity3d.com/2022.3/Documentation/Manual/dynamic-batching.html)

### 3. GPU Instancing

三个 Cube 的实验适合扩展成一片重复的路灯或树木。重复网格只保留一份，每个实例提供矩阵、颜色等数据。选择支持实例化的 Shader，给材质开启实例化，再看 Frame Debugger 的 Instances。

一个模型有多个子网格、多个 Pass，或者可见实例超过单批容量时，都可能产生多次绘制。普通 MeshRenderer 的自动实例化还要求网格类型兼容。遇到骨骼动画角色，要另行考虑蒙皮数据和绘制方式。[Unity GPUSkin 的骨骼动画烘焙与播放原理](Unity-GPUSkin-bone-animation-texture.md)

### 4. SRP Batcher

如果一条街上有几十种外观不同的招牌，材质各不相同，却都使用同一 Shader 变体，SRP Batcher 可以让材质常量持续保存在 GPU 内存中，减少 CPU 反复准备渲染状态的工作。

以 URP 为例，检查管线资源中的 SRP Batcher 设置和 Shader 的兼容提示。材质属性要放入相应的 `UnityPerMaterial` 常量缓冲区，引擎的每对象数据按 `UnityPerDraw` 的布局提供。关键字变化引起的 Shader 变体切换也会打断连续处理。

同一批对象的 Draw Calls 可能依旧很多，CPU 渲染时间却缩短了。在 Unity 2022.3 的常规 Renderer 路径里，兼容 SRP Batcher 的对象优先使用这条路径。把第一章的实验移到 URP 时，还要换用适配 URP 的 Shader 并检查实际绘制路径。[SRP Batcher](https://docs.unity3d.com/2022.3/Documentation/Manual/SRPBatcher.html)

### 5. 手动合并 Mesh

一个由许多零件组成、始终一起出现的路牌，可以用 `Mesh.CombineMeshes` 合成一块。先把各个零件的顶点转换到目标物体的局部空间。若它们使用同一份材质，可以合并子网格。若仍需多个材质槽，就要保留对应的子网格和绘制。

合并后，Unity 以新 Renderer 的包围盒决定整体是否可见。按街区、房间等自然边界分块，通常比把整张地图合成一个网格更容易控制剔除粒度。[Mesh.CombineMeshes](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Mesh.CombineMeshes.html)

### 6. 如何选择合适的优化方案

| 观察到的场景 | 优先试验 | 复查的代价 |
|---|---|---|
| 固定位置的多种网格共享材质 | 静态合批 | 顶点和索引内存 |
| 少量顶点的小物体经常移动 | 支持该功能时试动态合批 | CPU 顶点变换 |
| 同一网格和材质大量重复 | GPU Instancing | 实例数据、可见性与批次容量 |
| SRP 下材质多、Shader 变体少 | SRP Batcher | 变体切换与属性块 |
| 固定零件总是一起出现 | 手动合并网格 | 可见范围与重建成本 |

同一个场景可以同时使用多种方式。判断某一组物体该走哪条路径时，先挑出消耗时间最多的一组，再在相同的镜头下做对照。

## 陆、 如何排查合批失败

### 1. 从 Profiler 定位瓶颈

在目标平台上录制一段稳定的相机运动，查看 CPU Usage 的 Timeline。主线程的剔除、排序，渲染线程的命令处理，以及等待 GPU 或垂直同步的时间要分开看。看到很长的等待段，先确认线程在等谁。GPU 忙于处理大量半透明像素时，单纯减少提交次数很难解决问题。

<a id="batch-cause"></a>

### 2. 从相邻两条绘制事件入手

在 Frame Debugger 里找到第一条预期可以合并却被单独绘制的事件，往前看一条。这两次绘制是否属于同一台相机、同一个阶段？如果中间已有其他对象插入，就沿事件列表回溯到这组对象第一次分开的位置。

如果详情里显示 **Batch cause**，记下提示并对照两边的参数。比如 `Objects have different MaterialPropertyBlock set.` 提示这两次提交的属性块有差异。接下来可以在工程里搜索 `SetPropertyBlock`，查看谁改动了目标 Renderer。

### 3. 一次改变一个条件

| 观察 | 可以做的对照 |
|---|---|
| 两个对象的材质名称相似 | 对比 `sharedMaterial` 引用，查找创建副本的代码 |
| 同一个模型出现好几次 | 按相机、子网格和 Pass 归类，找出阴影和深度绘制 |
| 相同 Shader 仍然拆开 | 核对关键字、实际变体、光照贴图和实例化属性 |
| 运行后才拆开 | 对照初始化前后，检查属性块、动态换材质和排序脚本 |

### 4. 透明物体需要多看一步

粒子系统里，同一个特效的烟和火可能各自有一个 Renderer。即使所有烟都用同一份材质，画面也可能要求烟和火交替出现。临时隐藏中间那组绘制，重新捕获同一时点，检查其余绘制能否连续。确认原因后恢复特效，再验证调整顺序是否改变遮挡关系。

```mermaid
flowchart TD
    A["在 Profiler 找到耗时的帧"] --> B{"CPU 提交开销突出吗"}
    B -->|是| C["在 Frame Debugger 找到拆开的相邻事件"]
    B -->|否| D["检查 GPU、剔除或其他耗时"]
    C --> E["核对材质、属性块与排序"]
    E --> F["只改一个条件并复查画面"]
    D --> G["沿同一路径重新采样"]
    F --> G
```

## 柒、 项目中的渲染优化策略

### 1. 共享材质与纹理图集

如果一排标牌只有图案不同，可以把纹理打进图集，让各个网格通过 UV 选取图案，复用同一份材质。留意 mipmap 边缘渗色、图集空白和加载粒度。只显示一块小标牌却要加载整张大图集，也会增加资源开销。

### 2. 控制 Shader 变体与多 Pass

先找出同屏使用最频繁的材质，比较它们启用的关键字。若两个材质只因一个从未使用的功能而落入不同变体，可以在保证画面一致的前提下统一配置。额外的描边、阴影或深度 Pass 都要单独核对，尤其要看远处物体是否还需要这些效果。

### 3. LOD 与可见性剔除

回到那条街。远处的路灯可以换成更简单的网格，甚至省掉灯罩上的独立材质槽。前者主要减少顶点，后者还有机会减少绘制。视锥剔除排除镜头外的物体，遮挡剔除则可以排除被建筑挡住的对象。手动分块时，让网格边界尽量配合这种可见性变化。

### 4. 验证实际性能收益

用相同设备、分辨率、画质和镜头路径，在资源预热后分别采样优化前后的多帧。记录 CPU 主线程、渲染线程与 GPU 的毫秒数，结合 Batches、SetPass、Tris 和内存对照。除了中位数，也看较慢的那些帧，尤其是刚进入密集区域时有没有明显尖峰。

最后再回到画面。半透明叠加是否正确？阴影有没有消失？剔除边界会不会突然弹出整片物体？这些都是判断方案能否采用的条件。

## 捌、 总结与延伸阅读

给第三个 Cube 换颜色，可以把差异放进一份新材质，也可以把它作为实例数据交给 Shader。理解这两种写法的区别后，再遇到同材质的物体被分开绘制，就可以沿着三个问题往下查。哪些数据可以共享？每个对象需要单独提供什么？渲染顺序允许它们排在一起吗？

世界地图里的车辆尾气正好碰到了后两个问题。百车案例从相邻粒子事件查起，分别验证了阴影脚本写入的属性和尾气的绘制顺序。[部队特效的 Draw Call 排查与优化](世界地图合批优化实战分享.md#troop-effects)

地图场景的精灵排序、HUD 的 Canvas 边界和简化模式也有单独的抓帧对照。[世界地图合批优化实战分享](世界地图合批优化实战分享.md)
