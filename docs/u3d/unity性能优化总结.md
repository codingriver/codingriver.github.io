---
title: "Unity 移动端性能优化总结——CPU、GPU、内存、资源与打包优化"
date: "2022-04-29"
tags:
  - Unity
  - 性能优化
  - iOS
  - Android
  - 纹理压缩
categories:
  - u3d
comments: true
tableOfContents:
  minHeadingLevel: 2
  maxHeadingLevel: 3
---
<a id="unity"></a>
<a id="unity性能优化总结"></a>
<a id="unity-ios-android"></a>
<a id="unity-移动端性能优化总结ios-和-android-的资源配置与真机排查"></a>

# Unity 移动端性能优化总结——CPU、GPU、内存、资源与打包优化

同一场战斗，进地图时卡一下，几百个单位同时找目标时掉帧，技能铺满屏幕时又掉帧。都叫“卡”，该从哪儿查起？

> **下载慢看包体，进地图慢看加载过程，切场景闪退看内存峰值，战斗掉帧看 CPU 和 GPU 各自在忙什么。** 每次只改一项，用同一台手机、同一段玩法复测。

本文以 **Unity 2022.3 LTS、URP 14 的 Forward 路径**为例，Addressables 按 1.21 说明。资源实验用 **2022.3.62f1** 分别构建 iOS 和 Android 的 AssetBundle。文中的文件大小来自实际构建，纹理和缓冲区的数据量按格式计算。帧时间、解码耗时和内存峰值要在目标手机上测。

<a id="recommendations"></a>

## 壹、 Unity 2022.3 移动端性能优化速查

[CPU](#cpu-settings) · [GPU](#gpu-settings) · [内存和 GC](#memory-settings) · [资源导入](#resource-settings) · [打包与裁剪](#build-settings) · [UI 和功耗](#mobile-settings)

已经遇到具体问题，可以直接[按现象查找](#problem-index)。下面按优化方向列出建议，点链接可以看具体做法和取舍。

<a id="cpu-settings"></a>

### 1. CPU，先看哪条线程忙

- [**脚本**](#cpu-hotspots)　降低远处单位的查询频率，把同一帧的工作错开。缓存常用组件，Lua 和 C# 之间批量传数据。筛选后仍有大量独立计算，再测 Job System 和 Burst。
- [**物理模拟**](#physics)　用 Layer Collision Matrix 排除无关碰撞，射线指定 LayerMask。先数一帧补做了几次物理模拟，再决定要不要改 Fixed Timestep。
- [**渲染线程**](#drawcall)　按清单检查材质、绘制顺序和额外 Pass。用 Frame Debugger 确认合批结果，再看渲染线程省了多少毫秒。

<a id="gpu-settings"></a>

### 2. GPU，先看画了多少东西

- [**网格**](#occlusion-culling)　远处用低 LOD，室内多房间试遮挡剔除。主相机和阴影贴图分别看，避免只省了颜色 Pass。
- [**像素**](#gpu-pixels)　固定镜头关掉一层大面积透明特效，或单独调低 Render Scale。前者有效就先减透明覆盖，后者有效再查全屏后处理和带宽。
- [**光照和 Shader**](#gpu-bandwidth)　先缩短实时阴影距离，核对 HDR、MSAA、深度纹理和不透明纹理的使用者。遮罩能共用采样条件时合并通道，颜色运算可对照 `half` 精度。

<a id="memory-settings"></a>

### 3. 内存和 GC，分开看峰值、常驻和分配

- [**切场景**](#memory-peak)　先释放旧场景独占资源，错开大文件解压和新场景实例化。用连续曲线找峰值。
- [**关界面**](#memory)　反复开关后回到相同状态，比对快照中的对象数量，沿引用找事件、对象池、图集和 Addressables 句柄。
- [**每帧分配**](#managed-gc)　打开 GC.Alloc 调用栈，优先去掉高频的临时数组、字符串和装箱。通常保留 **Use Incremental GC**，再看回收是否仍造成长帧。

<a id="resource-settings"></a>

### 4. 资源导入，按用途选配置

[模型和动画](#model-settings) · [音频和视频](#media-settings) · [纹理、界面和场景](#other-settings)

<a id="model-settings"></a>

| 模型动画 | 推荐设置与取舍 |
| --- | --- |
| [静态模型](#model-assets) | 只用来渲染时，关闭 **Read/Write Enabled**。没有动作和变形就关 **Import Animation** 和 **Import BlendShapes**。运行时需要读写顶点或合并网格时保留可读数据。 |
| [网格压缩](#model-assets) | 想减包体，**Mesh Compression** 从 Low 试起，再比较 Medium 的轮廓和 UV 接缝。想省顶点带宽，先将它设为 Off，再对符合条件的静态网格试 **Vertex Compression**。 |
| [远处角色](#animation-assets) | 用 **LOD Group** 切换低模。远景角色可将 Rig → **Skin Weights** 设为 Custom，把每个顶点的骨骼影响数上限从 4 降到 2，检查肩、肘和膝盖的变形。 |
| [动作导入](#animation-assets) | Animation 页签中，Generic、Humanoid 先试 **Optimal**，Legacy 先试 **Keyframe Reduction**。和未压缩动作对照，看脚底是否打滑、武器末端是否抖动。出现偏差时分别调小 Position Error 和 Rotation Error 复测。 |
| [Animator](#animation-assets) | 纯展示角色的 **Culling Mode** 可选 **Cull Completely**，关闭蒙皮网格的 **Update When Offscreen**。依赖根运动、动画事件或骨骼碰撞的角色先保留更新。开启 **Optimize Game Object** 时记得暴露武器挂点。 |

<a id="media-settings"></a>

| 音频视频 | 推荐设置与取舍 |
| --- | --- |
| [短音效](#audio-assets) | 频繁播放的点击声先用 **PCM + Decompress On Load**，开启 **Preload Audio Data**。脚步、撞击声数量多时试听 ADPCM，并限制同时播放的数量。 |
| [角色对白](#audio-assets) | 先试 **Vorbis + Compressed In Memory**。无需立体声时可开 **Force To Mono**。对照试听 48 kHz 和 24 kHz，注意齿音和高频细节是否有损失。 |
| [背景音乐](#audio-assets) | 长音乐先用 **Vorbis + Streaming**，需要左右声场时保留立体声。转场时让两首歌同时播放，检查 Streaming CPU 和缓冲占用。 |
| [过场视频](#video-assets) | 先试 **MP4、H.264、AAC**。源文件已经适配目标机就关 **Transcode**，需要分平台转码时再调 Dimensions 和 Bitrate Mode。按显示尺寸选分辨率，小窗口可先试 720p，同步调整输出纹理。 |
| [VideoPlayer](#video-assets) | 提前调用 **Prepare()**，收到 **prepareCompleted** 回调后再播放。跳过或退出时调用 **Stop()**，解除 UI 引用，释放自己创建的 RenderTexture。 |

<a id="other-settings"></a>

| 其他资源 | 推荐设置与取舍 |
| --- | --- |
| [Texture2D](#texture-test) | 设备支持 ASTC 时，普通颜色贴图先用 **6×6**，细线图标试 **4×4**，远景试 **8×8**。需要 ETC2 兼容资源时，无透明用 RGB，渐变透明用 RGBA8。 |
| [透明贴图](#split-alpha) | ETC2 RGBA8 和 ASTC 通常无需分离 Alpha。多张图能共用遮罩、遮罩能降分辨率或需独立精度时再考虑拆分。场景贴图通常开 **Mipmap**，固定像素大小的屏幕 UI 通常关。 |
| [图集字体](#ui-assets) | 常驻 HUD 与限时活动分开打图集，UGUI 图集关 **Allow Rotation**。固定文案用静态 TMP 字体图集，聊天和昵称用动态字体兜底。 |
| [场景特效](#scene-assets) | 静态房间的反射探针先选 **Baked**。小地图先试 512²，按需刷新。多人技能叠加时先减透明覆盖和层数，再限制粒子系统的 **Max Particles**。 |
| [资源加载](#loading-stages) | 经常局部读取的本地 Bundle 先用 **LZ4**。列表只加载首屏，点开详情再加载模型。退出时配对释放 Addressables 句柄，检查对象池还有没有持有引用。 |

<a id="build-settings"></a>

### 5. 打包与裁剪，先查包里有什么

- [**脚本后端**](#il2cpp-settings)　iOS 和 Android ARM64 选 IL2CPP，先用 **Faster runtime**。要减代码体积再试 **Faster (smaller) builds**，用同一架构对照。
- [**代码裁剪**](#code-stripping)　IL2CPP 的 **Managed Stripping Level** 先用 **Minimal**，通常开启 **Strip Engine Code**。提高裁剪等级前，先测反射、序列化和远程预制体。
- [**HybridCLR**](#hybridclr)　未来要用哪些引擎功能还不确定时，首包可先关闭 **Strip Engine Code** 做对照。按平台和主包版本归档裁剪后的 AOT DLL，发布热更新前用旧主包验证。
- [**Shader 变体**](#shader-stripping)　核对 Graphics 和各画质档引用的 URP Asset。确定所有档位都不用的功能，再统一关闭。远程材质、运行时切换的关键字要在发行包验证。
- [**发行包**](#release-symbols)　关闭 Development Build 和 Script Debugging，保留同一构建的原生符号。用[构建报告](#bundle-layout)查重复资源，分别记录安装和热更新的下载量。

<a id="mobile-settings"></a>

### 6. UI、帧率与功耗，连续跑一段再看

- [**UGUI**](#ugui-optimization)　把高频变化的计时器与静态背景分开，列表只保留可见项和少量缓冲。纯展示图关 Raycast Target，空心九宫格边框关 Fill Center。
- [**帧率**](#mobile)　按设备当前刷新率选目标 FPS。静止界面可降帧，恢复操作时检查输入延迟。战斗开场和持续运行后分别记帧时间，发热掉帧时再按瓶颈调整画质或逻辑频率。

<a id="problem-index"></a>

**按现象查找**

| 遇到的问题 | 先从这里查 |
| --- | --- |
| 战斗掉帧，分不清谁在等谁 | [Profiler 时间线](#profiling-workflow) · [绘制提交](#drawcall) · [像素覆盖](#gpu-pixels) |
| 滑列表卡，关界面后内存不降 | [Canvas 重建](#ugui-optimization) · [内存快照](#memory) · [句柄释放](#handle-release) |
| GC.Alloc 很多，换写法有没有用 | [原项目的 GC 实验](#gc-experiments) · [C# 旧经验对照](#csharp-tips) |
| 包很小，纹理加载后却很大 | [1024² 实测](#texture-test) · [CPU 解压](#texture-cpu) · [Alpha 分离](#split-alpha) |
| 同一张图，只有 Android 发糊 | [导入与 Mipmap](#texture-usage) · [格式分发](#android-tct) |
| 同屏角色掉帧、动作抖动 | [模型和 LOD](#model-assets) · [动画和蒙皮](#animation-assets) |
| 第一次播声音慢半拍、视频黑屏 | [音频](#audio-assets) · [视频](#video-assets) |
| 进地图慢、切场景闪退 | [加载过程](#loading-stages) · [峰值](#memory-peak) · [场景资源](#scene-assets) |
| 资源重复下载，或者发行包才报错 | [依赖](#bundle-layout) · [反射](#preserve-code) · [材质变粉](#shader-stripping) |
| 新主包能跑，旧主包热更新后报错 | [两种裁剪](#code-stripping) · [HybridCLR 兼容性检查](#hybridclr) |
| 运行一会儿才掉帧 | [持续性能](#sustained) · [真机验收](#device-checklist) |

<a id="profiling-workflow"></a>
<a id="_1"></a>
<a id="基本优化"></a>
<a id="壹-帧时间预算与-profiler-排查"></a>
<a id="肆-帧时间预算与-profiler-排查"></a>

## 贰、 帧时间预算与 Profiler 排查

### 1. 先定场景和预算

30、60、90、120 FPS 每帧分别约有 **33.33、16.67、11.11、8.33 ms**。想稳定在 60 FPS，平时 12 ms、每次放技能突然到 80 ms，玩家还是会觉得卡。

先固定机型、图形 API、画质、分辨率和帧率目标。同一场战斗按相同的时间放技能。记录帧时间中位数、P95、最慢几帧和超过预算的次数。P95 为 20 ms 表示约 95% 的帧在 20 ms 内完成，偶尔出现的 80 ms 仍要单独看。首次进入、缓存命中、连续运行一段时间要分开记。

CPU 和 GPU 通常流水并行。主线程 10 ms、渲染线程 6 ms、GPU 12 ms，不能相加得出这帧花了 28 ms。先在 Timeline 看线程何时工作、何时等待，再对齐 GPU 帧和显示同步。比如锁在 60 FPS 时，优化后画面依然是 60 FPS，主线程可能多出了几毫秒空闲。对比同一段脚本的耗时、等待时间和超预算帧数，才能看到差别。

<a id="unity_1"></a>
<a id="unity优化工具"></a>

### 2. 在真机上取证

用 Development Build 把 Unity Profiler 连到手机，先录一段能稳定复现的操作。选中一帧长帧，再选一帧相邻的正常帧，看哪段工作多出来了。

| 看到了什么 | 做一次对照 |
| --- | --- |
| 主线程的脚本、物理或动画占用高 | 暂停一组单位的逻辑，比较对应样本和帧时间 |
| 渲染线程忙，绘制事件很多 | Frame Debugger 看 Pass 和批次，再对比关闭阴影或一组 Renderer 的结果 |
| 等待呈现的时间长 | 对照渲染线程、GPU 和目标帧率，检查是否只是在等显示同步 |
| 降低 Render Scale 后明显变快 | 先查屏幕覆盖、透明层、后处理和读写带宽 |
| 第一次打开界面卡，再次正常 | 对齐加载、激活、字体生成和 Shader 首次使用的时点 |
| `GC.Alloc` 频繁出现 | 开分配调用栈找来源，再查回收是否真的落在长帧上 |

比如主线程上 `Gfx.WaitForPresentOnGfxThread` 很长，切到 Timeline 看同一时段的渲染线程。它若在忙着准备绘制命令，先查 CPU 提交开销。若大部分时间在 `Gfx.PresentFrame`，再结合 GPU 耗时和帧率限制，区分 GPU 工作没做完和等待显示同步。[Profiler 常见标记](https://docs.unity3d.com/2022.3/Documentation/Manual/profiler-markers.html)

查看 Hierarchy 时要注意当前选中的线程。追踪托管分配可先打开 GC.Alloc 调用栈，Deep Profiling 留给需要深入追踪的小范围复现。采样本身有开销，最后用接近发行版的构建复核。

Android 可以用 Perfetto 看线程调度，在支持的设备上用 Android GPU Inspector 等工具看 GPU。iOS 可以用 Instruments 看 CPU、内存，用 Xcode GPU Frame Capture 看 Metal 绘制与纹理。Frame Debugger 适合解释这一帧画了什么，GPU 花了多少时间还要看计时工具。

[真机采样](https://docs.unity3d.com/2022.3/Documentation/Manual/profiler-profiling-applications.html) · [CPU Profiler](https://docs.unity3d.com/2022.3/Documentation/Manual/ProfilerCPU.html) · [早期项目的 Android USB 连接记录](UnityProfiler使用Android真机连接测试.md)

<a id="cpu-hotspots"></a>
<a id="cpu"></a>
<a id="二cpu的方面的优化"></a>
<a id="贰-cpu-热点与-update-调度"></a>
<a id="陆-cpu-热点与-update-调度"></a>

## 叁、 CPU 热点、Update 调度与物理

<a id="_11"></a>
<a id="程序代码优化"></a>

### 1. 减少无效更新

假设有 600 个单位每帧找一次目标，在 60 FPS 下就是每秒 36,000 次。若其中 500 个远处单位只需要每秒检查 5 次，剩余 100 个保持原来的频率，就降到每秒 8,500 次。把低频任务错开，避免每隔一段时间又集中到同一帧。战斗判定、输入和画面表现分别决定更新频率。

具体怎么错开？假设按 60 FPS 做一次对照，把 500 个远处单位平均分成 12 组，每帧只检查一组。这样多数帧只多查 41 或 42 个单位。如果每隔 12 帧一起查 500 个，每秒总数相同，最慢那一帧却差很多。帧率会变，正式逻辑若要求每 0.2 秒检查一次，应按游戏时间调度，把首次检查的时间也错开。

- 先缩小范围查询的候选集合，再看热点里有没有反复查找组件、拼字符串、跨 Lua 和 C# 逐条同步。旧项目的处理方式是把一批数据集中传一次。[xLua 性能测试](xlua性能测试.md)
- 缓存生命周期明确的组件和 Shader 属性 ID。多相机或切场景时要更新缓存。Unity 2022.3 的 `Camera.main` 已使用带标签对象的缓存，不必按每次都遍历整个场景来估算。[Camera.main](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Camera-main.html)
- 对象池适合频繁创建和销毁的同类对象。归还时重置状态、停止动画和回调，按正常峰值确定容量，离开玩法时释放多余实例。

### 2. 大批量计算与线程调度

筛选后仍有大批独立计算，可以对照 Job System、Burst 和连续存储的数据布局。把准备输入、调度、`JobHandle.Complete` 的等待和回写都算上。刚调度就立即等待，主线程可并行做的工作很少。明确 NativeArray 的所有权，等依赖完成后再释放。[Job System](https://docs.unity3d.com/2022.3/Documentation/Manual/JobSystem.html) · [Burst](https://docs.unity3d.com/Packages/com.unity.burst@1.8/manual/index.html)

<a id="_6"></a>
<a id="物理组件"></a>
<a id="_14"></a>
<a id="模型方面"></a>
<a id="physics"></a>

### 3. 物理和动画

一帧突然变长，后面可能要在同一个渲染帧内补做多次固定步长模拟。先数 FixedUpdate 和物理模拟次数，再查碰撞体复杂度、Layer Collision Matrix 和查询的 LayerMask。增大 Fixed Timestep 会影响碰撞精度和手感，改完用快速移动的物体复测。

比如 Fixed Timestep 为 0.02 秒，物理每秒按 50 步推进。画面降到 25 FPS，平均每个渲染帧就要处理约两步。若长帧开始于加载，随后物理补算又把下一帧拖长，只看第二帧容易找错原因。先回到第一帧看是谁把时间花掉了。

只取最近命中可以用单命中射线。需要多结果时复用 `RaycastNonAlloc` 缓冲区，返回数量等于容量时有可能没装下全部命中，结果也不保证按距离排序。需要大量独立射线再评估 RaycastCommand。[固定步长](https://docs.unity3d.com/2022.3/Documentation/Manual/TimeFrameManagement.html) · [RaycastNonAlloc](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Physics.RaycastNonAlloc.html)

离屏角色也可能在更新 Animator、蒙皮和阴影。调整剔除或更新频率前，先确认根运动、动画事件和挂点是否参与游戏逻辑。

<a id="rendering"></a>
<a id="gpu"></a>
<a id="三gpu的优化"></a>
<a id="叁-draw-call-与-gpu-渲染"></a>
<a id="柒-draw-call-与-gpu-渲染"></a>

## 肆、 Draw Call 与 GPU 渲染

<a id="drawcall"></a>
<a id="drawcall如何优化"></a>
<a id="1_2"></a>
<a id="1-先确定项目正在使用的绘制路径"></a>

### 1. Draw Call 与合批优化清单

**材质与绘制顺序**

- 共用材质，检查 `Renderer.material` 有没有生成不必要的副本。
- 按显示和加载时机划分图集。
- 关闭多余的 Shader 关键字，减少同屏使用的变体。
- 检查 MaterialPropertyBlock、光照贴图和透明物体的排序是否打断合批。

**合批方案怎么选**

| 优化方案 | 适用场景 |
| --- | --- |
| Static Batching | 静止且共用材质的网格 |
| Dynamic Batching | 管线支持、符合顶点限制的小型移动网格 |
| GPU Instancing | 大量物体共用网格和材质，可减少绘制调用 |
| SRP Batcher | 大量兼容的 Renderer 使用同一 Shader 变体，降低 CPU 提交开销，Draw 数可能不变 |
| 手动合并 Mesh | 固定且总是一起出现的零件，按区域合并以保留剔除粒度 |

**少画几次**

- 减少多余的 SubMesh、材质槽和额外相机的重复绘制。
- 逐项检查阴影、深度和描边 Pass，关掉远景不需要的效果。
- 配合 LOD 和遮挡剔除，检查远处和被挡住的物体还画了几次。

**怎么验收**

- 在 Frame Debugger 里选同一相机、同一 Pass，对照相邻绘制事件和 [Batch cause](Unity-draw-call-batching.md#batch-cause)。
- 在同一台手机上固定镜头，对比 Draw Calls、Batches、SetPass Calls，再看主线程、渲染线程和 GPU 各用了多少毫秒。

[Unity Draw Call 与合批优化原理](Unity-draw-call-batching.md) · [世界地图合批优化实战分享](世界地图合批优化实战分享.md#hundred-vehicles)

<a id="_7"></a>
<a id="顶点优化减少顶点数量"></a>
<a id="overdrawoverdraw"></a>
<a id="片元优化减少片元数量减少overdrawoverdraw指的就是一个像素被绘制了多次透明物体"></a>
<a id="gpu-pixels"></a>

### 2. 减少实际提交的网格和像素

先固定镜头。把远处模型切到低 LOD，观察顶点处理和阴影耗时。手动合并网格会改变剔除粒度，把广场上的小物件全合起来，可能只露出一角就要画整片。可以按区域合并再比较。

如果关掉一层烟雾收益最大，先看它覆盖了多少屏幕，同一像素叠了多少层。透明混合通常要读取当前颜色再混合，透明度接近零的区域也可能执行片元着色。改成 Alpha Clip 又会改变边缘、排序和深度表现。[Unity 渲染顺序](../shader/Unity渲染顺序.md) · [全屏边框对照](#ui-overdraw)

<a id="_8"></a>
<a id="减少计算复杂度"></a>
<a id="_9"></a>
<a id="其他优化"></a>
<a id="_10"></a>
<a id="优化内存带宽"></a>
<a id="gpu-bandwidth"></a>

### 3. 控制光照、Pass 和带宽

- 先缩短实时阴影距离、减少投影物体和阴影灯，检查阴影贴图和级联。静态环境可对照 Lightmap 和 Light Probe，也要把新增的光照贴图算进内存和包体。
- 依次停用额外相机、Renderer Feature、后处理。核对是否真的需要深度纹理、不透明纹理、HDR 和 MSAA。反射相机可减少参与绘制的层、降低分辨率或更新频率。
- 一张 1920 × 1080 的 RGBA8 颜色缓冲，单采样、单层就约 7.91 MiB。降到一半宽高后约 1.98 MiB。全屏模糊可以先试降采样，再比较边缘和 GPU 时间。深度、多重采样、临时 RT 和多缓冲要另外核算。
- Shader 里适合低精度的颜色计算可以试 `half`，用目标 GPU 核对收益。大范围坐标和高分辨率 UV 要看精度误差。首次放技能卡顿时，把 Shader 或图形管线首次使用和预制体加载分开测，再决定要预热什么。

<a id="occlusion-culling"></a>

### 4. 隔着一堵墙，为什么还在画隔壁房间的家具

相机朝着墙，隔壁的桌椅也在视锥体内。视锥体剔除排除不了它们。即使深度测试挡住了桌椅的像素，CPU 也可能已经提交了绘制，GPU 也处理了顶点。房间多、走廊拐角多的地图，可以试试 Unity 内置的遮挡剔除（Occlusion Culling）。

1. **谁能挡住别人？** 给固定不动的大块实墙勾选 **Occluder Static**。会打开的门、可以拆掉的墙，别当成永久遮挡物烘焙进去。
2. **谁被挡住后可以不画？** 给固定的桌椅勾选 **Occludee Static**。移动角色可以通过 Renderer 上的 **Dynamic Occlusion** 被静态墙体遮挡。角色自身不能在这套系统里充当遮挡物。
3. 打开 **Window → Rendering → Occlusion Culling**，在 Bake 页签烘焙。选中相机，沿走廊走到门口，检查透过门窗本来能看到的物件有没有突然消失。

固定这段路线，分别开关相机的 **Occlusion Culling**。用 Frame Debugger 看主相机还画了哪些桌椅，再比较 CPU 剔除耗时和 GPU 帧时间。运行时查询可见性要花 CPU 时间，烘焙数据也要占内存。换到一眼能望到头的平原，能剔除的东西可能很少。

[遮挡剔除的开销](https://docs.unity3d.com/cn/2022.3/Manual/OcclusionCulling.html) · [烘焙与检查](https://docs.unity3d.com/cn/2022.3/Manual/occlusion-culling-getting-started.html) · [动态物体](https://docs.unity3d.com/cn/2022.3/Manual/occlusion-culling-dynamic-gameobjects.html)

<a id="shader-cost"></a>

### 5. Shader LOD、通道合并和 LUT 怎么用

**Shader LOD 会随镜头拉远自动降低吗？** 不会。比如自定义水面 Shader 写了两个 SubShader，前面是带折射的 LOD 300，后面是去掉折射的 LOD 100。两个都兼容当前管线和设备时，把这个 Shader 对象的 `maximumLOD` 设为 200，就会跳过第一套，选用第二套。

Unity 按顺序选第一个符合条件的 SubShader，所以 LOD 从高往低写。只有高档实现时，降低上限也不会自动生成简化版。`Shader.globalMaximumLOD` 会影响其他 Shader，切换画质后还要检查角色和特效。

再看水面这个例子。低档水面已经不采样场景颜色了，URP 仍可能在复制颜色缓冲。确认没有其他材质和渲染功能依赖这份数据后，再关掉低画质档的 **Opaque Texture**，用 Frame Debugger 核对复制操作是否消失。

**三张遮罩能不能只采一次？** 假设自定义 Shader 分别采样金属度、环境光遮蔽（AO）和粗糙度。三者共用 UV、分辨率和过滤方式时，可以分别放到一张图的 R、G、B 通道，关掉 **sRGB (Color Texture)**，采样一次取出三个值。若 AO 用的是第二套 UV，即使打进同一张图，也得按另一套坐标再采一次。合并后转动光源，检查压缩有没有让高光出现斑块。

**复杂计算可以提前算好吗？** 比如卡通光照用一条固定曲线把明暗映射到不同色阶。可以先把曲线存成一张 256 × 1 的查找表（LUT），用归一化到 0～1 的明暗值查表，Wrap Mode 选 Clamp。想保留硬边可以试 Point，想让色阶之间平滑过渡就试 Bilinear。存线性数值时关闭 sRGB。查表多了一次纹理采样，原来几条简单运算就能算完的效果，直接算可能更快。用同一镜头对照色阶边缘和 GPU 耗时。

[Shader LOD](https://docs.unity3d.com/cn/2022.3/Manual/SL-ShaderLOD.html) · [遮罩与查找表的线性采样](https://docs.unity3d.com/cn/2022.3/Manual/LinearRendering-LinearTextures.html)

<a id="memory"></a>
<a id="_2"></a>
<a id="一内存的优化"></a>
<a id="gc"></a>
<a id="伍-内存峰值与-gc"></a>

## 伍、 内存峰值、GC 与 C# 代码优化

<a id="_4"></a>
<a id="托管堆优化"></a>
<a id="1-先找到增长的内存"></a>
<a id="1_4"></a>

### 1. 用 Memory Profiler 找到增长的内存

拿打开背包举例。只截一张打开后的 Memory Profiler 快照，可以知道谁占得多，很难知道谁本该释放。

| 抓取时点 | 主要看什么 |
| --- | --- |
| A 进入主界面并稳定后 | 常驻纹理、字体、网格和对象池基线 |
| B 第一次打开背包 | 新增哪些图集页、预制体、材质和音频 |
| C 关闭背包，等待预期的释放完成 | 还有哪些对象活着，谁在引用它们 |
| D 重复开关十次，回到和 C 相同的状态 | 对象数量和使用量继续增长，还是趋于稳定 |

如果每次都多出一份材质，沿引用找创建者。如果只在第一次涨，之后保持稳定，看看是否是池或缓存。Unity 保留的内存、正在使用的内存、系统报告的进程占用口径不同。仅凭关闭后进程占用没有马上下降，不能判定泄漏。

<a id="memory-peak"></a>

### 2. 切场景时用 Profiler 抓内存峰值

假设大厅独占 300 MiB，战斗独占 450 MiB，切换时还有 80 MiB 临时解压数据。三者同时存在就有 **830 MiB**，还没算引擎和共用资源。只在战斗加载完成后抓快照，很容易漏掉这个峰值。

先看连续内存曲线，找到新旧资源重叠的时间段。试着先关旧界面、清理不再使用的池，释放旧场景独占的资源，再加载下一批。共享资源保留到新场景接手，避免刚释放又加载。需要 `Resources.UnloadUnusedAssets` 时放到可接受停顿的过渡阶段，比较回落幅度和耗时。

<a id="managed-gc"></a>

### 3. GC.Alloc 和 GC.Collect 分开看

`GC.Alloc` 记录托管分配，`GC.Collect` 等样本用来观察回收。纹理、网格和原生插件占用还要另查。比如一个界面每帧分配 2 KiB，60 FPS 持续一分钟，累计分配约 7 MiB。中间可能回收了很多次，所以这个数字不能当作一分钟后还占着的内存。

在 Player Settings → Other Settings → Configuration 中，**Use Incremental GC** 默认开启。它把部分回收工作分到多帧，通常能缓解单次停顿。频繁改写托管对象间的引用会带来额外的记录和重新扫描开销。用同一段玩法对照开关前后的长帧和 GC 总耗时，长期持有的对象还要沿引用查。[增量 GC](https://docs.unity3d.com/2022.3/Documentation/Manual/performance-incremental-garbage-collection.html)

稳定循环优先消掉高频临时分配。复用 List 时，`Clear()` 会保留容量。若只在一次大型战斗用过很大的列表，回到大厅后要考虑是否值得一直留着。静态引用、订阅没取消的事件和没有上限的池也要检查。[托管内存优化](https://docs.unity3d.com/2022.3/Documentation/Manual/performance-garbage-collection-best-practices.html) · [原项目的 GC 实验](#gc-experiments)

<a id="gc-experiments"></a>
<a id="_15"></a>
<a id="具体性能优化"></a>
<a id="捌-unity-api-与-c-的-gc-实测"></a>
<a id="unity-api-c-gc"></a>
<a id="拾-unity-api-与-c-的-gc-实测"></a>

**Unity API 与 C# 的 GC 实测**

下面按 Unity 2022.3 说明怎么复测。三张历史截图来自 **Unity 2021.2.16f1c1**，图中的字节数只对应当时的样本。比较 Android 和 iOS 时，在实际使用的脚本后端和目标 Player 上采样。

<a id="unity-api"></a>
<a id="默认新建对象操作的unity-api"></a>
<a id="1-每帧读取数组的代价"></a>
<a id="1_7"></a>
<a id="1-mesh"></a>
<a id="1-每帧读取-mesh-顶点数组的代价"></a>

### 4. 每帧读取 Mesh 顶点数组的代价

![原版 Input.touches getter 为当前触点创建 Touch 数组](image/unity性能优化总结/2022-04-20-15-30-59.png)

![原版 Profiler 显示 Mesh 数组属性和 Input.touches 的 GC Alloc](image/unity性能优化总结/2022-04-20-15-53-22.png)

原截图中，`Mesh.get_vertices` 和 `Mesh.get_normals` 的采样行各显示 **320 B**，`Input.get_touches` 显示 **32 B**。这些数组属性在读取时会创建数组。旧输入系统可按 `Input.touchCount` 遍历并调用 `Input.GetTouch(i)`。需要多次读取网格数据时，可以用 `Mesh.GetVertices(List<Vector3>)`、`GetNormals(List<Vector3>)` 等重载，把数据写到复用的列表。若网格不变，也可在初始化时读取一次。

截图中的 `MeshFilter.get_mesh` 显示 **0 B GC Alloc**，读取 `mesh` 仍可能实例化原生网格。只读共享资源时先确认是否应访问 `sharedMesh`。同样，`Vector3.zero` 返回值类型，普通读取不会导致托管分配。把值传到 `object` 等边界时再检查装箱。[MeshFilter.mesh](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/MeshFilter-mesh.html)

<a id="params"></a>
<a id="方便可变参数params"></a>
<a id="2-params"></a>
<a id="2-三种-params-调用的对照"></a>

### 5. 三种 params 调用的对照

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

| 调用 | 原截图 GC Alloc | 当时的调用方式 |
| --- | ---: | --- |
| `anyValue()` | 0 B | 截图显示调用了 `Array.Empty` |
| `anyValue(1, 1, 2, 3, 4, 5)` | 56 B | 调用点创建了非空 `int[]` |
| `anyValue1(1, 1, 2, 3, 4, 5)` | 0 B | 固定参数直接传入 |

在 2022.3.62f1 里重新编译上面这段代码，检查编辑器程序集的中间语言（IL），第一处调用使用了 `Array.Empty<int>()`，第二处能看到 `newarr System.Int32`，第三处直接传了 6 个整数。这里核对的是编译器生成的调用方式。IL2CPP 真机每次分配多少字节仍以 Profiler 为准。

对接受 `params int[]` 的方法传入已有数组，可以避免调用点再构造一个数组。日志接口若使用 `params object[]`，还要留意值类型参数的装箱。关闭输出时，可在调用前做日志级别判断，或用符合构建配置的 `[Conditional]` 包装方法，让关闭的调用省去参数求值。[Debug.LogFormat](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Debug.LogFormat.html)

<a id="enumdictionary"></a>
<a id="enum枚举作为dictionary的键时产生装箱"></a>
<a id="_16"></a>
<a id="闭包和匿名方法"></a>
<a id="_17"></a>
<a id="集合和数组重用"></a>
<a id="3-怎样复测装箱闭包与集合"></a>
<a id="3_3"></a>
<a id="3-c"></a>
<a id="3-怎样复测-c-装箱闭包与集合"></a>

### 6. 怎样复测 C# 装箱、闭包与集合

| 要验证的问题 | 对照方式 |
| --- | --- |
| struct 经接口调用是否装箱 | 对照把结构体赋给接口变量后调用，以及带 `where T : struct, IFoo` 约束的泛型调用，将转换放进采样范围 |
| enum 用作字典键是否装箱 | 预先填好字典，比较默认比较器与专用比较器的热查找，记录 Unity 版本和脚本后端 |
| foreach 是否产生分配 | 对照数组、具体 List、通过 `IEnumerable<T>` 访问同一 List 的路径，检查接口枚举是否装箱 |
| 匿名函数何时产生分配 | 对照每次创建捕获局部变量的委托、无捕获委托和复用已创建的委托，把创建和调用分别采样 |
| 集合复用能节省什么 | 对照每帧新建列表、预留容量后 Clear 再填充，并观察容量增长时的分配 |

测试前初始化容器、样本和必要的数据。给每组操作单独打标记，先预热，再重复采样。让结果被实际读取，避免空操作被优化掉。记录每组的 `GC.Alloc` 和 CPU 耗时，把首次初始化与每帧分配分开。

<a id="csharp-tips"></a>

### 7. 旧项目里的 C# 优化经验，哪些还适用

旧稿有一条“减少 Dictionary 冗余操作”。背包里根据物品 ID 查数量，先用 `ContainsKey` 判断，再用下标取值，查到时就要找两遍。如果找不到按 0 个处理，可以这样写。

```csharp
static int GetCount(Dictionary<int, int> counts, int itemId)
{
    return counts.TryGetValue(itemId, out int count) ? count : 0;
}
```

这里用的是 `System.Collections.Generic` 里的字典。两种写法的 GC.Alloc 都可能是 0 B，省下的是命中时第二次查找的 CPU 时间。复测时固定字典内容，分别用一批存在和不存在的 ID 查询，把返回值累加起来核对。

| 旧做法 | Unity 2022.3 里怎么处理 |
| --- | --- |
| 缓存组件 | 同一批角色每帧都要找自己的 Animator，可以在初始化时保存引用。偶尔查一次可选组件用 [TryGetComponent](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/GameObject.TryGetComponent.html)。手册特地提到的分配差异发生在编辑器里查不到组件时。 |
| 比较标签 | 判断玩家标签可以用 `CompareTag("Player")`。和读取 tag 后比较字符串的写法对照，在目标 Player 上查分配，别把旧版编辑器的字节数套到所有平台。[CompareTag](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Component.CompareTag.html) |
| 更新位置 | 同时设置世界坐标和旋转，直接用 [SetPositionAndRotation](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Transform.SetPositionAndRotation.html)。如果只改位置，就不用把旋转也读出来再写回去。 |
| 用 ID 传参 | 经常更新的动画参数用 Animator 的 [StringToHash](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Animator.StringToHash.html)，材质属性用 Shader 的 [PropertyToID](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Shader.PropertyToID.html)。初始化时算一次。Shader 属性 ID 跨进程可能不同，别写进存档或网络消息。 |
| SetActive | 列表滚动时，先看能否让可见的格子直接换数据。反复[开关整个节点](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/GameObject.SetActive.html)时，展开看子节点的 OnEnable、OnDisable 和布局更新各花了多少时间。 |
| 字符串拼接 | [循环拼接多段文字](https://docs.unity3d.com/2022.3/Documentation/Manual/performance-garbage-collection-best-practices.html)时可以复用 StringBuilder。最后调用 `ToString()` 生成非空字符串仍有分配。若内容没变，连拼接这一步也可以省掉。 |
| 除法换乘法 | 把 `a / 5f` 改成 `a * 0.2f`，浮点舍入结果可能不同。先确定这段计算在真机上占了多少时间，再用边界值复测。整数除法还涉及截断，不能照搬这个写法。 |
| 统一管理协程 | 先查有没有在 Update 里反复启动同一任务。每次调用迭代器方法都会创建保存执行状态的对象，换个管理器启动相同数量的协程，这部分分配依然存在。 |

**协程还有个容易看漏的地方。** 比如进地图时，先创建一批单位，`yield return null` 后再创建下一批。第一批耗时看启动协程的地方，后续恢复执行的耗时还要到 Profiler 的 `DelayedCallManager` 下面找。两批同步创建都在主线程，分帧后要一起比较最慢一帧和整张地图加载完成的时间。[协程的性能分析](https://docs.unity3d.com/2022.3/Documentation/Manual/Coroutines.html)

<a id="ugui-optimization"></a>
<a id="ui"></a>
<a id="ui优化"></a>
<a id="肆-ugui-的重建输入与绘制"></a>
<a id="捌-ugui-的重建输入与绘制"></a>

## 陆、 UGUI 的重建、输入与绘制

<a id="1_3"></a>
<a id="1-先查重建范围"></a>

### 1. 先查 Canvas 重建范围

一个倒计时每秒才变一次，先检查是不是每帧都在拼接和设置文本。缓存上次显示的秒数，相同时直接返回。再看它变化时，同一个 Canvas 中有多少内容跟着重建。

观察 `Canvas.BuildBatch` 和布局相关样本，按共同更新的频率划分 Canvas。高频刷新区可以拆出，过多 Canvas 也会隔开可合批的元素。地图实战中，把 23 支部队各自的 HUD Canvas 改成按名称层和图标层组织，截图记录的批次从 **46 降到 13**。这个对照测的是 Batches。[地图 HUD 案例](世界地图合批优化实战分享.md#map-hud)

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

用九宫格的 Image 时，可以先试关闭 Fill Center，前提是中间确实不用画。上面两张图只记录覆盖区域的变化。遇到同类界面，可以固定分辨率和动画时点，对照边缘效果、透明覆盖面积和真机 GPU 时间。

<a id="texture-platforms"></a>
<a id="_5"></a>
<a id="本机堆的优化"></a>
<a id="2-纹理的磁盘大小与运行时占用"></a>
<a id="2_4"></a>
<a id="壹-同一张纹理ios-和-android-怎么配"></a>

## 柒、 同一张纹理，iOS 和 Android 怎么配

一张 1024 × 1024 的贴图，用 ETC2 RGBA8 打成 LZ4 资源包，文件有 229.5 KiB。打开 Crunch 后只剩 27.8 KiB。下载量省了约 88%，为什么加载后这张纹理还是占 1 MiB？换成 ASTC 6×6，文件有 153.1 KiB，GPU 使用的纹理数据却只有 456.9 KiB。先把打包、加载和绘制分开看。

### 1. 选 ASTC 还是 ETC2

先看普通颜色贴图，包括带透明度的 UI。这里讨论的是常规动态范围（LDR）的图片。两端可以使用同一份源图，格式怎么选取决于最低支持的设备和资源怎么发给玩家。

| 发布方式 | 建议先这样配 | 为什么 |
| --- | --- | --- |
| iOS，最低支持 A8 或更新的芯片 | 普通彩色贴图先试 ASTC 6×6 | 从 A8 开始支持 ASTC LDR，UI 细线和脸部再与 4×4 对照 |
| iOS，老项目还要覆盖 A7 | 可用 ETC2，旧资源也可能使用 PVRTC | A7 支持 Metal 和 ETC2，但不支持 ASTC。先确认项目最低系统版本和实际支持的机型 |
| Android，目标设备都验证过支持 ASTC LDR | 可以和 iOS 共用 ASTC 规格 | 同一分辨率和块大小下，两端纹理数据量相同 |
| Android，只发一份 APK 或一套远端资源，需覆盖不支持 ASTC 的设备 | 以支持 ETC2 的设备为范围，无 Alpha 试 ETC2 RGB，有渐变透明试 ETC2 RGBA8 | ETC2 是 OpenGL ES 3.0 的标准能力，兼容范围较广 |
| Android，通过 Google Play 分发多种格式 | 通过支持纹理定向分发的构建流程准备 ETC2 和 ASTC 两套资源 | 只勾选 Build App Bundle 不会自动多出另一套纹理，详见[分发设置](#android-tct) |

Unity 2022.3 系列的最低系统要求随补丁版本有调整。例如从 2022.3.72f1 开始，iOS 最低系统版本提高到了 13。确定兼容范围时，把编辑器补丁、项目的最低系统版本、支持的设备和 GPU 能力一起核对。

**最容易算错的是回退。** 假如 Android 手机上不支持这张 ASTC LDR 纹理，Unity 可能在加载时把它解压成 RGBA32。1024² 的 ASTC 6×6 基础层原来约 456.9 KiB，展开后就是 4 MiB，还多了一次解压。自己下发资源时，先用 `SystemInfo.SupportsTextureFormat(TextureFormat.ASTC_6x6)` 判断，再选对应的资源目录。

高动态范围（HDR）的天空盒、反射探针要单独检查格式支持，能用 ASTC LDR 的设备未必能用 ASTC HDR。也不要把以前 PVRTC 的尺寸要求套到所有格式上。

[Unity 2022.3 系统要求](https://docs.unity3d.com/2022.3/Documentation/Manual/system-requirements.html) · [Apple GPU 能力表](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf) · [Unity 分平台选格式](https://docs.unity3d.com/2022.3/Documentation/Manual/class-TextureImporterOverride.html)

<a id="texture-test"></a>

### 2. 实测 PNG、纹理数据和资源包各占多少

用同一张 [1024 × 1024 的渐变图（PNG 原图）](image/unity性能优化总结/texture-comparison-1024.png) 做个实验。红色和 Alpha 从左往右递增，绿色从下往上递增，蓝色固定为 128。每 4 个像素增加一级，这张 PNG 只有 **21,880 字节**。

在 Texture Importer 里选 Default，Max Size 设为 1024，关闭 Mipmap 和 Read/Write。平台页签里逐个指定格式，压缩质量参数设为 50。每个 AssetBundle 只放一张图，外层统一用 LZ4。

**先看结果。** 假设设备原生支持对应的 GPU 格式。LZ4 一列是实际打出来的单个 Bundle 文件大小，GPU 一列是第 0 级的纹理数据量。两列单位都是 KiB，1,024 KiB = 1 MiB。CPU 一列表示解开 LZ4 后，是否还需要 CPU 再解一次纹理。

| 纹理格式 | LZ4 | GPU | CPU |
| --- | ---: | ---: | --- |
| ASTC 4×4 | 333.3 | 1,024 | 无需 |
| **ASTC 6×6** | **153.1** | **456.9** | **无需** |
| ASTC 8×8 | 81.4 | 256 | 无需 |
| ETC2 RGB | 143.0 | 512 | 无需 |
| ETC2 RGBA8 | 229.5 | 1,024 | 无需 |
| **ETC2 RGBA8 Crunch** | **27.8** | **1,024** | **需要** |
| PVRTC RGBA 4bpp | 260.3 | 512 | 无需 |
| PVRTC RGBA 2bpp | 175.5 | 256 | 无需 |
| RGBA32 | 518.6 | 4,096 | 无需 |

这次 9 种格式在两个构建目标下的 LZ4 文件大小一致。Unity 允许指定一种导入格式，并不代表所有手机都能直接采样。比如 Android 能打出 PVRTC 包，实际只有部分 GPU 支持。这里保留这两行，方便老项目迁移时对照。[导入格式检查 API](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/TextureImporter.IsPlatformTextureFormatValid.html) · [平台格式表](https://docs.unity3d.com/2022.3/Documentation/Manual/class-TextureImporterOverride.html)

对比时先看这三点。

- **ETC2 和 ETC2 Crunch。** 保留渐变透明时，应该拿 ETC2 RGBA8 和它的 Crunch 版本比。文件从 229.5 KiB 降到 27.8 KiB，加载后两者都是 1 MiB。ETC2 RGB 只有 512 KiB，但丢掉了这张图的透明度。
- **ASTC 和 PVRTC。** ASTC 6×6 比 PVRTC 4bpp 少用约 11% 的纹理空间。ASTC 8×8 和 PVRTC 2bpp 同为 256 KiB，画质还得看细线、渐变和透明边缘。Unity 2022.3 导入 PVRTC 要求正方形，长条 UI 换成 ASTC 时还可以省掉为凑正方形补的空白。
- **源文件和打包文件。** PNG 只有 21.4 KiB，换成 ASTC 6×6 打包却有 153.1 KiB。Unity 先把源图转换成指定的纹理格式，再打进 Bundle。PNG 文件的大小不能用来推算纹理占用。

**同一张图再换一次 Bundle 压缩方式。** 下表取 iOS 构建结果。单位为 KiB，文件大小包含 Bundle 文件头和序列化信息。关闭外层压缩后，里面的 ASTC、ETC2 和 Crunch 仍然保留。

| 纹理格式 | 外层不压缩 | LZ4 | LZMA |
| --- | ---: | ---: | ---: |
| ASTC 4×4 | 1,028.7 | 333.3 | 8.2 |
| ASTC 6×6 | 461.6 | 153.1 | 23.9 |
| ASTC 8×8 | 260.7 | 81.4 | 24.9 |
| ETC2 RGB | 516.7 | 143.0 | 47.8 |
| ETC2 RGBA8 | 1,028.7 | 229.5 | 54.0 |
| ETC2 RGBA8 Crunch | 41.1 | 27.8 | 22.3 |
| PVRTC RGBA 4bpp | 516.7 | 260.3 | 132.3 |
| PVRTC RGBA 2bpp | 260.7 | 175.5 | 95.7 |
| RGBA32 | 4,100.7 | 518.6 | 56.3 |

这张图沿水平和垂直方向每 4 个像素才变一次颜色，刚好对齐 ASTC 4×4 的块边界。看 LZMA 这一列，ASTC 4×4 的文件甚至比 8×8 小，加载后却占了 4 倍的纹理空间。**纹理尺寸和格式确定后可以算出块数据量，文件压缩率要拿实际素材打包测。** 表中数据不含 manifest，也没有计算 APK、IPA 或商店分发时的外层压缩。

复测时用 `BuildPipeline.BuildAssetBundles`，三列依次使用 `UncompressedAssetBundle`、`ChunkBasedCompression` 和 `None`。这里的 `None` 表示没有指定额外选项，默认使用 LZMA。[AssetBundle 压缩格式](https://docs.unity3d.com/2022.3/Documentation/Manual/AssetBundles-Cache.html)

<a id="texture-cpu"></a>

### 3. 加载时 CPU 要先解压，才能交给 GPU 吗

把刚才的 LZ4 文件拿出来，按加载顺序看一次。下面只列纹理数据，省略 Bundle 文件头等开销。

| 格式 | CPU 解开 Bundle 后 | 交给 GPU 的数据 |
| --- | --- | --- |
| ASTC 6×6 | 456.9 KiB 的 ASTC 块 | 直接使用这 456.9 KiB |
| ETC2 RGBA8 | 1 MiB 的 ETC2 块 | 直接使用这 1 MiB |
| ETC2 RGBA8 Crunch | 约 36.4 KiB 的 Crunch 数据 | CPU 再解成 1 MiB 的 ETC2 块 |

**第一步，读资源包。** LZ4 可以按块解压，按需读取相应的数据块。LZMA 需要先整包解压，下载时也可能已经转换成缓存格式。即使纹理用 ASTC，读取压缩包仍然可能消耗 CPU 时间。

**第二步，准备纹理。** 设备原生支持 ASTC、ETC2 或 PVRTC 时，压缩块可以直接交给 GPU。表里的 ETC2 Crunch（`ETC2_RGBA8Crunched`）要在这一步由 CPU 还原为 ETC2 RGBA8。本例还原到 1 MiB 就够了，无需继续展开成 4 MiB 的 RGBA32。即使 Bundle 外层不压缩，这一步仍然要做。Unity 的 Crunch 只适用于部分 DXT、ETC 系列格式，不能叠加到 ASTC 或 PVRTC 上。

**第三步，GPU 采样。** 绘制时由纹理采样硬件按需解码压缩块。CPU 不需要每帧重新解压整张图。若设备不支持目标格式，Unity 可能在加载时回退到未压缩格式，内存和加载开销都要重新评估。[ETC2 Crunch 的加载转换](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/TextureFormat.ETC2_RGBA8Crunched.html) · [Android 格式回退](https://docs.unity3d.com/2022.3/Documentation/Manual/android-build-settings.html)

**那么手机进程的内存会增加多少？** 拿 ASTC 6×6 来说，上表的 456.9 KiB 只算一份基础层。还有三笔开销要分开看。

- **Mipmap。** 打开后从 1024² 一直到 1×1 一共 11 级，全部驻留时为 611.6 KiB。ETC2 RGBA8 和它的 Crunch 版本完整链都约为 1.33 MiB。
- **CPU 可读副本。** 普通 ASTC 6×6 贴图如果打开 Read/Write，并且保留与 GPU 相同的基础层，CPU 侧还要约 456.9 KiB。只用来渲染的贴图可以关掉。
- **临时内存。** 读包缓冲、Crunch 解压结果和上传用的临时数据可能同时存在。这些数据的生命周期不同，不能把文件大小、临时缓冲和 GPU 纹理数据量直接加起来当成进程占用。用真机的连续内存曲线看加载峰值，再用[快照对照](#memory)看加载稳定后留下了什么。

<a id="3-astc-4466-88"></a>
<a id="3-astc-里的-4466-和-88-是什么意思"></a>

### 4. ASTC 里的 4×4、6×6 和 8×8 是什么意思

ASTC 每块固定占 **16 字节**。4×4 用这 16 字节描述 16 个像素，8×8 则要描述 64 个。块越大，数据量越小，细节越容易损失。三种块大小都属于 ASTC LDR 的标准规格，选择 8×8 不会让不支持 ASTC 的设备变得兼容。

| 格式 | 每行块数 | 1024 × 1024 基础层 |
| --- | ---: | ---: |
| ASTC 4×4 | 256 | 256 × 256 × 16 = 1,048,576 B |
| ASTC 6×6 | 171 | 171 × 171 × 16 = 467,856 B |
| ASTC 8×8 | 128 | 128 × 128 × 16 = 262,144 B |

1024 除以 6 有余数，最后不足一块的地方也得算一块，所以每行是 171 块。算 Mipmap 时要对每一级分别向上取整再求和。块的大小确定后，去掉 Alpha 或把编码质量从 Normal 改成 Best，都不会改变每块的字节数。

**怎样核对上面的数字？** 打包实验完成后，我临时打开 Read/Write，分别关闭和开启 Mipmap，重新导入。在编辑器脚本里拿到 `Texture2D` 后，把原始数据长度和第 0 级的数据长度分开打印。

```csharp
static void PrintTexture(UnityEngine.Texture2D tex)
{
    if (!tex.isReadable) return;
    int first = tex.GetPixelData<byte>(0).Length;
    int raw = tex.GetRawTextureData<byte>().Length;
    UnityEngine.Debug.Log($"{tex.name} {tex.width}x{tex.height} {tex.format} " +
                          $"mips={tex.mipmapCount}, level0={first} B, raw={raw} B");
}
```

这次不开 Mipmap，ASTC 6×6 两个值都是 467,856 B。ETC2 Crunch 的 `raw` 只有 37,224 B，而 `level0` 是 1,048,576 B。前者读到的是 CPU 侧保存的 Crunch 数据。**不能把 `GetRawTextureData` 的长度一律当成 GPU 内存占用。** 上面的 GPU 数字按格式和尺寸计算，没有计入驱动对齐等开销。[GetPixelData](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Texture2D.GetPixelData.html) · [GetRawTextureData](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Texture2D.GetRawTextureData.html) · [GPU 纹理格式表](https://docs.unity3d.com/2022.3/Documentation/Manual/class-TextureImporterOverride.html)

<a id="texture-usage"></a>
<a id="4-ui"></a>
<a id="4-角色场景和-ui-分别怎么调"></a>

### 5. 角色、场景和 UI 分别怎么调

| 用途 | 起步配置 | 放到实际画面里看什么 |
| --- | --- | --- |
| 角色脸部、带细线的图标 | ASTC 4×4 或 5×5，对照 6×6 | 眼睛、发丝、描边、透明边缘有没有色块 |
| 场景颜色贴图 | 先试 ASTC 6×6，远景对比 8×8 | 拉远和移动镜头时，地面是否闪烁 |
| 法线 | 设为 Normal map，用 4×4 或 5×5 做对照 | 转动光源看高光断层和接缝 |
| 金属度、粗糙度、AO 等数据图 | 按线性数据采样，关闭 sRGB | 暗部和高光是否变了，合并通道后能否共用 UV 和分辨率 |
| 大面积渐变、半透明特效 | 对比小块 ASTC 和未压缩参考图 | 色带、暗边以及叠加多层后的效果 |

这些是试验起点。若角色在屏幕上最多只有几百像素高，先对照 2048 和 1024 两档。边长减半，基础层通常只剩四分之一，往往比来回调压缩质量更管用。

<a id="split-alpha"></a>

**ETC2 还要把 Alpha 拆出来吗？** 有渐变透明时，ETC2 RGBA8 和 ASTC 一般都可以直接用。老项目使用 ETC1 时，因为它本身不带 Alpha，才常把透明度存到另一张图，让支持这套做法的 Shader 再采一次。[Unity 的 Alpha 分离选项](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/TextureImporterPlatformSettings-allowsAlphaSplitting.html)

拿 1024²、不开 Mipmap、设备原生支持对应格式来算。ETC2 RGBA8 占 1 MiB。拆成同尺寸的 ETC2 RGB 和单通道 EAC R11，各占 512 KiB，合起来仍是 1 MiB，还多一次采样。若透明遮罩只需 512²，遮罩降到 128 KiB，合计就是 640 KiB。多张图能共用同一遮罩时也值得试。用在细线、发丝和文字上，记得放大检查边缘。

**Mipmap 什么时候关？** 一张大尺寸二维纹理带完整层级，通常多占约三分之一的数据。地面、远近变化的角色和世界空间 UI 用小一级纹理能减少远处的闪烁和采样带宽。固定像素显示的屏幕 UI 可以先关。会明显缩小的卡牌和小地图，缩到最小时再比较一次。

**为什么只用了一个图标，却多出十几 MiB？** Sprite 打进图集后，采样的是整张图集页。假设这一页是 4096² 的 ASTC 4×4，光基础层就有 16 MiB。把常驻 HUD 和偶尔打开的活动页放在一起，可能为了一个按钮让整页常驻。按一起显示、一起释放的范围拆图集，检查 Sprite Atlas 的平台页签、打包预览、页数和实际纹理尺寸。[Sprite Atlas 设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-SpriteAtlas.html)

**同一张图只有一端发糊，按这个顺序找。**

1. 看实际绘制用的是源图、图集页，还是运行时下载后解码出来的纹理。运行时直接解码 PNG 不会自动套用项目里同名图片的导入设置。
2. 对比平台 Override 的 Max Size、Format，再核对 Build Settings 中有没有为了加快开发构建而设置的 Asset Import Overrides。
3. 看手机实际选中的 Quality 等级。对受限制的纹理，Global Mipmap Limit 为 1 时，2048 的最高可用边长通常降到 1024。再看分组覆盖、Mipmap Streaming 的预算和当前加载层级。
4. 如果整幅 3D 画面都糊，检查 URP Render Scale、动态分辨率和后处理。拿画面中同一个物体做前后对照。

比如同一个角色，Android 的 Max Size 是 1024，当前画质又把最高可用层级降低一级，结果只剩 512。此时把 ASTC 6×6 调成 4×4 也找不回原来 2048 的细节。可以在界面打开或角色加载完成时打印一次下面的信息，和另一台手机的日志并排看。

```csharp
// 引入 UnityEngine。贴图不需要开启 Read/Write。
static void LogTexture(Texture2D tex)
{
    int level = QualitySettings.GetQualityLevel();
    Debug.Log($"{SystemInfo.graphicsDeviceType} / {QualitySettings.names[level]} " +
              $"limit={QualitySettings.globalTextureMipmapLimit} " +
              $"{tex.name} {tex.width}x{tex.height} {tex.graphicsFormat} " +
              $"mips={tex.mipmapCount}");
}
```

这里打印的是纹理对象的属性和全局设置。若开启了纹理流送，还要看 `loadedMipmapLevel`，不能单凭 `width` 推断当前驻留的最高分辨率。

[贴图导入选项](https://docs.unity3d.com/2022.3/Documentation/Manual/texture-type-default.html) · [Quality 设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-QualitySettings.html)

<a id="other-assets"></a>
<a id="3-网格动画与音频"></a>
<a id="3_1"></a>
<a id="audioclip"></a>
<a id="贰-模型audioclip-和视频怎么配"></a>
<a id="mesh-audioclip"></a>
<a id="贰-从-mesh-到-audioclip常用资源怎么优化"></a>

## 捌、 从 Mesh 到视频，常用资源怎么配

### 1. 先找 Importer 里的平台页签

假设要给低配手机做一档资源。把所有贴图的 Max Size 改小，模型面数、动作曲线和背景音乐都不会跟着变。先找这项开销是在哪一步决定的。

| 资源 | iOS 和 Android 能分别配置什么 | 还要查哪里 |
| --- | --- | --- |
| 纹理、Sprite Atlas | 平台页签里的 Max Size、Format 和压缩设置 | 实际采样的是哪一页图集，选中了哪档 Quality |
| AudioClip | Load Type、编码、质量等，选项随编码变化 | Force To Mono 会影响共用这份导入设置的用途 |
| VideoClip | 是否转码，以及转码时的尺寸、编码和码率档 | StreamingAssets 和远程 URL 要自己准备合适的文件 |
| 模型、动画 | 普通 Model Importer 共用网格和动画压缩设置 | 用 LOD、质量档或不同预制体控制实际使用的资源 |
| 字体、材质、特效 | 按语言、渲染管线、图形 API 和质量档组织 | 预制体引用了哪些字体、材质、变体和子特效 |
| 场景、配置 | 选择随包场景、本地资源组和远端资源组 | 烘焙数据、共享依赖、加载后有没有多份副本 |

两端相同的配置尽量留在 Default。有些老资源勾过 Override，后来改了 Default，只有一端没变化。先选中一份有问题的资源，对照两个平台页签和导入脚本，比全工程重新导入快得多。

下面的对照都用同一个小工程。每次只指定一个主资源打进一个 Bundle，文件大小计入了依赖和序列化信息，不含 manifest。本章表格中的**不压缩**都指 Bundle 外层使用 `UncompressedAssetBundle`，模型、音频、视频各自的编码仍然生效。

<a id="model-assets"></a>

### 2. Mesh Compression 和 Vertex Compression 有什么区别

做一个有起伏的方形网格，横竖各 100 格。导成 OBJ，保留位置、法线和一套 UV，不导入切线，关闭 Read/Write。每个格子拆成两个三角形，一共 **10,201 个顶点、20,000 个三角形**。

在 Model 页签只改 Mesh Compression，分别记录两端的 LZ4 文件大小（KiB）和导入后的顶点数。

| 压缩档 | iOS | Android | 顶点数 |
| --- | ---: | ---: | ---: |
| Off | 339.3 | 411.0 | 10,201 |
| Medium | 254.9 | 327.7 | 10,201 |
| High | 222.8 | 293.6 | 10,201 |

High 档确实少下载了一百多 KiB。把物体拉远以后，GPU 仍然要处理这个网格的 20,000 个三角形，除非剔除掉它或切换了 LOD。两端文件大小也不同。检查这个例子的 manifest，除了 Mesh，还包含 Material 和 Shader，不能把文件差值全部算到顶点上。

**网格本身有多大？** 这次在编辑器读到的是单个顶点流，每个顶点 32 B，索引为 UInt16。按这个布局就能估算一份顶点和索引数据的大小。

- 顶点占 10,201 × 32 = 326,432 B。
- 索引占 20,000 × 3 × 2 = 120,000 B。
- 合计约 **436 KiB**，还没算骨骼权重、BlendShape、CPU 副本等。真机顶点布局可能受构建设置影响。

| 优化目标 | 调什么，改完怎么验收 |
| --- | --- |
| 下载体积 | Model → **Mesh Compression**。加载时要解压，比较 Bundle 大小、加载耗时、接缝和轮廓 |
| 顶点带宽 | Player Settings → Other Settings → **Vertex Compression**。符合条件的通道可用 FP16。核对实际顶点布局，检查大坐标和 UV 精度 |
| CPU 副本 | 检查 **Read/Write Enabled**。在 Player 中走一遍运行时合并、改顶点和碰撞体烘焙 |
| 远景开销 | 检查 **LOD Group**、剔除、阴影和材质槽。记录切换前后的顶点数、Pass 和帧时间 |

2022.3 里，同一个网格用了 Mesh Compression 就不会再用 Vertex Compression。后者还要求关闭 Read/Write、使用非蒙皮网格、平台支持 FP16，并且网格不符合动态合批条件或已关闭动态合批。

模型导入时再逐项检查。没有法线贴图和切线相关计算的模型可以试着不导入切线。没有表情或变形需求就检查 Import BlendShapes。静态建筑的碰撞可以另做简化网格。只把高模换成低模却沿用原来的高精度 MeshCollider，物理查询可能一点没快。

[Model 页签](https://docs.unity3d.com/2022.3/Documentation/Manual/FBXImporter-Model.html) · [两种网格压缩的限制](https://docs.unity3d.com/2022.3/Documentation/Manual/mesh-compression.html) · [LOD Group](https://docs.unity3d.com/2022.3/Documentation/Manual/class-LODGroup.html)

<a id="audio-assets"></a>

### 3. AudioClip 的压缩和播放要分开看

**同一段声音，换编码能省多少？** 用两秒钟的双声道 WAV，48 kHz、16 位，左右声道分别是 440 Hz 和 550 Hz 的正弦波。两端分别设置 AudioClip 的平台覆盖，Vorbis 的脚本参数 `quality` 设为 0.6。采样点数按单个声道统计，最后两列是 Bundle 大小（KiB）。

| 导入设置 | 采样点数 | 不压缩 | LZ4 |
| --- | ---: | ---: | ---: |
| PCM，48 kHz，双声道 | 96,000 | 378.8 | 59.8 |
| ADPCM，48 kHz，双声道 | 96,000 | 109.2 | 6.4 |
| Vorbis，48 kHz，双声道 | 96,000 | 12.8 | 7.1 |
| Vorbis，24 kHz，双声道 | 48,000 | 7.5 | 4.1 |
| Vorbis，48 kHz，单声道 | 96,000 | 8.3 | 4.1 |

这次两端读回的时长都是 2 秒，同一设置在两端的文件大小四舍五入后也相同。24 kHz 这行通过脚本把 `sampleRateSetting` 设为 `OverrideSampleRate`，把 `sampleRateOverride` 设为 24000 后重新导入，最终用 `AudioClip.frequency` 核对。单声道那行使用 Force To Mono。纯音有大量重复内容，所以 LZ4 压缩率很高，实际对白、音乐要换自己的素材测。

**加载以后呢？** 原始 PCM 样本量为 2 秒 × 48,000 次/秒 × 2 声道 × 2 字节 = **375 KiB**。这个数按 16 位 PCM 计算，不能直接当成音频引擎实际分配的内存。

再把 48 kHz 双声道 Vorbis 的 Load Type 改三次。三份外层不压缩的 Bundle 都是 **13,136 B**，运行时却有三种处理方式。

| Load Type | 何时读、何时解码 | 适合先试的声音 |
| --- | --- | --- |
| Decompress On Load | 加载音频数据时解码，常驻解码后的采样数据 | 短促、频繁触发的点击声和提示音 |
| Compressed In Memory | 保留压缩数据，播放时在混音线程解码 | 同时播放数量有限的对白、音效 |
| Streaming | 边读边解码，每路流有读取和解码缓冲 | 长背景音乐、长旁白 |

如果有 100 个短音效，别因为 Streaming 看起来省内存就全部改成流式。Unity 2022.3 手册给出的参考值是每个 Streaming Clip 即使没加载音频数据，也有约 200 KB 的开销。

- **第一次点按钮声音慢半拍。** 检查 Preload Audio Data。关闭预载时可提前调用 `LoadAudioData()`，等 `loadState` 变为 Loaded。Load In Background 控制加载是否放到后台，不能保证按下按钮的瞬间已经准备好。
- **几十个角色同时跑动。** 脚步和撞击声可以试听 ADPCM，控制同类音效的并发数和优先级。单点空间音效可试单声道，左右声道承担方向或音乐声场时保留立体声。
- **切场景两首 BGM 交叉淡入淡出。** 用两路同时播放的时段测。Audio Profiler 看 Audio Voices、DSP CPU、Streaming CPU、Sample Sound Memory 和 Streaming Decode Memory。音频系统会复用已分配的池，停止播放后进程占用未必立即下降。

[AudioClip 导入设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-AudioClip.html) · [Audio Profiler](https://docs.unity3d.com/2022.3/Documentation/Manual/ProfilerAudio.html)

<a id="video-assets"></a>
<a id="4-videoclip字体和配置文件"></a>

### 4. VideoClip 从文件到画面要占多少内存

录屏文件只有几百 KiB，播放时为什么会多出好几 MiB？看一帧要铺多少像素就容易理解了。

用同一个移动渐变画面生成两段 H.264 MP4，都是 2 秒、30 FPS、60 帧，无音轨。导入时关闭 Transcode，分别构建 iOS 和 Android。两端这次的 LZ4 文件一样大。MP4 和 Bundle 大小用 KiB，最后一列用 MiB，按同分辨率、无深度、无 Mipmap、单采样的 RGBA8 RenderTexture 计算。

| 分辨率 | MP4 | LZ4 | 输出纹理 |
| --- | ---: | ---: | ---: |
| 1920×1080 | 579.2 | 580.7 | 7.91 |
| 1280×720 | 352.6 | 353.3 | 3.52 |

一张 1080p 输出纹理就是 1920 × 1080 × 4 字节。播放器通常只缓冲部分帧，不会预先展开全部 60 帧。解码器的帧缓冲、色彩转换和其他临时目标另计。硬件解码也会使用内存。只把码率调低，输出尺寸和格式不变，这张 7.91 MiB 的纹理就不会变小。

1. **先看视频实际显示多大。** 小窗口播放可以同时降低视频源和输出纹理的分辨率。只把 RawImage 缩小，1080p 视频仍可能照常解码。
2. **再选编码和入口。** 普通带声音的过场先试 MP4、H.264 和 AAC。H.265 要分别验证两端的系统、芯片和硬件解码能力。VideoClip 勾选 Transcode 后按平台设置 Codec、Dimensions、Bitrate Mode。片中不用的音轨可以在转码时去掉。已经准备好的文件或远程 URL 要在外部控制编码，避免重复有损转码。
3. **最后查首帧和退出。** 提前调用 `VideoPlayer.Prepare()`，接收 `prepareCompleted` 和 `errorReceived`，要确认第一帧何时就绪，可以开启 `sendFrameReadyEvents`，收到首个 `frameReady` 后按需关闭通知。反复测试播放、跳过、切后台恢复。退出时调用 `Stop()`，解除 UI 和播放器引用，释放自己创建的 RenderTexture。提前准备下一段时也要测两段同时占用的峰值。

[VideoClip 导入设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-VideoClip.html) · [编码兼容性](https://docs.unity3d.com/2022.3/Documentation/Manual/VideoSources-FileCompatibility.html) · [Prepare](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Video.VideoPlayer.Prepare.html) · [Stop](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Video.VideoPlayer.Stop.html)

<a id="animation-assets"></a>

### 5. AnimationClip 怎么减关键帧，Animator 怎么少做更新

一个物体 2 秒内从 X = 0 匀速移动到 X = 2。每秒记录 60 次，加上起点共有 121 个关键帧。只留下头尾两个关键帧，切线斜率都设为 1，这段运动还能还原出来吗？

在编辑器里用 `AnimationUtility.SetEditorCurve` 给 10 个子节点分别写一条局部 X 位移曲线，生成两份独立的 .anim。两端都按相同设置打包，结果相同。最后两列是 Bundle 大小（KiB）。

| 每条曲线 | 总键数 | 不压缩 | LZ4 |
| --- | ---: | ---: | ---: |
| 121 个键 | 1,210 | 96.0 | 13.1 |
| 只留头尾 | 20 | 25.3 | 6.2 |

两版都设为 60 FPS。每隔 1/120 秒比较一次，10 条曲线共对照 2,410 个位置值，最大绝对误差小于 0.000001。这个实验只验证匀速直线运动。实际动作有停顿、转身和落脚，直接隔帧删键很容易改变节奏。

**导入 FBX 时怎么选？** 先把没有动画的模型关掉 Import Animation，检查角色是否重复带入整套动作。需要动画的文件，在 Animation 页签用同一段动作做对照。

| 选项 | 适用范围 | 要看什么 |
| --- | --- | --- |
| Off | 留一份原始动作作对照 | 记录轮廓、足底位置和武器末端 |
| Keyframe Reduction | Legacy、Generic、Humanoid | 在误差允许范围内减少冗余关键帧 |
| Optimal | Generic、Humanoid | 让 Unity 在减键和密集采样等存储方式中选择，比较体积和采样开销 |
| Keyframe Reduction and Compression | 仅 Legacy | 额外压缩文件，运行时内存与 Keyframe Reduction 相同 |

Rotation Error 按角度控制，Position Error 和 Scale Error 按百分比控制。每次只放宽一种误差。角色根节点看位移和转向，脚底看打滑，手部看持剑和开火位置，脸部看表情。循环接缝和混合过渡也要播放一遍。

**动作文件小了，同屏角色还是卡。** 分开看 Animator 更新、骨骼 Transform 和蒙皮。一个角色有多少根骨骼，与一个顶点最多受几根骨骼影响是两件事。Rig 页签的 Skin Weights 影响后者，降低后先看肩、肘、膝盖变形。开启 Optimize Game Object 时，用 Extra Transforms to Expose 保留脚本需要的挂点。

离屏时，Animator 的 Cull Update Transforms 会停掉重定向、IK 和 Transform 写入，Cull Completely 会停掉整个动画更新。再检查 SkinnedMeshRenderer 的 Update When Offscreen 和 Bounds。依赖根运动、动画事件或骨骼碰撞的玩法，要验证角色离开视野后逻辑是否仍然正确。

[Animation 页签](https://docs.unity3d.com/2022.3/Documentation/Manual/class-AnimationClip.html) · [Rig 页签](https://docs.unity3d.com/2022.3/Documentation/Manual/FBXImporter-Rig.html) · [Animator 剔除](https://docs.unity3d.com/2022.3/Documentation/Manual/class-Animator.html) · [骨骼动画纹理与 GPU 蒙皮](Unity-GPUSkin-bone-animation-texture.md)

<a id="ui-assets"></a>

### 6. Sprite Atlas 和 TMP 字体为什么越用越大

背包只摆了一个图标和一行字，背后可能是一整页道具图集、一套主字体、几套回退字体。先在 Memory Profiler 中按纹理尺寸和名称找这些页，再回到预制体查谁引用了它们。

- **图集。** 常驻 HUD、背包、限时活动按一起打开和释放的范围分组。Pack Preview 看实际尺寸、空白和页数，换到另一个构建目标再检查一次平台覆盖。UI 用的 Sprite Atlas 一般关闭 Allow Rotation，检查九宫格、边缘渗色和 Padding。拆图集后也要看有没有多出切换纹理的绘制。
- **固定文本。** 用正式翻译表整理字符集生成静态 TMP 字体图集。数字、标点、货币符号和富文本中的特殊符号都要覆盖。构建前跑一遍缺字检查，避免几个漏字触发很大的回退字体。
- **聊天和昵称。** 可以使用动态字体兜底。动态字体需要能访问源字体。看 `atlasTextureCount`、回退顺序和首次补字的耗时。开启多图集允许继续增加页数，也会增加内存。切到其他语言后再检查旧字体是否还被常驻组件引用。

例如一张 2048² 的 Alpha8 字形图集，不含 Mipmap 就有 4 MiB，新增两页会再占约 8 MiB。实际先核对格式。固定文本修改时，可把常用字提前生成，用户输入则再考虑动态补字。顺便检查有没有逐个改 `fontMaterial` 生成材质实例，样式相同的文字优先共用材质预设。

[Sprite Atlas](https://docs.unity3d.com/2022.3/Documentation/Manual/class-SpriteAtlas.html) · [TMP 3.0 字体资产](https://docs.unity3d.com/Packages/com.unity.textmeshpro@3.0/api/TMPro.TMP_FontAsset.html)

<a id="effect-assets"></a>

### 7. 材质、Shader 和粒子特效分开测

一个技能第一次放很卡，第二次流畅，十个人一起放又卡。先只放一次，再连续放，最后固定镜头同时放十份。三次要查的内容不同。比如脚本在每个特效上访问 `Renderer.material`，原来共用的材质就可能变成多份。

| 现象 | 先查什么 | 可以怎么改 |
| --- | --- | --- |
| 第一次出现长帧 | 依赖加载、实例化、Shader 和图形管线首次使用 | 分开计时，只预加载和预热确认会用到的资源 |
| 同一技能反复放，材质数不断涨 | 访问 material 属性是否产生实例 | 样式固定就共用材质。确实需要单独实例时管理好销毁时机 |
| 十份一起放，CPU 忙 | 粒子模拟、碰撞、拖尾、子发射器、脚本更新 | 按远近关闭部分模块，限制并发和 Max Particles，复用后重置播放状态 |
| 十份一起放，GPU 忙 | 烟雾覆盖面积、叠加层数、扭曲采样和额外 Pass | 先关掉覆盖最大的那层，缩小透明空白，再比较 GPU 时间 |

Shader 变体也属于包体。假设某个 Pass 有 4 组互相独立的二选一关键字，裁剪前就有 16 种组合。哪些组合可以去掉，见[发行包的 Shader 变体裁剪](#shader-stripping)。

[URP 14 的 Shader 裁剪](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/shader-stripping.html) · [Renderer.material](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Renderer-material.html) · [粒子系统](https://docs.unity3d.com/2022.3/Documentation/Manual/class-ParticleSystem.html)

<a id="scene-assets"></a>

### 8. Lightmap、反射探针、地形和 RenderTexture

一张地图的模型很简单，烘焙完包体却突然变大。这时先清点生成了几张光照贴图、几张方向图和阴影遮罩。小地图、角色预览和模糊背景用的 RenderTexture 还要在运行时单独数。

| 资源 | 优先调整 | 复测位置 |
| --- | --- | --- |
| Lightmap | 全局 Lightmap Resolution、个体 Scale In Lightmap、UV 利用率 | 墙角漏光、接缝、近景阴影和烘焙页数 |
| Light Probe | 在明暗变化处、角色移动路线和高度变化处布点 | 角色进出门洞、上楼和跨区时的明暗过渡 |
| Reflection Probe | 静态房间先试 Baked。实时探针再调分辨率、Culling Mask、刷新方式和 Time Slicing | 金属反射是否跳变，探针刷新那几帧是否超预算 |
| Terrain | 每块地形的 Terrain Layer 数量、Pixel Error、Detail Distance、树木距离 | 远景轮廓、植被突然消失、地表绘制 Pass |
| RenderTexture | 分辨率、颜色格式、深度、MSAA、存在时长 | 界面关闭后是否还在渲染，临时目标是否归还 |

**光照贴图。** 同一片表面的烘焙密度从每单位 20 个 texel 提到 40 个，宽高都翻倍，需要的 texel 数约为原来的 4 倍。实际页数还受打包和留白影响。Directional 模式还会生成方向贴图。只想让一栋近景建筑更清楚，先单调它的 Scale In Lightmap，再决定是否提高整个场景的密度。

**地形。** 2022.3 的 URP 标准地形渲染每个纹理 Pass 支持 4 个 Terrain Layer。第五层可能多出一次绘制。按地块检查真正需要的层，清理已经不用的层，再用 Frame Debugger 数一遍。自定义地形 Shader 单独核对。

**渲染目标。** 一张 1024² 的 RGBA8 小地图，不含深度、抗锯齿和 Mipmap 时为 4 MiB。换成 512² 后为 1 MiB。分辨率影响单张大小，降低相机更新频率则减少重复绘制。临时获取的 RT 用完配对 `ReleaseTemporary`，自己创建且长期持有的 RT 在退出时断开引用，按生命周期释放和销毁。不要销毁其他界面还在共用的资源。

[Lighting Settings](https://docs.unity3d.com/2022.3/Documentation/Manual/class-LightingSettings.html) · [反射探针](https://docs.unity3d.com/2022.3/Documentation/Manual/class-ReflectionProbe.html) · [Terrain Layer](https://docs.unity3d.com/2022.3/Documentation/Manual/class-TerrainLayer.html) · [临时 RT](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/RenderTexture.GetTemporary.html)

<a id="prefab-assets"></a>

### 9. Prefab、ScriptableObject 和配置表

有个常驻的商城入口，脚本里直接拖了全部商品的 3D 预览预制体。即使预览节点默认隐藏，序列化引用也还在。先从入口沿依赖往下找，可能一路带出了整套角色、皮肤、动作和音效。

1. **列表只显示名字和图标。** 常驻数据只保留需要的字段和资源地址。点开详情时再加载对应预览，关闭时释放实例和加载句柄。把预制体拆成多个文件后仍然全部直接引用，加载范围不会自动缩小。
2. **多份预制体共用配置。** 不变的技能参数、掉落规则可以共用 ScriptableObject。每个角色自己的血量、冷却等运行状态单独保存。再检查构建报告，确认这份资产有没有作为隐式依赖被复制到多个 Bundle。
3. **配置表解析时出现内存峰值。** 按同一批数据对比源文件、解码后的字符串、解析对象和最终查询结构。只读开场章节就先拆表，解析结束后检查是否仍同时持有 TextAsset、字符串和字典。换二进制格式前先测实际收益。

旧项目的 Lua 配置表有大量相同字段。把字段名集中保存，值按行或列存，通过 metatable 保留按字段访问的方式。这样做要一起测加载、查询和常驻内存。

[ScriptableObject](https://docs.unity3d.com/2022.3/Documentation/Manual/class-ScriptableObject.html) · [TextAsset](https://docs.unity3d.com/2022.3/Documentation/Manual/class-TextAsset.html) · [构建依赖与重复打包](#bundle-layout)

<a id="asset-loading"></a>
<a id="_13"></a>
<a id="打包和资源加载"></a>
<a id="ios-android_1"></a>
<a id="叁-ios-和-android-打包后为什么不一样"></a>

## 玖、 iOS 和 Android 打包、IL2CPP 与代码裁剪

<a id="build-diff"></a>

### 1. 一份工程，分别构建 Player 和资源包

包突然大了，先把两份构建报告放在一起。纹理、音频等资源涨了，就查[导入设置](#other-assets)和[构建依赖](#bundle-layout)。原生库涨了，就查 ABI、插件和 IL2CPP。Shader 涨了，再看关键字和画质档。把三种开销分开，才知道这次改动有没有用。

同一张贴图只改一份源文件就够了。到了构建阶段，要分别确定目标平台、质量设置、图形 API 和资源输出位置。

| 核对项 | iOS | Android |
| --- | --- | --- |
| 构建产物 | 常用流程是 Unity 导出 Xcode 工程，再归档、签名和分发 | 直接生成 APK、AAB，或导出 Gradle 工程构建 |
| 图形 API 和 Shader | Metal，验证真机编译结果与首次使用 | 检查实际启用的 Vulkan、OpenGL ES 路径和运行时选择 |
| 资源包 | 用 iOS 目标构建 Bundle 和对应目录文件 | 用 Android 目标构建。自行分发多种纹理时再按格式区分 |
| 包内原始文件 | 目录中的文件只读，可按路径读取 | 文件可能在 APK 内，按 URL 读取 |
| 原生插件 | 检查 iOS 平台勾选、原生库和 framework 的链接与嵌入 | 检查 AAR、各 ABI 的 .so 和依赖，避免重复打入 |
| 玩家实际下载量 | 查看 Xcode 的 App Thinning Size Report 或 App Store Connect 对应设备数据 | 用 bundletool 针对设备生成 APK 集合，或查看 Play Console 的分发大小 |

读取 StreamingAssets 时，先用 `Application.streamingAssetsPath` 取位置。在 Android 上它可能是指向 APK 内部的 URL，这时用 UnityWebRequest 读取。

两端都用 ASTC 也不能直接共用一份 AssetBundle。比如把同一份源资源分别构建到 `iOS/v12/` 和 `Android/v12/`，每套目录都放对应的清单和 Bundle。发布前核对 Addressables Profile 的 Build Path、Load Path 以及 Player 使用的目录地址，避免 Android 客户端读到上一版或 iOS 的清单。

AAB 包含多个设备可能用到的内容，Xcode 的归档还可能带符号等文件。拿 AAB 和整个 Xcode 工程比较，很难看出玩家多下载了什么。两端都要分开记录**首次下载、安装后占用、进游戏追加下载和缓存**。[Apple 体积报告](https://developer.apple.com/documentation/xcode/reducing-your-app-s-size) · [Android App Bundle 测试](https://developer.android.com/guide/app-bundle/test)

<a id="il2cpp-settings"></a>

### 2. IL2CPP 怎么选，想减包体先改哪个选项

用同一批资源打包，只换了构建选项，Android 的 `libil2cpp.so` 小了，进战斗后帧率会不会更高？得看改的是哪一步。

Unity 先把 C# 编译成托管程序集，UnityLinker 根据设置裁掉用不到的代码，IL2CPP 再把剩下的托管代码转成 C++，最后由目标平台的编译器生成机器码。在 **Project Settings → Player** 分别选中 iOS 和 Android，展开 **Other Settings**。

| 选项 | Unity 2022.3 移动端怎么配 |
| --- | --- |
| Scripting Backend | iOS 用 IL2CPP。Android 要构建 ARM64 也要选 IL2CPP，这时才可以勾选对应的 Target Architectures |
| API Compatibility Level | 优先选 .NET Standard 2.1。插件依赖额外 API 时再评估 .NET Framework，并确认手机上能用。这个选项决定编译时能引用哪些 API |
| IL2CPP Code Generation | 先用默认的 Faster runtime。想缩短构建时间、减小可执行文件，再对照 Faster (smaller) builds。后者生成的机器码较少，泛型代码的运行开销可能增加 |
| C++ Compiler Configuration | Debug 方便调试，Release 开启优化。用 Release 做基准，再试优化更充分、编译更慢的 Master。iOS 导出工程后还要核对 Xcode 归档实际使用的编译配置 |

旧稿里写着“选 .NET 2.0 Subset 减包体”。在 2022.3，先按代码和插件选 API 范围，想裁掉用不到的代码再看下一节。

同一个 Android 包里有两套 ABI 时，先拿同一架构的库比较。一次只改一项，再看设备实际下载量、构建耗时和同一场战斗的 CPU 帧时间。

[IL2CPP 构建过程](https://docs.unity3d.com/2022.3/Documentation/Manual/IL2CPP.html) · [.NET API 范围](https://docs.unity3d.com/2022.3/Documentation/Manual/dotnetProfileSupport.html) · [iOS Player 设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-PlayerSettingsiOS.html) · [Android Player 设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-PlayerSettingsAndroid.html) · [C++ 编译配置](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Il2CppCompilerConfiguration.html)

<a id="_3"></a>
<a id="优化程序代码的内存占用"></a>
<a id="3-代码兼容性和裁剪"></a>
<a id="3_2"></a>
<a id="code-stripping"></a>

### 3. Managed Stripping Level 和 Strip Engine Code 有什么区别

比如热更新里调用 `ParticleSystem.Play()`，要先能找到 C# 里的类型和方法，还得有引擎底层的粒子系统实现。打主包时，两边都要检查。

- **Managed Stripping Level** 决定 UnityLinker 如何裁剪托管程序集里的类型和成员，包括 UnityEngine 的 C# 接口、.NET 类库和业务代码。
- **Strip Engine Code** 决定是否移除未用到的 Unity 引擎原生模块和类。仅 IL2CPP 可用，Unity 通常建议开启。

**关掉 Strip Engine Code，IL2CPP 仍会裁剪托管代码。** 两项设置主要影响包体，帧率还得单独测。在 Player → Other Settings → Optimization 中，先看 Managed Stripping Level 选了哪一档。

| 等级 | 裁剪范围与建议 |
| --- | --- |
| Disabled | 关闭托管裁剪。仅 Mono 可选，也是 Mono 的默认值 |
| Minimal | IL2CPP 默认值。主要裁剪 UnityEngine 和 .NET 类库，保留用户代码。项目先用这档跑通 |
| Low | 开始检查部分用户程序集，保留规则较宽松 |
| Medium | 对所有程序集做进一步分析。想减包体时可与 Minimal 对照，重点复测动态调用 |
| High | 更彻底地查找不可达代码，构建可能更久。包体要求很严、动态调用已有回归测试时再评估 |

**只有远程技能预制体用到了粒子系统，打主包时怎么让 Unity 知道？** 用 `BuildPipeline.BuildAssetBundles` 打包时，先构建对应平台的资源，再把输出目录下同名的总清单（如 `Android/Android.manifest`）传给 `BuildPlayerOptions.assetBundleManifestPath`，让构建 Player 时也能识别这些类型。使用 Scriptable Build Pipeline 时无需手动设置这个字段。清单只能反映当时已有的资源，发包后才加的功能还要做[旧主包兼容性检查](#hybridclr)。

[托管代码裁剪](https://docs.unity3d.com/2022.3/Documentation/Manual/ManagedCodeStripping.html) · [引擎代码裁剪](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/PlayerSettings-stripEngineCode.html) · [AssetBundle 总清单](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/BuildPlayerOptions-assetBundleManifestPath.html)

<a id="preserve-code"></a>

### 4. 编辑器正常，真机反射找不到方法怎么办

比如 Lua 从配置里读出方法名，再通过反射调用 `Game.RewardBridge.Grant(int)`。如果 C# 里没有直接调用，构建时可能看不出这个依赖。先用同一版本打两个包，只改裁剪等级。若调回 Minimal 就恢复了，检查被调用的类型和具体方法。

先看设备日志。报 `TypeLoadException`，核对客户端里有没有这个程序集和类型。报 `MissingMethodException`，核对方法名、参数类型和重载，尤其要确认远程脚本和本地版本是否匹配。

**能改源码时**，可以在方法上直接标记。下面假设它是一个静态方法。

```csharp
[UnityEngine.Scripting.Preserve]
public static void Grant(int itemId)
{
    // 发放道具
}
```

**第三方库不方便改源码时**，可以在 `Assets/link.xml` 声明要保留的成员。下面和上面的写法选一种即可。使用 asmdef 时，把 `Assembly-CSharp` 换成实际程序集名。

```xml
<linker>
  <assembly fullname="Assembly-CSharp">
    <type fullname="Game.RewardBridge">
      <method signature="System.Void Grant(System.Int32)" />
    </type>
  </assembly>
</linker>
```

**反序列化丢字段怎么办？** 在类上加 `[Preserve]` 会保留类型和默认构造函数。反射读写的字段、属性和其他构造函数还要逐项核对。最后恢复目标裁剪等级，重新打包，验证登录、读旧存档、领取奖励和原生插件回调。[Unity 的 AOT 限制](https://docs.unity3d.com/2022.3/Documentation/Manual/ScriptingRestrictions.html)

<a id="hybridclr"></a>

### 5. HybridCLR 热更新，怎么确认旧主包还能跑

假设玩家装的是 1.0 主包。1.1 的热更新 DLL 新增了技能特效，第一次调用 `ParticleSystem.Play()`。用最新工程重新打包，一切正常。把同一份 DLL 发给 1.0 玩家，也能正常播放吗？

要看 **1.0 主包当时保留了什么**。重新打包时，构建工具已经能看到新增的调用。玩家手机里那份 1.0 主包却没有重新构建。

**打主包时，我会做这几件事。**

1. **先定裁剪配置。** 托管裁剪先用 Minimal。它仍会裁剪 UnityEngine 和 .NET 类库。长期运营的项目若很难预估后续会用到哪些引擎功能，可以先关掉 Strip Engine Code 打一份对照包，再根据两端包体差异和回归结果决定是否开启。HybridCLR 本身没有要求关闭这项设置。
2. **保留当前依赖。** 按目标平台执行 `HybridCLR/Generate/All`。其中的 `Generate/LinkXml` 会扫描当前热更新 DLL 对预先编译（AOT）程序集的引用，为用到的类型和方法生成保留配置。
3. **预留后续入口。** 未来才会用到的 API、只靠字符串反射调用的成员，按需写到自己维护的 `Assets/link.xml`，与自动生成的文件分开。按 HybridCLR 的建议，主工程也要显式引用目标 AOT 程序集中的类型或方法。
4. **按版本和平台归档。** 保存这次正式构建生成的裁剪后 AOT DLL。插件通常会复制到 `Library/HybridCLR/AssembliesPostIl2CppStrip/<target>`。把它们随构建号分别归档到类似 `1.0.0/Android/` 和 `1.0.0/iOS/` 的目录，避免下次构建覆盖。

**发布热更新前，拿新 DLL 对照旧主包。**

从 HybridCLR 5.0.0 起，可以用 `MissingMetadataChecker` 检查新热更新 DLL 引用的类型、方法和字段是否还在。如果同时支持 1.0 和 1.1 两个主包，iOS 和 Android 各有两个版本，就要用这四份归档分别检查。拿刚执行完 Generate/All 的最新产物去查，很容易漏掉旧版本的问题。

| 发现的问题 | 怎么处理 |
| --- | --- |
| 旧主包缺少托管类型或方法 | 改用旧包已有的 API，或按主包版本下发兼容的 DLL。需要新增保留项时，随新主包发布 |
| 类型和方法都在，某个 AOT 泛型调用失败 | 检查是否有可用的泛型实例。按项目方案补充匹配的 AOT 元数据，或在构建主包前显式实例化 |
| 旧主包缺少引擎原生实现 | 给旧版本保留原来的效果，或要求升级主包。补充元数据无法恢复已被裁掉的原生功能 |

检查通过后，**直接安装当时发布的旧主包**，只更新 DLL 和资源，在战斗里施放一次新技能。再走一遍反射、读旧存档和加载远程预制体的流程。静态检查覆盖不到所有动态调用和原生功能。

[HybridCLR 代码裁剪与检查示例](https://www.hybridclr.cn/docs/basic/codestriping) · [打包工作流](https://www.hybridclr.cn/docs/basic/buildpipeline) · [AOT 泛型与补充元数据](https://www.hybridclr.cn/docs/basic/aotgeneric)

<a id="release-symbols"></a>
<a id="5_1"></a>
<a id="5-正式包关闭调试线上崩溃怎么查"></a>

### 6. 正式包关闭调试，线上崩溃怎么查

正式发行关闭 **Development Build** 和 **Script Debugging**。业务层的日志单独按等级控制，避免在每帧调用前就拼好字符串或构造参数数组，见 [params 和日志分配](#params)。发布时把原生符号文件跟构建号一起归档，线上有崩溃地址才能还原成函数名。

- **iOS** 保留这次发布的 Xcode 归档和对应的 dSYM，按崩溃日志里的 UUID 匹配。
- **Android** 在 Build Settings 里配置 **Create symbols.zip**。Public 可解析函数名，需要更多调试信息时选 Debug。按版本和 ABI 保存，接入 Google Play 时核对对应版本的符号上传状态。第三方原生插件的符号也要向提供方索取并留存。

[Apple 调试符号](https://developer.apple.com/documentation/xcode/building-your-app-to-include-debugging-information) · [Android 原生符号](https://docs.unity3d.com/2022.3/Documentation/Manual/android-symbols.html)

<a id="5-shader"></a>
<a id="shader-stripping"></a>
<a id="5-只在发行包出错再查-shader-和代码裁剪"></a>
<a id="6-shader"></a>
<a id="6-shader-变体怎么裁发行包材质变粉怎么查"></a>

### 7. Shader 变体怎么裁，发行包材质变粉怎么查

比如低画质关了实时阴影，构建时还会带上主光源的阴影变体吗？如果高画质还在用，就要保留。构建时把这个平台能选到的画质档都算进去。

1. **找到参与构建的资源。** 检查 Graphics 里的默认 URP Asset，再看 Quality 中当前平台启用的各档引用了哪些 URP Asset。确认都不需要主光源阴影时，再统一关闭 Main Light 的 Cast Shadows。
2. **检查裁剪设置。** URP 14 在 URP Global Settings 里提供 **Strip Unused Variants**。例如所有档位都关闭了某个受支持的功能，URP 就有机会去掉开启该功能的变体。后处理还有单独的 **Strip Unused Post Processing Variants**，运行时才创建的 Volume 效果也要验证。
3. **检查裁剪结果。** 在 Editor.log 里搜索 `Compiling shader`，找到对应的 Shader 和 Pass，比较裁剪前后的变体数。再对照构建体积和首次使用时的帧时间。预热可以把第一次使用的开销提前，已经裁掉的变体靠预热补不回来。

同一材质在编辑器正常，发行包变粉或少了一层效果，先查设备日志、Shader 编译错误和渲染管线是否匹配。排查漏掉的变体时，可以在测试包里打开 Player → Other Settings → Shader Settings → **Strict shader variant matching**。缺少精确匹配时，Unity 会显示错误着色器并记录关键字。用远程材质切换一次效果，在 iOS 的 Metal 和 Android 实际启用的图形 API 上分别复现。确认少了哪组关键字再针对性保留。

[URP 14 的裁剪规则](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/shader-stripping.html) · [检查变体数量和缺失变体](https://docs.unity3d.com/2022.3/Documentation/Manual/shader-how-many-variants.html) · [控制 Shader 变体](https://docs.unity3d.com/2022.3/Documentation/Manual/shader-variant-stripping.html)

<a id="android-tct"></a>
<a id="2-android-astc"></a>
<a id="2-android-配了多种纹理格式为什么还是拿到-astc"></a>
<a id="7-android-astc"></a>
<a id="7-android-配了多种纹理格式为什么还是拿到-astc"></a>

### 8. Android 配了多种纹理格式，为什么还是拿到 ASTC

在 Unity 2022.3 的普通 Android 构建中，先按这个顺序检查一张图的格式。

1. **单张纹理或图集。** 先看 Android 页签有没有明确指定 Format。前面的实验为了固定结果就这样做了。需要跟随默认设置的贴图，应检查是否保留了 Automatic，导入脚本有没有改写设置。
2. **File → Build Settings → Android → Texture Compression。** 明确选择 ASTC 或 ETC2 时，会覆盖 Player Settings 里的默认格式。还要检查 Asset Import Overrides 中的 Max Texture Size 和 Texture Compression 有没有留着开发时的强制覆盖。
3. **Player Settings → Android → Other Settings → Rendering → Texture compression format。** 当 Build Settings 选择 Use Player Settings 时，再看这里的默认值。
4. **看真机实际拿到的资源。** 记录图形 API、纹理的 `graphicsFormat`、质量等级和图集页。若只有热更新资源不对，检查最新 Bundle 的构建目标和缓存版本。

**勾上 Build App Bundle (Google Play) 就够了吗？** 这个选项决定输出 AAB。用本文这版编辑器的常规构建流程选一个默认纹理格式，并不会自动为同一资源再生成一份 ETC2。若要让 Google Play 按设备分发，需要把不同格式的资源分别构建好，通过支持纹理压缩定向分发的流程组织成资产包。例如默认目录放 ETC2，另一个带 `#tcf_astc` 后缀的目录放对应的 ASTC 版本。用 bundletool 或 Play 内部测试轨道安装后，核对收到的文件和实际纹理格式。

**自己 CDN 上的 Bundle 也会自动换格式吗？** 不会。可以只维护一套兼容资源，或者给 Android 另建 ETC2 和 ASTC 两套目录，启动时根据能力选择匹配的目录和清单。要一起评估多一套资源带来的构建、下载缓存和更新成本。

[Android 纹理设置优先级](https://docs.unity3d.com/2022.3/Documentation/Manual/android-requirements-and-compatibility.html) · [Unity 2022.3 的 AAB 构建](https://docs.unity3d.com/2022.3/Documentation/Manual/android-distribution-google-play.html) · [Google Play 纹理定向分发](https://developer.android.com/guide/playcore/asset-delivery/texture-compression)

<a id="bundle-management"></a>
<a id="陆-assetbundle加载与释放"></a>
<a id="assetbundle"></a>

## 拾、 AssetBundle、Addressables 与资源加载

<a id="bundle-layout"></a>
<a id="3-resourcesstreamingassets-addressables"></a>
<a id="3-resourcesstreamingassets-和-addressables-放哪份"></a>

### 1. Resources、StreamingAssets 和 Addressables 放哪份

假设登录场景直接引用了一个角色预制体，预制体又引用了一张 2048 贴图。后来把这张图放进远程 Addressables 组，包体没降，更新时还要下载。先沿着登录场景的依赖找，看看本地引用有没有断开。

- **随 Player 构建的场景和 Resources** 会带入依赖。Resources 目录下的资源即使没有场景直接引用也会入包。入包和启动时全部加载是两件事。
- **StreamingAssets** 会将文件原样带进构建。把两套平台的成品视频都丢进去，两套都可能跟着走。构建前只准备目标平台的文件。需要修改的存档或配置写到 `persistentDataPath`。[StreamingAssets 读取方式](https://docs.unity3d.com/2022.3/Documentation/Manual/StreamingAssets.html)
- **AssetBundle / Addressables** 要看分组、本地或远端路径，以及隐式依赖。相同的源材质若被两个 Bundle 引用，又没单独分配，可能在两边各存一份。把它抽成共享依赖后，也要确认加载一个小图标会不会顺带引入一大包。

先在 Player 构建报告或 Editor.log 中找体积靠前的资源，再到 Preferences → Addressables 打开 Debug Build Layout，完整构建一次 Addressables。查看 `Library/com.unity.addressables/` 下的 buildlayout 报告，按资源路径、隐式依赖和 Bundle 依赖找重复项。修正后重建，对照旧包、全新安装、老版本更新三种结果。只改了一个小图标却要重下几十 MiB，通常还要检查它所在的图集页和更新的 Bundle 粒度。

[AssetBundle 的平台限制](https://docs.unity3d.com/2022.3/Documentation/Manual/AssetBundlesIntro.html) · [Addressables 构建报告](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/BuildLayoutReport.html) · [远端内容更新](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/RemoteContentDistribution.html)

<a id="loading-stages"></a>
<a id="1-资源从什么时候加载何时释放"></a>
<a id="1_5"></a>
<a id="2-把加载过程拆开测量"></a>
<a id="2_5"></a>
<a id="4-assetbundle"></a>
<a id="4-assetbundle-从下载到显示慢在哪一步"></a>

### 2. AssetBundle 从下载到显示，慢在哪一步

点开背包到看见道具，先把这段时间拆开。**下载或读缓存 → 解压与反序列化 → 实例化 → 激活和布局 → 纹理上传与首次绘制**。这些工作可能重叠，分别给请求开始、加载完成、实例化完成和第一帧显示打标记。

| 对照结果 | 下一步怎么查 |
| --- | --- |
| 清缓存后慢，再进很快 | 分开测网络、校验、解压、缓存写入。LZMA 读取前要整包解压，LZ4 可按块读取 |
| 文件早就在本地，加载回调仍然很晚 | 看依赖数量、读盘、反序列化和主线程处理，检查是否反复卸了又加载 |
| 回调很快，显示那一帧卡住 | 分开测 Instantiate、OnEnable、布局、首次渲染。先只创建首屏条目，再分帧补齐 |
| 退出后立即再进又要加载 | 看引用计数是否刚好归零，检查过渡期间能否短暂复用共享资源 |

<a id="handle-release"></a>

### 3. 界面关闭后，Addressables 句柄交给谁释放

比如背包只加载一次格子预制体，滚动时复用 20 个格子。把预制体的加载句柄交给格子池管理。单个格子滚出屏幕，只归还实例。关闭背包时如果还要保留整个池，预制体和它依赖的图集也得跟着留。销毁池中实例并确认不再使用后，再释放那一次加载的句柄。

`LoadAssetAsync` 返回的句柄要有明确的释放方。用普通 `Object.Instantiate` 克隆已加载的预制体，Addressables 不会为每个克隆自动加引用。等克隆和池中对象都不再使用后，再 `Addressables.Release(handle)`。用 `Addressables.InstantiateAsync` 创建的实例，按对应方式 `ReleaseInstance`，关闭跟踪时保留实例化句柄。释放句柄后同包里还有其他资源在用，内存也可能暂时不降。[Addressables 内存管理](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/MemoryManagement.html)

<a id="mobile"></a>
<a id="柒-移动端-fps画质和发热"></a>
<a id="玖-移动端-fps画质和发热"></a>

## 拾壹、 移动端 FPS、画质和发热

<a id="1-按刷新率设置帧率"></a>
<a id="1_6"></a>

### 1. 按刷新率设置目标 FPS

Android 和 iOS 用 `Application.targetFrameRate` 选择目标帧率，`QualitySettings.vSyncCount` 在这些平台被忽略。目标值与设备当前刷新率的关系会影响实际帧率，例如 60 Hz 屏幕上指定 45 FPS 可能落到 30 FPS。在 iOS 上要跑 120 FPS，还要确认设备支持 ProMotion 并在项目中启用。Android 也要确认当前显示模式，不能只看屏幕标称的最高刷新率。低交互界面可用较低帧率，进入战斗或恢复操作后检查切换的稳定性和输入延迟。[targetFrameRate](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Application-targetFrameRate.html)

<a id="2-测持续性能与资源预算"></a>
<a id="2_6"></a>
<a id="sustained"></a>

### 2. 用 Render Scale 对照持续性能

GPU 受像素处理限制时，先对照 URP Render Scale、阴影与后处理档位，再决定是否动态调节。原项目曾试过把渲染分辨率的宽高都降到约 85%，受缩放影响的渲染目标只剩约 72% 的像素。CPU 逻辑、固定分辨率的阴影和其他未缩放的 Pass 仍有原来的开销。复测要观察细线、UI 文字和画面稳定性。

**开场能跑满 60 FPS，几分钟后只剩 40 FPS。** 同一段战斗循环播放，保持亮度、充电状态和环境温度尽量一致。记录刚开始和温度趋稳后的 CPU、GPU 耗时、帧时间分布和设备温控状态。能拿到频率和功耗数据时一起记，避免只凭手机摸起来热就判定降频。

- GPU 像素处理先超预算时，单独降一档 Render Scale，再试阴影和后处理。分别比较持续帧率和画质。
- 主线程脚本先超预算时，先降远处对象的更新频率。此时只拉低分辨率，画面可能变糊，帧时间却没怎么变。
- 低交互界面即使能跑满帧，也可对照降帧后的功耗。切回战斗要恢复目标帧率，画质切换留出余量，避免在两档之间来回跳。

<a id="_12"></a>
<a id="资源规范"></a>

### 3. 怎么给项目定 LOD 和资源预算

下面是旧项目的记录，方便理解当时量了哪些数。新项目先在目标机型上摆出同屏压力最大的场景，再分配角色、场景和特效各自的预算。200 个铺满全屏的粒子和 200 个小火星，绘制开销可能差得很远。

| 原项目记录 | 调整预算时量什么 |
| --- | --- |
| 角色高模约 6000 面、低模约 3000 面，主贴图 1024，低模贴图减半 | 屏幕尺寸、同屏角色数、LOD 切换和纹理清晰度 |
| 常用角色一个 SkinnedMeshRenderer，骨骼目标不超过 30 根，单网格材质预算为两个 | Animator、蒙皮、子网格 Pass 和剔除成本 |
| 同屏面数约 10 万至 30 万，粒子数目标少于 200 个 | GPU 顶点时间、粒子模拟、透明层和覆盖面积 |
| UI 背景曾使用 1024 规格，近距离反射贴图按较低分辨率配置 | 屏幕覆盖、动态缩放、反射更新频率和显存 |

<a id="device-checklist"></a>
<a id="玖-真机验收与-profiler-检查清单"></a>
<a id="拾壹-真机验收与-profiler-检查清单"></a>

## 拾贰、 真机验收与 Profiler 检查清单

如果只能拿到两台手机，我会先选最低支持档的 iPhone 和一台能代表主要用户的 Android 手机。Android 有多种图形 API 或纹理分发路径时，再补齐还没有走到的组合。

| 测试 | 每个平台都留一份记录 |
| --- | --- |
| 构建 | 提交号、Unity 版本、Build Settings、资源目录版本、图形 API、质量档位 |
| 全新安装和旧版升级 | 实际下载量、安装占用、第一次进游戏追加下载、更新后缓存大小 |
| 进入同一张地图 | 首次和再次加载时间、内存峰值、同一张纹理的尺寸和格式、画面对照 |
| 开关界面、反复切场景 | 回到相同状态后的对象数、常驻内存和未释放的依赖 |
| 固定战斗回放 | 帧时间中位数、P95、超预算次数、最慢帧原因、持续运行后的表现 |
| 角色与动画 | LOD 切换前后、足底打滑、武器挂点、离屏逻辑、蒙皮耗时 |
| 音频与视频 | 首次发声延迟、并发数、转场双路播放、视频首帧、切后台恢复和退出后的缓冲 |
| 地图与 UI | 烘焙贴图页数、地形 Pass、探针更新、字体补字、图集和临时 RT 是否还在占用 |
| 代码裁剪 | 两端发行配置下登录、反射调用、旧存档、原生插件和远程预制体是否正常 |
| [HybridCLR](#hybridclr) | 按平台和主包版本检查新 DLL 的依赖。用线上旧主包加载新 DLL 和资源，验证新增功能和回滚流程 |
| Shader 裁剪 | 各质量档的远程材质与运行时关键字能否正确显示，是否出现编译错误或变体缺失 |
| 崩溃定位 | iOS 归档和 dSYM、Android 对应 ABI 的原生符号能否匹配本次发布 |

回到开头那场战斗。进地图卡一下，把加载和实例化分开计时。几百个单位同时找目标，比较分帧前后最慢的几帧。技能铺满屏幕，先关掉一层烟雾，再看 GPU 时间。如果这三处都调过，最后还要把它们放回同一场战斗，连续跑到手机温度趋稳，再用原来的预算验收。
