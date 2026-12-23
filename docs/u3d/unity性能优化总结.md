---
title: "unity性能优化总结"
date: "2022-04-29"
tags:
  - Unity
  - 性能优化
categories:
  - u3d
comments: true
tableOfContents:
  minHeadingLevel: 2
  maxHeadingLevel: 3
---
# unity性能优化总结

一次优化到底值不值得做，要看它能不能在目标设备上缩短帧时间、减少卡顿，或者降低内存峰值。比如合批之后 Draw Call 少了，如果最慢的还是全屏透明特效，帧率可能几乎没有变化。

正文以 **Unity 2022.3 LTS、URP 14 的 Android 和 iOS 项目**为主要背景，单独标注 Built-in 和 Unity 6 的相关差异。文中的 GC 截图来自 Unity 2021.2.16f1c1，资源规格和界面优化来自当时的手游项目。

[真机排查](#profiling-workflow) · [CPU](#cpu-hotspots) · [渲染与 GPU](#rendering) · [UGUI](#ugui-optimization) · [内存](#memory) · [资源加载](#asset-loading) · [移动端](#mobile) · [原始 GC 实验](#gc-experiments)

<a id="profiling-workflow"></a>
<a id="_1"></a>
<a id="基本优化"></a>

## 壹、 帧时间预算与 Profiler 排查

### 1. 先定场景和预算

目标 30、60、90、120 FPS 时，每帧分别约有 **33.33、16.67、11.11、8.33 ms**。CPU 和 GPU 通常会流水并行，主线程、渲染线程和 GPU 的耗时不能简单相加。看到等待事件时，先在 Timeline 上找等待对象，分清是在等工作线程、渲染提交、GPU，还是显示同步。

按玩家能感知的问题选测试场景。稳定战斗可以固定镜头、角色数量与技能时点。首次开界面要单独抓冷启动和再次打开。复测时固定机型、Unity 版本、图形 API、画质、分辨率、帧率目标和回放。记录帧时间中位数、P95、超出预算的长帧次数，以及相关线程或 GPU 的耗时。进入场景慢和跑久变慢分别记录加载时间、内存峰值和持续运行时的帧时间。

| 采样现象 | 优先做的验证 |
| --- | --- |
| 主线程在战斗时持续变长 | 展开脚本、动画、物理和 UI 标记，逐项停用可疑模块 |
| 渲染线程忙，绘制事件多 | 固定镜头，用 Frame Debugger 找断批和额外 Pass |
| 降低 Render Scale 后 GPU 时间明显下降 | 检查透明层、后处理、屏幕纹理和带宽开销 |
| 首次放技能或打开界面出现长帧 | 对比首次与再次执行，排查加载、实例化和 Shader 首次使用 |
| 间歇性长帧伴随分配 | 对齐 `GC.Alloc`、`GC.Collect` 和业务标记，找到触发路径 |
| 玩一段时间后掉帧或内存上涨 | 对比温度、频率、进程内存和同一场景的快照 |

<a id="unity_1"></a>
<a id="unity优化工具"></a>

### 2. 在真机上取证

用 Development Build 将 Unity Profiler 连到目标设备。先用 CPU Timeline 看主线程、渲染线程和工作线程，定位分配时再打开 `GC.Alloc` 调用栈。Hierarchy 默认展示选中线程，排查子线程时要切换线程或看 Timeline。Deep Profiling 会拉高采样成本，尽量只在需要追踪调用时开启。定位后再用接近发行版的构建复核帧时间和功耗。[真机采样](https://docs.unity3d.com/6000.0/Documentation/Manual/profiling-target-device.html) · [CPU Profiler](https://docs.unity3d.com/6000.0/Documentation/Manual/profiler-cpu-introduction.html) · [Android USB 连接旧版记录](UnityProfiler使用Android真机连接测试.md)

| 问题 | 工具 |
| --- | --- |
| 哪段代码、哪个线程导致长帧 | Unity Profiler、Profile Analyzer |
| 哪些资源占内存，谁持有引用 | Memory Profiler 快照，配合系统进程内存 |
| 多了哪些绘制、为什么断批 | Frame Debugger |
| 一帧里有哪些 GPU 资源和渲染目标 | RenderDoc 或 Xcode GPU Frame Capture，按平台和图形 API 选择 |
| 是否受系统调度、GPU 或温控影响 | Android Perfetto、Android GPU Inspector、Arm Performance Studio 或 iOS Instruments，按设备支持选择 |

每次确认一个瓶颈后只改一项，记录修改前后的样本和画面。Draw Call、顶点数、`GC.Alloc` 有助于追踪原因，按帧时间、卡顿和内存峰值验收结果。

<a id="cpu-hotspots"></a>
<a id="cpu"></a>
<a id="二cpu的方面的优化"></a>

## 贰、 CPU 热点与 Update 调度

<a id="_11"></a>
<a id="程序代码优化"></a>

### 1. 减少无效更新

优先处理 Timeline 中反复出现的脚本样本。大量单位可以按距离、可见性和战斗相关性分级更新，将低优先级任务错开到不同帧，停用空的 `Update`。旧项目在 Lua 与 C# 之间批量同步数据，适合用来检查跨层高频小调用。对象池适用于频繁创建和销毁的对象，归还时重置状态，并控制峰值容量和池中对象持有的资源。[xLua 性能测试](xlua性能测试.md)

缓存反复访问且生命周期稳定的组件，以及 Animator、Shader 的属性 ID。Unity 6 的 `Camera.main` 在带标签的对象缓存中取结果，频繁访问仍有少量开销。多相机或场景切换时，缓存需要随主相机更新。数组、列表和字典按访问模式选型。优先改善全量扫描、重复查询和临时分配，再考虑循环形式和三角函数等热点细节。[Camera.main](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/Camera-main.html)

### 2. 大批量计算与线程调度

先缩小工作量，例如用空间划分减少范围查询的候选对象。对于输入输出清晰、能并行处理的大批同类计算，再比较 Job System、Burst 和连续存储的数据布局。把任务调度、数据准备和 `JobHandle.Complete` 的等待也算进耗时。管理好 `NativeArray` 等容器的所有权，在依赖任务完成后释放。[Job System](https://docs.unity3d.com/2022.3/Documentation/Manual/JobSystem.html) · [Burst](https://docs.unity3d.com/Packages/com.unity.burst@1.8/manual/index.html)

<a id="_6"></a>
<a id="物理组件"></a>
<a id="_14"></a>
<a id="模型方面"></a>

### 3. 物理和动画

- 调整 Fixed Timestep 前先看物理耗时和每个渲染帧内的模拟次数。增大步长会降低模拟频率，也会改变碰撞精度、控制手感和插值效果。先简化碰撞体、收紧 Layer Collision Matrix 和查询的 LayerMask，再评估模拟频率。
- 旧项目用射线或几何计算处理部分投射物和点地面逻辑。只需要最近命中时用单命中查询。使用 `RaycastNonAlloc` 时复用缓冲区，并处理缓冲区填满的情况。需要大量独立射线时，可评估 `RaycastCommand`。切换实现后复测高速移动、漏判和碰撞反馈。
- 同一角色的多段动画可复用骨骼与 Avatar，导入后检查绑定和压缩误差。大量同屏角色优先检查 Animator 更新、蒙皮、阴影 Pass，以及离屏更新。远处角色可降更新频率、网格细节或骨骼影响数。GPU 蒙皮的收益取决于实例规模、额外纹理和 Shader 成本。[骨骼动画纹理与 GPU 蒙皮](Unity-GPUSkin-bone-animation-texture.md)

<a id="rendering"></a>
<a id="gpu"></a>
<a id="三gpu的优化"></a>

## 叁、 Draw Call 与 GPU 渲染

<a id="drawcall"></a>
<a id="drawcall如何优化"></a>

### 1. 先确定项目正在使用的绘制路径

Draw Calls 是绘制提交数。Batches 和 SetPass Calls 提供批次与渲染状态切换的线索。SRP Batcher 可以减少 CPU 准备渲染状态的工作，Draw Calls 可能保持原样。抓帧时看具体 Pass 和断批原因，同时记录渲染线程和 GPU 时间。[Draw Call 与合批优化原理](Unity-draw-call-batching.md)

| 方法 | 适合验证的场景 | 需要检查的代价 |
| --- | --- | --- |
| Static Batching | 静止网格，使用兼容材质 | 合批网格数据的内存和构建体积 |
| Dynamic Batching | 低端设备上可合批的小网格 | CPU 变换顶点的成本，以及最多 300 个顶点和 900 个顶点属性的限制 |
| GPU Instancing | 同网格、同材质的重复对象 | Shader 的实例属性、剔除和绘制路径 |
| SRP Batcher | URP 中使用兼容 Shader 变体的 Renderer | Shader 变体切换，使用 `MaterialPropertyBlock` 后会失去 SRP Batcher 兼容性 |

动态合批需要管线支持并启用相应设置。现代图形 API 上，CPU 处理顶点可能比提交 Draw Call 更贵。为同一材质的对象设置个体参数时，可验证实例化属性、顶点数据或多个材质的实际表现，避免无意中通过 `Renderer.material` 为每个 Renderer 克隆材质。[动态合批限制](https://docs.unity3d.com/6000.0/Documentation/Manual/dynamic-batching.html) · [MaterialPropertyBlock](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/MaterialPropertyBlock.html) · [世界地图合批实战](世界地图合批优化实战分享.md#hundred-vehicles)

Unity 6 的 URP 可以另外评估 GPU Resident Drawer 和 GPU 遮挡剔除。启用前按具体版本核对渲染路径、图形 API、设备和对象兼容性，启用后确认哪些对象实际走了这条路径。[GPU Resident Drawer](https://docs.unity3d.com/6000.0/Documentation/Manual/urp/gpu-resident-drawer.html)

<a id="_7"></a>
<a id="顶点优化减少顶点数量"></a>
<a id="overdrawoverdraw"></a>
<a id="片元优化减少片元数量减少overdrawoverdraw指的就是一个像素被绘制了多次透明物体"></a>

### 2. 减少实际提交的网格和像素

使用 LOD 降低远处网格和动画的成本。遮挡剔除适用于有遮挡关系的场景。手动合并网格会改变剔除粒度，广场上分散的小物件合成一个大网格后，可能在只露出一角时仍整批提交。按空间区域合并后用同一段镜头复测。

透明物体先看屏幕覆盖面积和重叠层数。全屏边框、烟雾和 UI 背景即使可见部分很小，仍可能覆盖大量像素。Alpha Blend 和 Alpha Clip 的取舍要同时看排序、阴影、深度写入和目标 GPU。Built-in 的默认不透明排序与透明排序不同，天空盒有专门的绘制顺序。URP 项目以实际抓帧的设置和结果为准。[Built-in 渲染顺序](https://docs.unity3d.com/6000.0/Documentation/Manual/built-in-rendering-order.html) · [全屏边框对照](#ui-overdraw)

<a id="_8"></a>
<a id="减少计算复杂度"></a>
<a id="_9"></a>
<a id="其他优化"></a>
<a id="_10"></a>
<a id="优化内存带宽"></a>

### 3. 控制光照、Pass 和带宽

- 从实时阴影距离、阴影灯数量和投射物体数开始检查。按场景试用 Lightmap、Light Probe、较简单的反射和更低成本的阴影。Built-in Forward 的附加逐像素光源可能产生额外 Pass。URP Forward、Forward+ 和 Deferred 的路径不同，按实际管线验证。
- 当 GPU 时间偏高时，先逐项关闭后处理、额外相机和 Renderer Feature，再检查 Render Scale、深度纹理、不透明纹理、HDR、MSAA 和临时 RenderTexture。反射相机可降低分辨率和更新频率，限制参与绘制的层。旧项目也用雾衔接较短的可见距离和阴影距离。
- 后处理模糊优先试降采样或分离卷积。只有可以插值且效果不变的计算才适合前移到顶点阶段。合并能共享 UV 和采样设置的纹理通道可减少取样。`half` 是否节省成本取决于目标 GPU，同时检查 UV、坐标和光照计算的精度。
- 管理 Shader 关键字和变体。裁剪后覆盖动态加载的材质和质量档位。若首次显示才发生长帧，复查 Shader 或图形管线首次使用、资源加载和实例化，按目标图形 API 对照预热前后。

<a id="ugui-optimization"></a>
<a id="ui"></a>
<a id="ui优化"></a>

## 肆、 UGUI 的重建、输入与绘制

### 1. 先查重建范围

拖动列表、颜色动画和频繁变化的文本都可能引起布局或图形更新。看 `Canvas.BuildBatch` 和布局相关样本，按共同更新的频率划分 Canvas。高频刷新区可以拆出，过多 Canvas 也会隔开可合批的元素。地图实战中，把 23 支部队各自的 HUD Canvas 改成按名称层和图标层组织，截图记录的批次从 **46 降到 13**。这个对照测的是 Batches。[地图 HUD 案例](世界地图合批优化实战分享.md#map-hud)

检查 LayoutGroup、ContentSizeFitter 和 ScrollRect 内的重建范围。长列表可回收屏外条目。仅需要视觉显示的 Graphic 关闭 Raycast Target，只给有交互的 Canvas 保留 GraphicRaycaster。TMP 要实测动态字体图集增长、Fallback 和首次生成成本，提前验证多语言字符覆盖。

### 2. 遮罩、血条和飘字

- 圆形头像可以用贴合形状的网格和装饰边框对照 Mask 方案。RectMask2D 使用矩形裁剪，也能剔除完全在裁剪区外的子元素。小地图改用 Shader 时，同时比较裁剪结果、批次、像素覆盖和 GPU 时间。[RectMask2D](https://docs.unity3d.com/Packages/com.unity.ugui@1.0/api/UnityEngine.UI.RectMask2D.html)
- 旧项目把部分血条动画交给 Shader。战斗飘字从逐条创建 Tween 改为集中更新坐标，减少动画初始化的分配。大量 HUD 可比较共享 Canvas、集中投影和世界空间绘制，记录文字清晰度、遮挡、CPU 更新与 GPU 成本。
- 原项目对部分短 UI 动画用脚本播放。选择 Animator、Tween 或脚本时，确认播完后是否还有更新，以及动画是否持续驱动属性。颜色动画若改为修改材质参数，要同时检查重建情况、材质实例和合批。
- UI 图集按共同显示与共同加载的界面组织。对称装饰可以用镜像网格复用一半或四分之一的图。[UGUI 镜像图片](UGUI优化-使用镜像图片.md)

<a id="ui-overdraw"></a>
<a id="overdraw"></a>
<a id="全屏透明边框的-overdraw-对照"></a>

### 3. 全屏透明边框的 Overdraw 对照

全屏边框只有四周可见，原网格却覆盖了屏幕中央。历史截图中，改用只覆盖四边的网格后，Overdraw 视图中的中央染色消失。

![优化前的 Overdraw 视图，矩形中央和边框区域都被标出](image/unity性能优化总结/edge-overdraw-before.png)

![优化后的 Overdraw 视图，只有边框四周被标出](image/unity性能优化总结/edge-overdraw-after.png)

这组图记录了覆盖区域的变化。遇到同类界面，可以固定分辨率和动画时点，对照边缘效果、透明覆盖面积和真机 GPU 时间。

<a id="memory"></a>
<a id="_2"></a>
<a id="一内存的优化"></a>

## 伍、 内存峰值与 GC

<a id="_4"></a>
<a id="托管堆优化"></a>

### 1. 先找到增长的内存

区分托管堆、引擎和插件的原生内存、图形资源，以及系统报告的进程内存。快照中已使用的内存、Unity 保留的内存和系统指标的统计口径不同。排查反复打开界面后内存上涨，可以对比进入前、关闭后以及多轮循环后的快照，追踪纹理和网格的持有者。切场景卡顿或被系统杀掉时还要抓加载过程中旧资源与新资源共存的峰值。

在稳定游戏循环中，优先减少高频、可避免的临时分配。增量 GC 可把部分回收工作摊到多帧，持续分配和长期持有的引用仍需处理。复用 List 或数组要关注容量，`List.Clear()` 保留容量，适合重复处理规模相近的数据。静态引用、事件订阅和池中的对象也会延长资源的存活时间。[托管内存优化](https://docs.unity3d.com/6000.0/Documentation/Manual/performance-garbage-collection-best-practices.html)

<a id="_5"></a>
<a id="本机堆的优化"></a>

### 2. 纹理的磁盘大小与运行时占用

PNG、TGA 等是源文件格式。运行时占用主要由平台导入设置、实际纹理格式、分辨率、Mipmap，以及是否保留 CPU 可读副本决定。Android 和 iOS 的格式选择要覆盖目标 GPU，特别是 ASTC 不支持时的回退。压缩格式各有尺寸约束，PVRTC 的尺寸限制不能推广到所有块压缩格式。法线、阴影遮罩和 UI 边缘需要按用途看压缩瑕疵。[各平台纹理格式](https://docs.unity3d.com/2022.3/Documentation/Manual/texture-compression-formats.html)

以 2048 × 2048 单张纹理为例，下表只算基础层的像素或压缩块数据。

| 格式 | 理论大小 |
| --- | ---: |
| RGBA32 | 16 MiB |
| ETC2 RGBA8 | 4 MiB |
| ASTC 4×4 | 4 MiB |
| ASTC 6×6 | 约 1.78 MiB |
| ASTC 8×8 | 1 MiB |

完整的二维 Mipmap 链通常多占约三分之一空间，远处物体可因此减少闪烁和取样带宽。稳定在接近原尺寸显示的屏幕 UI 可验证关闭 Mipmap 的效果。需要缩小显示的 UI、世界空间 UI 与场景纹理按实际用途检查。大型场景可评估纹理流送。有运行时读写需求的纹理或网格保留相应访问能力，其余资源检查是否可以关闭 Read/Write。

### 3. 网格、动画与音频

Mesh Compression 主要压缩磁盘中的网格数据，加载时有解压和精度成本。Vertex Compression 可减少适用顶点属性的内存和带宽。减少顶点处理量仍要看 LOD、剔除和网格本身。动画压缩和网格压缩都需要检查变形、轮廓和抖动。[Mesh Compression 与 Vertex Compression](https://docs.unity3d.com/2022.3/Documentation/Manual/mesh-compression.html)

长背景音乐可以先比较 Streaming，关注读取、解码和每路流的缓冲。高频短音效可比较 Decompress On Load，换取播放时较低的解码成本。Compressed In Memory 适合需要压缩常驻、又不宜为每段建立流的音频，具体要看同时播放数。用 Audio Profiler 对照音频内存、DSP CPU 和 Streaming CPU。原始 WAV 或 Ogg 的选择与导入后的运行时加载方式需要分别核对。[Audio Clip 导入设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-AudioClip.html)

<a id="asset-loading"></a>
<a id="_13"></a>
<a id="打包和资源加载"></a>

## 陆、 AssetBundle、加载与释放

### 1. 资源从什么时候加载，何时释放

Addressables 的加载和实例化句柄由调用方负责，按对应 API 配对释放。引用计数归零后，资源实际释放还受 Bundle 依赖和其他引用影响。切换场景或关闭界面时，先检查是否有对象池、静态缓存、订阅或其他活对象还在持有资源。用快照确认内存是否回落。`Resources.UnloadUnusedAssets` 可能产生长帧，有明确回收需求时安排在加载界面，再检查耗时和回落幅度。[Addressables 内存管理](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/MemoryManagement.html)

按共同加载和释放的生命周期划分 Bundle 与图集，检查共享依赖、重复资源和反复卸载再加载的情况。旧项目把升级建筑拆成可复用部件，也把数量多的同类配置按列或数组组织，在 Lua 中通过 metatable 保留按字段访问的方式。配置用二进制、文本还是 Unity 资产，分别比较包体、解析时间、临时内存和常驻内存。

### 2. 把加载过程拆开测量

LZ4 支持按块解压，适合需要快速读取局部内容的 Bundle。LZMA 通常能得到更小的下载体积，从 LZMA 压缩的 Bundle 读取资产前需要整包解压或转入缓存。用实际资源对照下载大小、缓存后的加载时间和解压峰值。原笔记里的压缩比例随资源而变。[AssetBundle 压缩格式](https://docs.unity3d.com/6000.0/Documentation/Manual/AssetBundles-Cache.html)

对首次开界面、释放技能、进入地图分别记录读取、资源反序列化、实例化、激活和首次渲染时点。异步加载后仍要检查主线程上的实例化、激活和图形资源上传。分帧实例化或少量预热可以缓解峰值，预热规模按启动时间和内存预算决定。

<a id="_3"></a>
<a id="优化程序代码的内存占用"></a>

### 3. 代码兼容性和裁剪

现代 Unity 的 API 兼容性级别选择 .NET Standard 2.1 或 .NET Framework，按依赖的 API 和插件兼容性决定。Managed Stripping Level 单独控制代码裁剪。提高裁剪级别后，在目标 Player 验证反射、序列化、热更新桥接和动态调用，必要时用 `[Preserve]` 或 `link.xml` 保留入口。[.NET API 兼容性](https://docs.unity3d.com/6000.0/Documentation/Manual/dotnet-profile-support.html) · [托管代码裁剪](https://docs.unity3d.com/6000.0/Documentation/Manual/managed-code-stripping.html)

<a id="mobile"></a>

## 柒、 移动端 FPS、画质和发热

### 1. 按刷新率设置帧率

Android 和 iOS 用 `Application.targetFrameRate` 选择目标帧率，`QualitySettings.vSyncCount` 在这些平台被忽略。目标值与设备当前刷新率的关系会影响实际帧率，例如 60 Hz 屏幕上指定 45 FPS 可能落到 30 FPS。桌面平台的同步设置不同，启用 VSync 时，优先按 `vSyncCount` 控制同步。低交互界面可用较低帧率，进入战斗或恢复操作后检查切换的稳定性和输入延迟。[targetFrameRate](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/Application-targetFrameRate.html)

### 2. 测持续性能与资源预算

GPU 受像素处理限制时，先对照 URP Render Scale、阴影与后处理档位，再决定是否动态调节。原项目曾试过把渲染分辨率降到约 85%。复测要观察细线、UI 文字和画面稳定性。固定场景跑到足以看到长期温控影响，比较刚进入与温度趋稳后的帧时间，观察频率和功耗变化。条件允许时在不同刷新率和不同 GPU 的目标机型上复验。

<a id="_12"></a>
<a id="资源规范"></a>

旧项目的资源预算可以作为首次排查的参考。最终档位应由目标机型的压力场景确定。

| 原项目记录 | 调整预算时量什么 |
| --- | --- |
| 角色高模约 6000 面、低模约 3000 面，主贴图 1024，低模贴图减半 | 屏幕尺寸、同屏角色数、LOD 切换和纹理清晰度 |
| 常用角色一个 SkinnedMeshRenderer，骨骼目标不超过 30 根，单网格材质预算为两个 | Animator、蒙皮、子网格 Pass 和剔除成本 |
| 同屏面数约 10 万至 30 万，粒子数目标少于 200 个 | GPU 顶点时间、粒子模拟、透明层和覆盖面积 |
| UI 背景曾使用 1024 规格，近距离反射贴图按较低分辨率配置 | 屏幕覆盖、动态缩放、反射更新频率和显存 |

<a id="gc-experiments"></a>
<a id="_15"></a>
<a id="具体性能优化"></a>

## 捌、 Unity API 与 C# 的 GC 实测

以下三张截图来自原文的 **Unity 2021.2.16f1c1** 测试。图中的字节数对应当时的调用与样本。复测请在目标 Player、实际脚本后端和编译设置下观察分配。

<a id="unity-api"></a>
<a id="默认新建对象操作的unity-api"></a>

### 1. 每帧读取数组的代价

![原版 Input.touches getter 为当前触点创建 Touch 数组](image/unity性能优化总结/2022-04-20-15-30-59.png)

![原版 Profiler 显示 Mesh 数组属性和 Input.touches 的 GC Alloc](image/unity性能优化总结/2022-04-20-15-53-22.png)

原截图中，`Mesh.get_vertices` 和 `Mesh.get_normals` 的采样行各显示 **320 B**，`Input.get_touches` 显示 **32 B**。这些数组属性在读取时会创建数组。旧输入系统可按 `Input.touchCount` 遍历并调用 `Input.GetTouch(i)`。需要多次读取网格数据时，可以用 `Mesh.GetVertices(List<Vector3>)`、`GetNormals(List<Vector3>)` 等重载，把数据写到复用的列表。若网格不变，也可在初始化时读取一次。

截图中的 `MeshFilter.get_mesh` 显示 **0 B GC Alloc**，读取 `mesh` 仍可能实例化原生网格。只读共享资源时先确认是否应访问 `sharedMesh`。同样，`Vector3.zero` 返回值类型，普通读取不会导致托管分配。把值传到 `object` 等边界时再检查装箱。[MeshFilter.mesh](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/MeshFilter-mesh.html)

<a id="params"></a>
<a id="方便可变参数params"></a>

### 2. 三种 params 调用的对照

原实验在同一帧用 Profiler 样本包住以下三种调用。把脚本挂到场景中的对象，再在 CPU Usage 模块查看这三个样本的 `GC.Alloc`。

```csharp
using UnityEngine;
using UnityEngine.Profiling;

public class GCTest : MonoBehaviour
{
    void Update()
    {
        Profiler.BeginSample("anyvalue=1");
        anyValue();
        Profiler.EndSample();

        Profiler.BeginSample("anyvalue=2");
        anyValue(1, 1, 2, 3, 4, 5);
        Profiler.EndSample();

        Profiler.BeginSample("anyvalue=3");
        anyValue1(1, 1, 2, 3, 4, 5);
        Profiler.EndSample();
    }

    void anyValue(params int[] arr) { }
    void anyValue1(int a, int b, int c, int d, int e, int f) { }
}
```

![原版 Profiler 中，传入六个可变参数的样本显示 56 B，空参数和固定参数样本没有分配](image/unity性能优化总结/2022-04-26-16-58-28.png)

| 调用 | 原截图 GC Alloc | 此次结果对应的机制 |
| --- | ---: | --- |
| `anyValue()` | 0 B | 截图显示调用了 `Array.Empty` |
| `anyValue(1, 1, 2, 3, 4, 5)` | 56 B | 调用点创建了非空 `int[]` |
| `anyValue1(1, 1, 2, 3, 4, 5)` | 0 B | 固定参数直接传入 |

对接受 `params int[]` 的方法传入已有数组，可以避免调用点再构造一个数组。日志接口若使用 `params object[]`，还要留意值类型参数的装箱。关闭输出时，可在调用前做日志级别判断，或用符合构建配置的 `[Conditional]` 包装方法，让关闭的调用省去参数求值。[Debug.LogFormat](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/Debug.LogFormat.html)

<a id="enumdictionary"></a>
<a id="enum枚举作为dictionary的键时产生装箱"></a>
<a id="_16"></a>
<a id="闭包和匿名方法"></a>
<a id="_17"></a>
<a id="集合和数组重用"></a>

### 3. 怎样复测装箱、闭包与集合

| 要验证的问题 | 对照方式 |
| --- | --- |
| struct 经接口调用是否装箱 | 对照把结构体赋给接口变量后调用，以及带 `where T : struct, IFoo` 约束的泛型调用，将转换放进采样范围 |
| enum 用作字典键是否装箱 | 预先填好字典，比较默认比较器与专用比较器的热查找，记录 Unity 版本和脚本后端 |
| foreach 是否产生分配 | 对照数组、具体 List、通过 `IEnumerable<T>` 访问同一 List 的路径，检查接口枚举是否装箱 |
| 匿名函数何时产生分配 | 对照每次创建捕获局部变量的委托、无捕获委托和复用已创建的委托，把创建和调用分别采样 |
| 集合复用能节省什么 | 对照每帧新建列表、预留容量后 Clear 再填充，并观察容量增长时的分配 |

测试前初始化容器、样本和必要的数据。给每组操作单独打标记，先预热，再重复采样。让结果被实际读取，避免空操作被优化掉。记录每组的 `GC.Alloc` 和 CPU 耗时。把这个方法用于原来准备验证的接口、枚举和闭包问题，可以分清首次初始化与每帧分配。

## 玖、 真机验收与 Profiler 检查清单

1. 用目标设备复现最卡的玩法、界面或加载操作，记录目标帧时间与画质设置。
2. 先在 Timeline 确认耗时归属。需要时再抓 Frame Debugger、GPU 帧或内存快照。
3. 固定回放，单项修改。保存帧时间、长帧、内存峰值和画面对照。
4. 在最低目标机型上跑一段持续场景，并复查输入、遮挡、文字清晰度和资源释放。

合批与 HUD 可以沿用世界地图实战的固定镜头和对照思路。GC 可以从原来的数组属性和 `params` 实验开始，把同一套采样方法移到项目的热点代码里。[世界地图实战复测](世界地图合批优化实战分享.md#batching-summary) · [原始 GC 实验](#gc-experiments)
