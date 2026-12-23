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

**程序优化我一般先问这几个问题。**

- 这件事一定要做吗？背包有一万条数据，眼前能看到的只有十来条，格子可以滚动复用。
- 一定要每帧做吗？数据变了再更新，远处单位降低检查频率，定时任务错开执行。
- 一定要在这一帧做完吗？第一次使用会卡的资源提前预热，剩下能等的工作[分帧处理](#frame-slicing)。大量独立计算再试 [Job 和 Burst](#job-system)。
- 哪些工作做过一遍就能复用？反复生成的物体用[对象池](#object-pool)，临时集合用[集合池](#collection-pool)，反复加载的资源按需[缓存](#resource-cache)。聊天列表里已经算过的行高，内容和排版没变时可以直接用。

改完回到同一台手机上，看最慢一帧缩短了多少，操作有没有变迟，内存多留了多少。

[按现象查找](#problem-index) · [帧时间预算](#profiling-workflow) · [CPU](#cpu-settings) · [GPU](#gpu-settings) · [Draw Call 清单](#drawcall) · [内存和 GC](#memory-settings) · [资源导入](#resource-settings) · [打包与裁剪](#build-settings) · [UI 和功耗](#mobile-settings)

<a id="problem-index"></a>

**按现象查找**

| 遇到的问题 | 先从这里查 |
| --- | --- |
| 战斗掉帧，分不清谁在等谁 | [Profiler 时间线](#profiler-tools) · [绘制提交](#drawcall) · [像素覆盖](#gpu-pixels) |
| 刷怪、进地图或清场时突然卡一帧 | [长帧排查](#frame-spikes) · [分帧创建和回收](#frame-slicing) · [异步实例化](#async-instantiate) |
| 子弹、特效已经放进池里，齐射时还卡 | [对象池预热和激活](#object-pool) · [特效开销](#effect-assets) |
| 滑列表卡，关界面后内存不降 | [Canvas 重建](#ugui-optimization) · [内存快照](#memory) · [句柄释放](#handle-release) |
| 头像重复下载，缓存越用越大 | [请求合并和缓存淘汰](#resource-cache) · [列表复用](#scroll-reuse) |
| 截图或存档时卡一下 | [GPU 回读](#gpu-readback) · [存档写盘](#save-game) |
| 同屏单位多，隔一会儿卡一下 | [索敌分格](#target-grid) · [Job 等待](#job-system) · [寻路](#navigation) · [网络派发](#network-cost) |
| Draw 很多，或合批后帧率没变 | [Draw Call 清单](#drawcall) · [GPU 六组对照](#gpu-diagnosis) · [URP 设置](#urp-cost) |
| GC.Alloc 很多，换写法有没有用 | [原项目的 GC 实验](#gc-experiments) · [C# 旧经验对照](#csharp-tips) |
| 包很小，纹理加载后却很大 | [1024² 实测](#texture-test) · [CPU 解压](#texture-cpu) · [Alpha 分离](#split-alpha) |
| 同一张图，只有 Android 发糊 | [导入与 Mipmap](#texture-usage) · [格式分发](#android-tct) |
| 同屏角色掉帧、动作抖动 | [模型和 LOD](#model-assets) · [动作导入](#animation-assets) · [动画和蒙皮](#animation-runtime) |
| 第一次播声音慢半拍、视频黑屏 | [音频](#audio-assets) · [视频](#video-assets) |
| 进地图慢、切场景闪退 | [异步加载和激活](#startup) · [峰值](#memory-peak) · [场景资源](#scene-assets) |
| 资源重复下载，或者发行包才报错 | [依赖](#bundle-layout) · [反射](#preserve-code) · [材质变粉](#shader-stripping) |
| 新主包能跑，旧主包热更新后报错 | [两种裁剪](#code-stripping) · [HybridCLR 兼容性检查](#hybridclr) |
| 运行一会儿才掉帧 | [帧间隔](#frame-pacing) · [持续性能](#sustained) · [真机验收](#device-checklist) |

<a id="cpu-settings"></a>

### 1. CPU，先看哪条线程忙

- [**脚本**](#cpu-hotspots)　降低远处单位的查询频率，把同一帧的工作错开。筛选后仍有大量独立计算，再测 [Job System 和 Burst](#job-system)。
- [**批量创建**](#frame-slicing)　优先创建当前要用的对象，其他按数量或时间分帧。把创建、激活和回收的开销分开看。
- [**物理模拟**](#physics)　用 Layer Collision Matrix 排除无关碰撞，射线指定 LayerMask。先数一帧补做了几次物理模拟，再决定要不要改 Fixed Timestep。
- [**渲染线程**](#drawcall)　按清单检查材质、绘制顺序和额外 Pass。用 Frame Debugger 确认合批结果，再看渲染线程省了多少毫秒。
- [**动画**](#animation-runtime)　先分开测 Animator 求值、骨骼写入和蒙皮。近处保留必要的 IK，远处先简化表现，离屏后检查根运动和事件。
- [**AI 和寻路**](#navigation)　先缩小[索敌范围](#target-grid)，再错开远处单位的检查。路径正在计算时避免每帧重发同一目的地。
- [**网络**](#network-cost)　收包、解码、派发和表现分开计时。复用接收缓冲，能合并的 UI 变化每帧只刷新一次。

<a id="gpu-settings"></a>

### 2. GPU，先看画了多少东西

- [**网格**](#occlusion-culling)　远处用低 LOD，室内多房间试遮挡剔除。主相机和阴影贴图分别看，避免只省了颜色 Pass。
- [**像素**](#gpu-pixels)　固定镜头关掉一层大面积透明特效，或单独调低 Render Scale。前者有效就先减透明覆盖，后者有效再查全屏后处理和带宽。
- [**光照和 Shader**](#urp-cost)　先缩短实时阴影距离，核对 HDR、MSAA、深度纹理和不透明纹理的使用者。遮罩能共用采样条件时合并通道，颜色运算可对照 `half` 精度。
- [**带宽**](#gpu-bandwidth)　检查全屏复制、临时 RT 和 MSAA Resolve。模糊先降采样，对照清晰度与 GPU 时间。

<a id="memory-settings"></a>

### 3. 内存和 GC，分开看峰值、常驻和分配

- [**切场景**](#memory-peak)　先释放旧场景独占资源，错开大文件解压和新场景实例化。用连续曲线找峰值。
- [**关界面**](#memory)　反复开关后回到相同状态，比对快照中的对象数量，沿引用找事件、对象池、图集和 Addressables 句柄。
- [**每帧分配**](#managed-gc)　打开 GC.Alloc 调用栈，优先去掉高频的临时数组、字符串和装箱。通常保留 **Use Incremental GC**，再看回收是否仍造成长帧。
- [**C# 热点**](#csharp-tips)　复用高频列表、缓存组件和属性 ID。用 CPU 时间验证查找成本，用 GC.Alloc 验证临时分配。
- [**加载**](#startup)　冷启动、首进和重进分开计时。预载首屏实际要用的依赖，错开实例化、激活、纹理上传和首次绘制。

<a id="resource-settings"></a>

### 4. 资源导入，按用途选配置

[模型和动画](#model-settings) · [音频和视频](#media-settings) · [纹理、界面和场景](#other-settings)

<a id="model-settings"></a>

| 模型动画 | 推荐设置与取舍 |
| --- | --- |
| [静态模型](#model-assets) | 只用来渲染时，关闭 **Read/Write Enabled**。没有动作和变形就关 **Import Animation** 和 **Import BlendShapes**。运行时需要读写顶点或合并网格时保留可读数据。 |
| [网格压缩](#model-assets) | 想减包体，**Mesh Compression** 从 Low 试起，再比较 Medium 的轮廓和 UV 接缝。想省顶点带宽，先将它设为 Off，再对符合条件的静态网格试 **Vertex Compression**。 |
| [远处角色](#animation-runtime) | 用 **LOD Group** 切换低模。远景角色可将 Rig → **Skin Weights** 设为 Custom，把每个顶点的骨骼影响数上限从 4 降到 2，检查肩、肘和膝盖的变形。 |
| [动作导入](#animation-assets) | Animation 页签中，Generic、Humanoid 先试 **Optimal**，Legacy 先试 **Keyframe Reduction**。和未压缩动作对照，看脚底是否打滑、武器末端是否抖动。出现偏差时分别调小 Position Error 和 Rotation Error 复测。 |
| [Animator](#animation-runtime) | 纯展示角色的 **Culling Mode** 可选 **Cull Completely**，关闭蒙皮网格的 **Update When Offscreen**。依赖根运动、动画事件或骨骼碰撞的角色先保留更新。开启 **Optimize Game Object** 时记得暴露武器挂点。 |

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
- [**帧间隔**](#frame-pacing)　平均 FPS 看着正常、滑动仍有顿挫，先对照实际呈现间隔。Android 检查 Optimized Frame Pacing，iOS 检查 ProMotion 和当前刷新率。

<a id="profiling-workflow"></a>
<a id="_1"></a>
<a id="基本优化"></a>
<a id="壹-帧时间预算与-profiler-排查"></a>
<a id="肆-帧时间预算与-profiler-排查"></a>
<a id="profiler"></a>
<a id="贰-帧时间预算与-profiler-排查"></a>

## 贰、 一帧有多少时间，CPU 和 GPU 怎样配合

### 1. 先定场景和预算

30、60、90、120 FPS 每帧分别约有 **33.33、16.67、11.11、8.33 ms**。想稳定在 60 FPS，平时 12 ms、每次放技能突然到 80 ms，玩家还是会觉得卡。

先固定机型、图形 API、画质、分辨率和帧率目标。同一场战斗按相同的时间放技能。记录帧时间中位数、P95、最慢几帧和超过预算的次数。P95 为 20 ms 表示约 95% 的帧在 20 ms 内完成，偶尔出现的 80 ms 仍要单独看。首次进入、缓存命中、连续运行一段时间要分开记。

### 2. CPU 和 GPU 怎么分工

玩家点下技能，主线程处理输入、判断能不能放技能，接着生成特效、更新动画、准备这次渲染。启用多线程渲染时，渲染线程还要处理绘制命令。动画、剔除等工作的一部分可以分到工作线程。最后 GPU 画出图像，等显示系统把这一帧送到屏幕上。

![主线程发起索敌后，独立的更新可以与工作线程重叠，使用查询结果时再汇合](image/unity性能优化总结/frame-work.svg)

上图跟着一次输入看依赖关系。实际运行中，CPU 可能已经开始准备下一帧，GPU 还在画上一帧。

CPU 和 GPU 通常流水并行。主线程 10 ms、渲染线程 6 ms、GPU 12 ms，不能相加得出这帧花了 28 ms。先在 Timeline 看线程何时工作、何时等待，再对齐 GPU 帧和显示同步。比如锁在 60 FPS 时，优化后画面依然是 60 FPS，主线程可能多出了几毫秒空闲。对比同一段脚本的耗时、等待时间和超预算帧数，才能看到差别。

**如果能省出 3 ms，改哪里更划算？** 假设目标是 60 FPS，主线程实际工作 9 ms，渲染线程工作 6 ms，GPU 持续要画 19 ms。把主线程改到 6 ms，GPU 这边仍然超预算。若关掉一层扭曲特效后 GPU 降到 16 ms，再去看呈现间隔有没有稳定下来。反过来，若主线程索敌就花掉 19 ms，先把分辨率调低通常帮不上忙。

这里的数字用来说明判断过程。CPU 受限（CPU Bound）时，还要看主线程在自己算、等工作线程，还是被渲染线程拖住。GPU 受限（GPU Bound）时，几何、片元计算和内存带宽都有可能成为瓶颈。

### 3. 用 P50、P95、P99 看同一场战斗

我一般把进地图、第一波技能和稳定战斗分开统计。比如记录了 1,000 帧，按耗时从短到长排列，用向上取整的排名法，P50、P95、P99 分别取第 500、950、990 帧的值。最慢的 10 帧仍然可能全部落在 P99 之外。

有一种情况很容易漏掉。假设 999 帧各用 16 ms，打开背包那一帧用了 100 ms，三个分位数都是 16 ms。这时候还得记下**哪帧超了预算，玩家当时在做什么**。长帧集中在第一次打开，和每次滑动都发生，排查方向完全不同。

给项目定预算时，先在最低支持档和主力机型上各录一遍。30 FPS 档每帧约 33.33 ms，60 FPS 档约 16.67 ms。分别给主线程、渲染线程和 GPU 留出余量，另记战斗峰值内存、首次可操作时间。不同线程能并行的部分不要重复扣预算。

<a id="profiler-tools"></a>

## 叁、 用 Unity Profiler 定位长帧

<a id="unity_1"></a>
<a id="unity优化工具"></a>
<a id="2"></a>
<a id="2-在真机上取证"></a>

### 1. 用 Profiler 在真机上取证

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

[真机采样](https://docs.unity3d.com/2022.3/Documentation/Manual/profiler-profiling-applications.html) · [CPU Profiler](https://docs.unity3d.com/2022.3/Documentation/Manual/ProfilerCPU.html) · [早期项目的 Android USB 连接记录](UnityProfiler使用Android真机连接测试.md)

<a id="frame-spikes"></a>

### 2. 看 Timeline 时，先找到第一帧异常

假设每隔一会儿部队都会停顿一下。打开 CPU Usage，框出放技能前后几帧。在 Timeline 里对齐 Main Thread、Render Thread 和 Job Worker，找**哪一行先比正常帧多做了工作**。如果上一帧一次创建了 200 个对象，下一帧多跑了几次物理模拟，两帧都要看。

- `PlayerLoop`　展开它的子项，区分脚本、动画、物理、渲染和等待。
- `WaitForTargetFPS`　核对目标帧率、父样本和显示同步。锁帧时出现空闲很正常。
- `Gfx.WaitForCommands`　渲染线程在等命令，回到主线程看之前在忙什么。
- `Gfx.WaitForPresentOnGfxThread`　同时看渲染线程的 `Gfx.PresentFrame`、GPU 时间和呈现间隔。
- `JobHandle.Complete`、`WaitForJobGroupID`　沿依赖找谁调度了任务、何时需要结果，展开看当前线程有没有在帮忙执行 Job。
- `GC.Alloc`　打开分配调用栈，定位申请内存的代码。回收的时点另查。
- `Canvas.BuildBatch`　对照刚才改了哪些文字、图片和布局，检查重建波及的 Canvas。

换到 Hierarchy，选中异常帧和对应的线程。**Total** 包含子调用，**Self** 扣掉子调用，**Calls** 是调用次数。比如索敌总计 8 ms，自身只占 0.3 ms，先展开子项。若一次距离检查很快，却被调用了几十万次，就要回头看候选集合怎么来的。父项的 Total 已经包含子项，别再加一次。比较一段时间内的多帧数据，可以用下一节的 Profile Analyzer。

**平时很流畅，突然冒出一帧 100 ms 的巨型帧，先查什么？** 拿相邻正常帧作对照，看看异常帧多做了哪一步。

| 卡顿时机 | 先做一次对照 |
| --- | --- |
| 刷出一波怪 | 看是一次 Instantiate 很慢，还是调用次数突然增加。前者拆初始化，后者试[分批创建](#frame-slicing) |
| 每隔一秒卡一次 | 看定时器、自动保存和网络派发有没有挤在一起。把能延后的任务错开再录一次 |
| 第一次放技能 | 先载入预制体，再分别测激活和首次绘制，检查[特效和 Shader 预热](#effect-assets) |
| 退出战斗 | 分开查 OnDisable、销毁和资源卸载。保留空闲对象池做一次对照，同时记录常驻内存 |

如果多出来的是等待时间，先沿 Timeline 找出在等谁。主线程等 GPU 的时候，拆开一段无关的脚本通常帮不上忙。

### 3. 用 ProfilerMarker 把自己的代码分开看

战斗逻辑都写在一个 Update 里，看到 `ScriptRunBehaviourUpdate` 很长，具体是找目标还是给头顶血条算坐标？可以把下面的类放到项目里，将两个方法换成实际逻辑。

```csharp
using Unity.Profiling;
using UnityEngine;

public sealed class BattleSample : MonoBehaviour
{
    static readonly ProfilerMarker Find = new ProfilerMarker("Battle.FindTargets");
    static readonly ProfilerMarker Hud = new ProfilerMarker("Battle.UpdateHUD");

    void Update()
    {
        using (Find.Auto()) FindTargets();
        using (Hud.Auto()) UpdateHUD();
    }

    void FindTargets() { /* 在这里调用原来的索敌逻辑 */ }
    void UpdateHUD() { /* 在这里更新血条 */ }
}
```

在 Development Build 里录制同一段战斗，搜索 `Battle.FindTargets`。先标整批逻辑，没必要给几十万次距离计算逐一打点。异步操作要分别标发起和完成的工作段，跨帧总时长另记时间戳，别让采样范围跨过 `yield` 或 `await`。

再用 [Profile Analyzer](https://docs.unity3d.com/Packages/com.unity.performance.profile-analyzer@1.2/manual/index.html) 的 Compare 对比优化前后相同玩法区间，核对样本的调用次数、耗时和分布。如果某一帧多刷出一批怪，就把两版的刷怪时点单独对齐。先预热再比稳定帧，首次加载另测。

[ProfilerMarker.Auto](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Unity.Profiling.ProfilerMarker.Auto.html) · [PlayerLoop 执行顺序](https://docs.unity3d.com/2022.3/Documentation/Manual/ExecutionOrder.html)

### 4. 从 Unity 到系统工具，怎么选

| 想确认什么 | 工具和读数 |
| --- | --- |
| 哪段逻辑耗时、谁在等谁 | Unity Profiler 的 Timeline、Hierarchy 和分配调用栈 |
| 内存涨在哪里 | Memory Profiler 比对快照，再用系统工具看进程占用 |
| 这帧究竟画了哪些内容 | Frame Debugger 看事件。支持的图形 API 可用 RenderDoc 检查纹理、网格和渲染状态 |
| Android 真机为什么会停顿 | Perfetto 看线程处于运行、可运行还是阻塞状态。在支持的设备和 API 上用 Android GPU Inspector 检查 GPU |
| iOS 真机时间花在哪儿 | Instruments 的 Time Profiler、Allocations、Metal System Trace，配合 Xcode GPU Frame Capture 查看绘制资源 |

Frame Debugger 和抓帧工具方便看画面是怎样生成的。测一段战斗的稳定耗时，要退出逐条调试，再在手机上连续采样。Unity GPU 模块拿不到有效数据时，用平台工具交叉验证。

<a id="cpu-hotspots"></a>
<a id="cpu"></a>
<a id="二cpu的方面的优化"></a>
<a id="贰-cpu-热点与-update-调度"></a>
<a id="陆-cpu-热点与-update-调度"></a>
<a id="叁-cpu-热点update-调度与物理"></a>

## 肆、 CPU 优化，从 Update 调度到索敌算法

一个战斗场景里，600 个单位都要找目标。把 600 个 Update 改成一个 Update，循环里依旧让每个单位找一遍，能省多少？

回调次数少了。可要是每个单位还得看一遍另外 599 个单位，**一轮要做的 359,400 次距离判断，一次也没少。** 我会先把每次要找多少个、多久找一次、这些工作排在哪一帧分开看。

<a id="_11"></a>
<a id="程序代码优化"></a>

### 1. 减少无效更新

假设有 600 个单位每帧找一次目标，在 60 FPS 下就是每秒 36,000 次。若其中 500 个远处单位只需要每秒检查 5 次，剩余 100 个保持原来的频率，就降到每秒 8,500 次。把低频任务错开，避免每隔一段时间又集中到同一帧。战斗判定、输入和画面表现分别决定更新频率。

具体怎么错开？假设按 60 FPS 做一次对照，把 500 个远处单位分成 12 组，每帧只检查一组。这样每帧只多查 41 或 42 个单位。如果每隔 12 帧一起查 500 个，每秒总数相同，最慢那一帧却差很多。帧率会变，正式逻辑若要求每 0.2 秒检查一次，应按游戏时间调度，把首次检查的时间也错开。

<a id="target-grid"></a>

### 2. 600 个单位怎样缩小索敌范围

让 600 个单位站成 30 列、20 行，相邻单位间隔 3 米。每个单位找出 6 米以内的所有其他单位，刚好 6 米也算。先只考虑 XZ 平面上的点，忽略阵营、碰撞半径和障碍物。

在地面上划出边长 6 米的格子。单位按当前位置登记到一个格子里。查找时只看自己所在的格子和周围 8 格，再用距离平方筛一遍。为什么只查这 9 格？只要横向或纵向的格子编号相差 2 或更多，两个点之间就隔了至少一整格，实际距离会超过 6 米。

![九宫格局部示意，示例单位排除自己后筛选 35 个候选，6 米内含边界命中 12 个](image/unity性能优化总结/target-grid.svg)

用 Unity 2022.3.62f1 自带的 Mono 跑了一次下面的 C# 计数程序。对每个单位都比较两种方法找到的目标 ID，结果一致。

| 查找方式 | 判断次数 | 命中次数 |
| --- | ---: | ---: |
| 遍历其余单位 | 359,400 | 6,704 |
| 先查周围九格 | 18,664 | 6,704 |
| 同一点查九格 | 359,400 | 359,400 |

第三行换了站位。把所有单位放在同一点，全量查找和分格查找的结果也一致。这里 A 找到 B、B 找到 A 记作两次。第二行少做了约 95% 的距离判断，建表、查格子和维护移动单位的耗时还没算进去。

<details>
<summary>展开 C# 计数程序，检查每个单位找到的目标是否完全一致</summary>

保存成 `Grid.cs`，用支持 C# 7.0 及以上的编译器和支持值元组的运行库编译成控制台程序。把两行坐标赋值都改成 0，可以复现第三行。`HashSet` 在这里用来检查漏查和重复命中，正式逻辑无需为每个单位临时创建一个集合。

```csharp
using System;
using System.Collections.Generic;

public static class GridTest
{
    public static void Main()
    {
        const int N = 600, R = 6;
        var x = new int[N];
        var z = new int[N];
        var grid = new Dictionary<(int, int), List<int>>();
        for (int i = 0; i < N; i++)
        {
            x[i] = i % 30 * 3;
            z[i] = i / 30 * 3;
            var key = (x[i] / R, z[i] / R);
            if (!grid.TryGetValue(key, out var cell))
                grid[key] = cell = new List<int>();
            cell.Add(i);
        }

        int full = 0, local = 0, hits = 0;
        for (int i = 0; i < N; i++)
        {
            bool Inside(int j)
            {
                int dx = x[j] - x[i], dz = z[j] - z[i];
                return dx * dx + dz * dz <= R * R;
            }
            var expected = new HashSet<int>();
            for (int j = 0; j < N; j++)
            {
                if (j == i) continue;
                full++;
                if (Inside(j)) expected.Add(j);
            }

            int cx = x[i] / R, cz = z[i] / R;
            for (int a = cx - 1; a <= cx + 1; a++)
            for (int b = cz - 1; b <= cz + 1; b++)
            {
                if (!grid.TryGetValue((a, b), out var cell)) continue;
                foreach (int j in cell)
                {
                    if (j == i) continue;
                    local++;
                    if (!Inside(j)) continue;
                    if (!expected.Remove(j)) throw new Exception("Extra hit");
                    hits++;
                }
            }
            if (expected.Count != 0) throw new Exception("Missing hit");
        }
        Console.WriteLine($"full={full}, local={local}, hits={hits}");
    }
}
```

</details>

**实际用到地图里，还得处理三个问题。**

- **负坐标和边界。** 上面的坐标都是非负整数。地图坐标可能小于零，格子编号用 `Mathf.FloorToInt(x / (float)cellSize)`。比如 −1 米在原点左边，应该落在第 −1 格。若两个数都是整数，先算 `-1 / 6` 就已经截断成 0 了。半径改成 10 米、格子仍是 6 米时，每个方向要向外查 2 格，即 `Mathf.CeilToInt(10f / 6f)`。按模型边缘判定时还要计入目标半径。
- **移动和移除。** 单位跨格时更新索引，死亡、回池时移除。先更新位置再做本轮查询，避免有的角色用上一帧的位置。如果只找最近的敌人，记录最小距离平方和 ID 就够了。等距离时按固定规则选，避免遍历顺序改变战斗结果。
- **人群聚集。** 平原和城门口各测一遍。格子太大，格内候选多。太小，要访问的格子多。分布很不均匀时可对照四叉树，同时测移动时的维护成本。若筛选的结果本身就有几十万对，先确认玩法是否真的需要返回每一对。

回到上面的降频方案。每秒查 8,500 次，如果每次仍然扫 599 个单位，每秒就要做 5,091,500 次判断。空间划分减少每次的工作量，降频会改变发现敌人的时间。测试时先保持查询频率验证命中结果，再单独降频，记录敌人进入范围到角色做出反应的延迟。

### 3. Update、事件和集中调度怎么选

- **不需要每帧做的事。** 角色血量变化时才刷新数字。只有正在掉血的角色需要播血条缓动。播完就从更新列表移除，回池时取消事件订阅。
- **大量空转的脚本。** 删掉空回调。几千个脚本每帧进来第一行就 return，可以只登记当前活跃的对象。遍历中要添加、移除对象，先收集变化再统一处理，别跳过下一个对象。
- **必须持续更新的事。** 输入、跟随和战斗结算各自有时序要求。集中管理时保留原来 Update、FixedUpdate、LateUpdate 的先后关系，别把相机跟随挪到角色移动之前。
- **定时器也会集中。** 进地图时同时启动几百个每秒执行一次的计时器，每隔一秒就可能卡一下。允许相差几十毫秒的巡逻检查，可以把首次执行的时间错开。

**同一帧掉了三次血，血条要刷三次吗？** 三次伤害照常结算。如果血条只显示最终数值，第一次变化时把这个角色记到待刷新列表里，打个脏标记。后两次只改数据。等本帧结算完，统一刷新标记过的血条，再清掉标记。三条伤害飘字如果都要显示，就得分别保留。

### 4. CPU Cache、AoS 和 SoA，查距离要读哪些数据

背包按 ID 查一个道具，可以用 Dictionary。每帧遍历全部在场单位，可以用数组或预留容量的 List。只关心某个 ID 有没有登记，可以用 HashSet。用几十个元素的小集合时，也要把建表、清空和扩容的时间算进去。

假设一个角色的结构体里有位置、朝向、血量、动画状态和技能数据。把一排这样的结构体放到数组里叫 **AoS**。如果只做距离检查，每次读位置都要跨过一段无关数据。把位置、阵营、存活状态分别放进数组叫 **SoA**。只遍历位置时，相邻数据更容易一起进入 CPU Cache，也方便后续批量计算。

角色是 class 时，`List<Unit>` 连续存的是引用，目标对象可能分散在堆上。可以把本轮要查的位置集中写入一段连续内存，查完用 ID 回写。注意把收集位置和回写也放进采样范围。只查三五个目标时，拷贝一次的代价可能更大。

<a id="5-transform-层级和对象池"></a>

### 5. Transform 层级和组件缓存

一个单位下面挂着模型、武器、头顶 UI 和特效。移动父节点会影响子节点的世界变换。脚本又逐个读取子节点的世界坐标，接着调整父节点，就可能重复计算。先在逻辑层算好这一帧的结果，集中更新确实变化的节点。世界坐标和旋转都变了，可以用 `SetPositionAndRotation`。

血条每帧跟随角色时，可以在绑定角色时就记下头顶挂点和相机。换模型、切相机或血条改绑另一个角色时，记得更新引用。Unity 2022.3 的 [Camera.main](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Camera-main.html) 已使用带标签对象的缓存，不必按每次都遍历整个场景来估算。

<a id="object-pool"></a>

### 6. 用了对象池，为什么齐射 100 支箭还会卡

项目里常给子弹、技能特效和伤害飘字做缓存池，用完放回去，下次取出来再用。这种复用实例的做法叫**对象池**。比如一波同时发射 100 支箭，第一次卡在 Instantiate，第二次虽然都从池里取，还是卡。把采样分成三段。

| 阶段 | 单独看什么 |
| --- | --- |
| 开战前的预热 | 分开测加载、实例化和首次激活。未激活的箭可能还没执行 Awake |
| 齐射时的激活 | 设好位置、阵营和目标再激活。查 OnEnable、粒子播放和碰撞体注册 |
| 命中后的回收 | 取消延时回调和事件订阅，清掉拖尾、命中记录及旧目标 |

脚本首次 Update 前还可能执行一次 Start。若第二波也慢，先看每次激活都要执行的 OnEnable。还有一种容易漏掉的情况，上一支箭的异步请求回来时，同一个对象已经第二次借出。可以给每次借出编个号，回调里发现编号变了就丢弃过期结果。

**要提前准备多少支？** 一分钟发了 6,000 支箭，平均每秒 100 支，每支存在 0.5 秒，均匀发射时平均约 50 支同时在场。若每秒齐射 100 支，就至少要应付 100 支同时在场。按**常见的并发峰值**留一点余量，开战前分批预热。偶尔一次需要更多，可以临时补，归还时只保留常用的数量。

用 Unity 自带的 `UnityEngine.Pool.ObjectPool<T>`，有两个参数容易弄混。

- `defaultCapacity` 只给内部集合预留位置。填 100，第一波齐射前仍可能一支箭都没创建。预热时如果每取一支就马上归还，循环 100 次也可能一直拿到同一支。可以先留住借出的实例，取够后再分批归还。
- `maxSize` 限制池里保留的**空闲对象数**。设为 100，借出 200 支时，池空了还会继续创建。全部归还后只留 100 支，多出的会调用配置的 `actionOnDestroy`。普通 Instantiate 创建的 GameObject 要在这里安排销毁。要限制同时在场的箭数，还得在发射时控制。

飘字回池时重置颜色、缩放和动画，怪物回池时清除旧目标和寻路状态。离开战斗再检查[池中实例和加载句柄](#handle-release)能否一起释放。

[Unity 2022.3 对象池示例](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Pool.ObjectPool_1.html) · [ObjectPool 源码](https://github.com/Unity-Technologies/UnityCsReference/blob/2022.3/Runtime/Export/ObjectPool/ObjectPools.cs)

<a id="frame-slicing"></a>

### 7. 同一帧要创建 300 个物体，怎样分帧处理

假设主线程平时一帧用 8 ms。进地图时还要创建 300 个装饰物，每个用 0.1 ms，就额外多出 30 ms。目标是 60 FPS，一帧总共才约 16.67 ms。能不能先让玩家动起来？

先准备出生点、地面和必要的碰撞体。剩下允许晚一点出现的装饰物排个队，镜头内的先做，远处的后做。假设这 300 个物体最终都要创建，比较下面三种做法。

| 创建方式 | 每个 0.1 ms | 每个 0.5 ms |
| --- | ---: | ---: |
| 一帧建完 | 30 ms | 150 ms |
| 每帧 30 个 | 每帧 3 ms | 每帧 15 ms |
| 每帧约 2 ms | 约 20 个 | 约 4 个 |

上表只算创建耗时，数字是假设值。**同样是每帧 30 个，换一批复杂的预制体，照样可能掉帧。** 物体开销差不多时按个数分就很简单。开销相差大时，可以按耗时来分。2 ms 只是举例，能留多少时间要看目标手机上这一帧的其他工作。

1. 每帧开始处理这批任务时，用 `Stopwatch` 或 [Time.realtimeSinceStartupAsDouble](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Time-realtimeSinceStartupAsDouble.html) 记下时间。每做完一个就检查本轮耗时，达到预算就停，下一帧接着做。`Time.deltaTime` 量不出这段循环在当前帧跑了多久。
2. 角色、装饰和 UI 都要分帧时，把它们占用的主线程时间合起来看。三个队列各用 2 ms，加起来就是 6 ms。玩家已经离开地图，没必要再建的对象就从队列中移除。
3. 实例化、绑定数据和激活也要错开。分了 10 帧创建，最后一帧统一 `SetActive(true)`，几百个 OnEnable 又挤到了一起。还要看后续的 Start、布局和首次绘制。

**一个物体就要 20 ms 怎么办？** 预算只能在两次同步调用之间检查。先看这个预制体能否把装饰、武器特效等拆出来延后初始化，再对照[异步实例化](#async-instantiate)。涉及命中和移动的逻辑、碰撞体按玩法要求及时就绪。

**清场也一样。** 战斗结束先停止伤害判定、取消订阅，让退场对象不再参与更新。若卡在大批特效的清理和销毁，把允许延后的部分分批回收。若卡在关闭整个父节点触发的 OnDisable，单独延后 Destroy 帮不上忙。切场景还要检查旧对象多留几帧会不会抬高[内存峰值](#memory-peak)。

分帧主要是把最长的那一帧缩短。总工作量可能没变，还多了排队的开销。我会一起记下最慢一帧、首次能操作的时间和全部创建完成的时间。

<a id="job-system"></a>
<a id="2_1"></a>
<a id="2-大批量计算与线程调度"></a>

## 伍、 多线程、Job System 与 Burst

### 1. 协程、Task 和 Job 各自解决什么问题

上面的地图装饰物最终都要创建。换成背包里的 300 个格子，用协程每帧创建 30 个，主线程还是得建完 300 个。若首屏只显示 12 个，做 12 个加少量缓冲，滚动时[循环复用](#scroll-reuse)就够了。

| 场景 | 可以先试什么 |
| --- | --- |
| 在主线程分几帧创建对象 | 协程。用 StartCoroutine 启动时，先在当前帧执行到第一次挂起，恢复后的代码仍要占用主线程 |
| 等待文件、网络或其他异步结果 | 用对应的异步 API。`await` 本身不会把一段计算搬到后台 |
| 一批相互独立的纯数据计算 | `Task.Run` 可交给线程池。长时间运行的专用任务才考虑自己维护 Thread 的退出、唤醒和异常处理 |
| 大量单位执行相同的计算 | 对照 Job System 和 Burst，测调度、等待、执行和回写的总成本 |

普通后台线程不要直接去改 GameObject、Transform 或 UI。先在主线程取好数据，在后台处理纯数据，回到主线程确认对象和场景仍然有效后再应用。切场景时取消不再需要的任务，已经开始的计算要主动检查取消信号。Unity 专门提供的并行接口按各自的访问规则使用。

比如后台同时算完了 30 块地形的数据，主线程在同一帧生成 30 份网格，仍然可能卡。把结果排队，优先应用玩家附近的地块，其余按[每帧预算](#frame-slicing)处理。

[Job System](https://docs.unity3d.com/2022.3/Documentation/Manual/JobSystem.html) · [Burst](https://docs.unity3d.com/Packages/com.unity.burst@1.8/manual/index.html)

### 2. 索敌改成 Job 后，为什么主线程还有一段等待

假设位置已经集中存好。先做一个简单的对照，让所有单位分别计算到同一个目标的距离平方。这个例子只演示如何划分读写范围，实际索敌还要筛选候选。

在安装了 Burst 1.8 的工程里，把下面的结构体放到脚本中。`Positions` 和 `Results` 是调用者提前分配、长度相同的 NativeArray。

```csharp
using Unity.Burst;
using Unity.Collections;
using Unity.Jobs;
using UnityEngine;

[BurstCompile]
public struct DistanceJob : IJobParallelFor
{
    [ReadOnly] public NativeArray<Vector3> Positions;
    public Vector3 Target;
    [WriteOnly] public NativeArray<float> Results;

    public void Execute(int index)
    {
        Results[index] = (Positions[index] - Target).sqrMagnitude;
    }
}
```

1. **调度。** 填好字段，调用 `var handle = job.Schedule(positions.Length, 64);`。64 是这次试验的批大小参数，线程数由调度器管理。若前一个 Job 还在写位置，把它的句柄作为依赖传给 Schedule。
2. **留出可以重叠的时间。** 先做不依赖本次结果的工作，例如更新独立的倒计时。期间不要在主线程改写输入、读取输出或释放数组。
3. **取结果。** 真正使用前调用 `handle.Complete()`，再读取结果。看 Timeline 上哪些任务和主线程同时工作，哪些来不及跑完。刚 Schedule 就 Complete 仍可能并行计算，但主线程少了与任务重叠的机会。
4. **复用和释放。** 跨帧长期复用的数组可以用 `Allocator.Persistent`，退出时完成依赖再 Dispose。短期的 `Allocator.TempJob` 要在 4 帧内释放。不要把仍被 Job 使用的数组交回池中。

如果计算只有几百次减法和乘法，单线程循环可能更快。**先比较普通循环、Job、Job 加 Burst 三组的整段耗时**，同时核对输出。切换批大小时还要观察各 Worker 有没有一条特别长的尾巴。

### 3. Burst 和 SIMD 能省在哪里

同样的运算一次处理多个数据，叫 SIMD。连续读写、循环次数明确、迭代之间没有依赖，编译器更容易生成向量指令。每次都去另一个集合里查对象，或者不同单位走完全不同的分支，收益就不一定明显。可以在 Burst Inspector 里选中对应 Job，看目标架构生成的代码，再到手机上测。

[Job 依赖](https://docs.unity3d.com/2022.3/Documentation/Manual/JobSystemJobDependencies.html) · [NativeContainer 的安全限制](https://docs.unity3d.com/2022.3/Documentation/Manual/JobSystemNativeContainer.html)

<a id="_6"></a>
<a id="物理组件"></a>
<a id="_14"></a>
<a id="模型方面"></a>
<a id="physics"></a>
<a id="3"></a>
<a id="3-物理和动画"></a>

## 陆、 物理、碰撞检测与 AI 寻路

### 1. FixedUpdate 为什么一帧跑了好几次

一帧突然变长，后面可能要在同一个渲染帧内补做多次固定步长模拟。先数 FixedUpdate 和物理模拟次数，再查碰撞体复杂度、Layer Collision Matrix 和查询的 LayerMask。增大 Fixed Timestep 会影响碰撞精度和手感，改完用快速移动的物体复测。

比如 Fixed Timestep 为 0.02 秒，物理每秒按 50 步推进。画面降到 25 FPS，平均每个渲染帧就要处理约两步。若长帧开始于加载，随后物理补算又把下一帧拖长，只看第二帧容易找错原因。先回到第一帧看是谁把时间花掉了。

**能不能把 Maximum Allowed Timestep 调得很小？** 它会限制一帧为了追赶物理而推进的时间。遇到很长的停顿，物理相对真实时间可能变慢，依赖游戏时间的计时也会受影响。做一次低帧率回放，检查投射物、角色落地和技能冷却，再决定能接受多少追赶量。

### 2. Layer Collision Matrix 和 LayerMask 各管什么

比如场上有 1,000 支箭。箭能打敌人和墙，箭之间不需要碰撞。在 **Project Settings → Physics → Layer Collision Matrix** 里关掉箭与箭的碰撞。再检查脚本发出的射线，给查询传入敌人和墙所在的 LayerMask，按玩法决定是否命中 Trigger。碰撞矩阵管哪些层之间做碰撞，查询还要声明自己想找什么。

- 箱子用 BoxCollider，球用 SphereCollider，角色可试 CapsuleCollider。静态场景轮廓复杂时单独做简化的 MeshCollider。用十几个小碰撞体拼一个形状也会增加候选对，实测再定。
- 让静止的动态刚体有机会休眠。检查脚本是不是每帧都在唤醒它们。经常移动、由脚本控制的障碍可评估运动学 Rigidbody，按物理步移动。
- 只给容易穿透的高速物体评估连续碰撞检测。每秒 100 米的子弹在 0.02 秒内能走 2 米。只查终点可能越过薄墙。直线弹道可从上次位置查到本次位置，有半径时对照 SphereCast，另测出生点已在碰撞体内的情况。

只取最近命中可以用单命中射线。需要多结果时复用 `RaycastNonAlloc` 缓冲区，返回数量等于容量时有可能没装下全部命中，结果也不保证按距离排序。需要大量独立射线再评估 RaycastCommand。[固定步长](https://docs.unity3d.com/2022.3/Documentation/Manual/TimeFrameManagement.html) · [RaycastNonAlloc](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Physics.RaycastNonAlloc.html)

**为什么移动了墙，紧接着发射线还打到旧位置？** 3D 物理关闭自动同步时，Transform 刚改完，物理世界可能还没同步。必须在下一次模拟前查到新位置，就先改完这一批，再调用一次 `Physics.SyncTransforms()` 后统一查询。把修改、同步、查询穿插在每个对象的循环里，反而会放大同步开销。

**进地图时启用一大片碰撞体也会卡。** 出生点附近的地面和墙先准备好，远处尚不可达的区域可以分批启用。用最快的移动速度和传送点复测，确保玩家到达前碰撞已经生效。

[3D 物理设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-PhysicsManager.html) · [连续碰撞检测](https://docs.unity3d.com/2022.3/Documentation/Manual/ContinuousCollisionDetection.html) · [Transform 同步](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Physics-autoSyncTransforms.html) · [最大时间步长](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Time-maximumDeltaTime.html)

<a id="navigation"></a>

### 3. 目标动了一点，整支部队都要重新算 NavMesh 路径吗

地图上 200 个单位追同一个敌人。每帧都调用一次 `SetDestination`，60 FPS 下每秒就发起了 12,000 次调用。这里统计的是调用，不能当成已算出 12,000 条完整路径。

1. 先用[范围查询](#target-grid)筛掉感知范围外的敌人。目标切换、移动超过一定距离、旧路被阻断时才发起新请求，紧急避障单独处理。
2. 给重算排队，近处参战单位优先。NavMeshAgent 的 `pathPending` 表示仍在计算，等结束后检查 `hasPath`、`pathStatus`。只有部分路径时不能把可达终点当成敌人的位置。
3. 自己做网格 A* 时，同一目的地区域可复用走廊或路点，再做局部避让。先确认单位半径、可走区域、代价和地图版本一致。桥断了、门关了，受影响的缓存要失效。

`NavMesh.CalculatePath` 是同步查询，长路径集中在一帧也会卡。复测时除了每帧的寻路耗时，还要看排队最长的单位多久才开始移动，窄门前有没有堵死。

[SetDestination](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AI.NavMeshAgent.SetDestination.html) · [CalculatePath](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AI.NavMesh.CalculatePath.html)

<a id="rendering"></a>
<a id="gpu"></a>
<a id="三gpu的优化"></a>
<a id="叁-draw-call-与-gpu-渲染"></a>
<a id="柒-draw-call-与-gpu-渲染"></a>
<a id="draw-call-gpu"></a>
<a id="肆-draw-call-与-gpu-渲染"></a>

## 柒、 GPU 渲染与 Draw Call 优化

<a id="drawcall"></a>
<a id="drawcall如何优化"></a>
<a id="1_2"></a>
<a id="1-先确定项目正在使用的绘制路径"></a>

### 1. Draw Call 与合批优化清单

| 优化方向 | 检查清单 |
| --- | --- |
| 材质与纹理 | 共用材质，检查 `Renderer.material` 副本。按用途选图集、Texture2DArray、顶点颜色或实例化属性 |
| 网格与材质槽 | 减少多余 SubMesh 和材质槽。固定且总是一起出现的零件按区域用 `Mesh.CombineMeshes` 合并 |
| 合批方式 | 静态网格检查 Static Batching，小型移动网格对照 Dynamic Batching，重复网格对照 GPU Instancing |
| CPU 提交 | 检查 SRP Batcher 兼容性、Shader 变体和 MaterialPropertyBlock。CPU 开销可能下降，Draw 数可以不变 |
| 大量实例 | 对照 `Graphics.RenderMeshInstanced` 和间接实例化绘制，检查分组边界 |
| 可见范围 | 视锥剔除、遮挡剔除、距离剔除、LOD、Billboard，检查远景的材质槽和投影 |
| Camera 与 Pass | 核对 Culling Mask，减少重复相机绘制和多余的阴影、深度、描边 Pass |
| 透明特效和 UI | 检查粒子材质、属性块、透明绘制穿插、图集页和 Canvas 边界 |
| 复测 | 在 Frame Debugger 中固定相机和 Pass，对照相邻事件与 [Batch cause](Unity-draw-call-batching.md#batch-cause)，再比较整帧 Draw Calls、Batches、SetPass Calls 和 CPU、GPU 耗时 |

[Unity Draw Call 与合批优化原理](Unity-draw-call-batching.md) · [SRP Batcher 和 GPU Instancing](../shader/SRP-Batcher-and-GPU-Instancing.md) · [世界地图合批优化实战分享](世界地图合批优化实战分享.md#hundred-vehicles)

<a id="gpu-pipeline"></a>
<a id="2_2"></a>
<a id="2-减少实际提交的网格和像素"></a>

### 2. 从 GPU 流水线看，一团烟为什么比一座房子还慢

把镜头移到烟雾跟前，模型没变，画面却开始掉帧。这个粒子只是一个四边形，始终是两个三角形。变化最大的是它从屏幕一角扩大到几乎盖住了整个屏幕。

![常规绘制经过顶点处理、光栅化与片元处理，被遮挡的片元有机会提前被拒绝](image/unity性能优化总结/gpu-pipeline.svg)

图中只画了一次常规三角形绘制的大致过程。顶点着色器处理坐标变换，光栅化确定三角形覆盖哪些采样点，片元着色器可以采样纹理、计算光照。硬件可以提前拒绝不可见片元，实际测试、写入的时机受渲染状态和 Shader 影响。一帧里可能先画几次阴影，再画场景、透明物体，最后用全屏绘制或计算着色器做后处理。

### 3. 换低模以后，GPU 要处理的顶点少了多少

做一个近景石柱，圆柱表面很平滑。镜头拉远，石柱只剩十来个像素宽，原来的细分还在。很多三角形小到只覆盖一两个像素，图元装配、光栅化仍然有成本。片元通常成组执行，为了计算纹理坐标导数，边缘还可能有不输出颜色的辅助调用。

- **先看导入后的顶点。** 同一位置遇到 UV 接缝、硬边或不同法线，可能拆成多个顶点。索引能复用属性一致的顶点，实际执行次数还受索引顺序和顶点缓存影响。用[网格数据量](#model-assets)估算读取一份数据的成本。
- **按屏幕占比切 LOD。** 远景优先保轮廓，去掉螺钉、背面零件和看不清的凹槽。分别检查主相机和阴影贴图。开交叉淡化时，两档模型可能在过渡区同时绘制。
- **更远时换画法。** Billboard 用朝向相机的面片代替树木。多角度 Impostor 可根据视角选取预先烘焙的图片。绕树转一圈，检查跳变、阴影和透明空白。有时顶点少了，填充开销反而增大。
- **先剔除看不到的。** 视锥剔除看包围盒，背面剔除看三角形朝向。把封闭模型设成 Cull Off 会让背面也参与后续处理。背面剔除发生在图元阶段，不能指望它省掉整件模型的顶点变换。

<a id="occlusion-culling"></a>

### 4. 隔着一堵墙，为什么还在画隔壁房间的家具

相机朝着墙，隔壁的桌椅也在视锥体内。视锥体剔除排除不了它们。即使深度测试挡住了桌椅的像素，CPU 也可能已经提交了绘制，GPU 也处理了顶点。房间多、走廊拐角多的地图，可以试试 Unity 内置的遮挡剔除（Occlusion Culling）。

1. **谁能挡住别人？** 给固定不动的大块实墙勾选 **Occluder Static**。会打开的门、可以拆掉的墙，别当成永久遮挡物烘焙进去。
2. **谁被挡住后可以不画？** 给固定的桌椅勾选 **Occludee Static**。移动角色可以通过 Renderer 上的 **Dynamic Occlusion** 被静态墙体遮挡。角色自身不能在这套系统里充当遮挡物。
3. 打开 **Window → Rendering → Occlusion Culling**，在 Bake 页签烘焙。选中相机，沿走廊走到门口，检查透过门窗本来能看到的物件有没有突然消失。

固定这段路线，分别开关相机的 **Occlusion Culling**。用 Frame Debugger 看主相机还画了哪些桌椅，再比较 CPU 剔除耗时和 GPU 帧时间。运行时查询可见性要花 CPU 时间，烘焙数据也要占内存。换到一眼能望到头的平原，能剔除的东西可能很少。

[遮挡剔除的开销](https://docs.unity3d.com/cn/2022.3/Manual/OcclusionCulling.html) · [烘焙与检查](https://docs.unity3d.com/cn/2022.3/Manual/occlusion-culling-getting-started.html) · [动态物体](https://docs.unity3d.com/cn/2022.3/Manual/occlusion-culling-dynamic-gameobjects.html)

<a id="_7"></a>
<a id="顶点优化减少顶点数量"></a>
<a id="overdrawoverdraw"></a>
<a id="片元优化减少片元数量减少overdrawoverdraw指的就是一个像素被绘制了多次透明物体"></a>
<a id="gpu-pixels"></a>

### 5. 透明物体一般不写深度，为什么还要做 ZTest

镜头前有一堵墙，墙后有一团烟。画完不透明物体，深度缓冲里已经有墙的深度。画烟时，常规透明材质一般采用 **ZTest LEqual、ZWrite Off**。被墙挡住的部分过不了深度测试，露出墙头的部分才参与混合。关掉深度测试，烟就可能透过墙显示出来。

再叠一团近处的烟。第一团没写入深度，两团在墙前的部分都能通过测试。常规透明绘制通常由远到近，`Blend SrcAlpha OneMinusSrcAlpha` 在默认加法下，对 RGB 做下面的运算。

**新颜色 = 当前片元颜色 × 当前片元 Alpha + 目标已有颜色 × (1 − 当前片元 Alpha)**

目标是当前写入的颜色缓冲。第一团可能与地面混合，第二团再与前面已经混合过的结果混合。即使图片四角 Alpha 为 0，覆盖到这里的片元也可能已经运行了着色器。把粒子数量从 100 个降到 50 个，若留下来的 50 个都贴近相机，开销仍可能很高。

| 对照 | 适合检查的地方 |
| --- | --- |
| 不透明物体尽量让近处先画 | 近处已写深度时，后面被挡住的片元有机会在着色前被 Early-Z 拒绝。管线还会考虑材质和状态排序 |
| 缩小粒子面片或用贴合轮廓的网格 | 去掉大面积透明空白。同时记录新增顶点和粒子模拟成本 |
| 有明确镂空边缘的树叶对照 Alpha Clip | 通过阈值的部分可配合深度写入。检查锯齿、远处闪烁、阴影边缘。`clip` 可能限制部分提前深度优化 |
| 对照深度预处理 | 多画一遍几何来减少后续昂贵的片元着色。要把新增顶点、深度读写和镂空材质采样都算进去 |

烟雾的渐变边缘要保留，直接切成 Alpha Clip 会改变画面。写自定义深度或丢弃片元时，也不能只看一个 Shader 关键字就断定所有 GPU 都关闭了 Early-Z。

[ZTest](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-ZTest.html) · [ZWrite](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-ZWrite.html) · [Blend](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-Blend.html) · [Unity 渲染顺序](../shader/Unity渲染顺序.md) · [全屏透明边框对照](#ui-overdraw)

<a id="_8"></a>
<a id="减少计算复杂度"></a>
<a id="_9"></a>
<a id="其他优化"></a>
<a id="_10"></a>
<a id="优化内存带宽"></a>
<a id="gpu-bandwidth"></a>
<a id="3-pass"></a>
<a id="3-控制光照pass-和带宽"></a>

### 6. 一张 RenderTexture 占 7.91 MiB，一秒钟要读写多少

一张 1920 × 1080 的 RGBA8 颜色缓冲，不带深度和 Mipmap，单采样，占 1920 × 1080 × 4 字节。假设有 5 个全分辨率后处理 Pass，每个像素只读一次 RGBA8，再写一次 RGBA8。

| 计算范围 | 逻辑数据量 |
| --- | ---: |
| 一张颜色缓冲 | 7.91 MiB |
| 一次全屏读和写 | 15.82 MiB |
| 一帧连续做 5 次 | 79.10 MiB |
| 每秒 60 帧 | 约 4.63 GiB/s |

两个临时目标交替读写，能减少同时存活的 RT 数量。这 5 次处理仍然要做。若中间的模糊改成宽高各一半，每张中间图约 1.98 MiB，处理的像素数只剩四分之一。最后的放大、合成以及每个像素到底采几次，还得另算。

**为什么 GPU 工具测出来的外部带宽和这个数字对不上？** 很多手机的 CPU 和 GPU 共用物理内存。采用分块渲染（Tile-Based Rendering）的 GPU 可以把屏幕分成小块，在片上处理颜色和深度。需要原有内容时可能要从外部读入（Load），后面还要用结果时可能要写回（Store）。开启 MSAA 后，把多样本颜色合成单采样结果叫 Resolve。缓存、压缩、片上复用和额外的目标切换都会影响最终流量。

拿半透明水面举例。为了看到水下的地面，水面 Shader 要读场景颜色。先检查 URP 有没有做 Copy Color。若只有远处一小片水用它，却要复制整屏，就可以拿去掉折射、同时取消这次复制的版本做对照。别忘了检查依赖同一份场景颜色的热浪和玻璃。

<a id="gpu-readback"></a>

**点分享截一张图，为什么整帧停了一下？** [ReadPixels](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Texture2D.ReadPixels.html) 把像素从 GPU 读回 CPU，通常要等 GPU 做完前面的工作。只在界面上预览时，可以直接显示 RenderTexture。确实要把图片存下来，先检查 `SystemInfo.supportsAsyncGPUReadback`，允许晚几帧拿到结果时试 [AsyncGPUReadback](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Rendering.AsyncGPUReadback.html)。

连续截图要限制未完成的请求数，读完再归还对应的临时 RT。把回读、编码 PNG 和写文件分开计时，避免把后两步的卡顿也算到 GPU 上。

<a id="gpu-diagnosis"></a>

### 7. 用六组对照缩小 GPU 瓶颈范围

每次从原画面开始，只改表里的一项。固定相机和技能播放时点，记录 GPU 毫秒数。手机拿不到对应计数器时，先把结论记为待验证的方向。

| 做一次对照 | 如果 GPU 时间明显下降 |
| --- | --- |
| Render Scale 从 1 调到 0.8 | 受影响目标的像素剩 64%。再查透明层、全屏效果和带宽 |
| 保持轮廓、深度和混合状态，换简单的片元计算 | 逐项恢复光照、纹理采样和分支，找出昂贵的部分 |
| 固定显示尺寸和材质，切到低模 | 分别测主相机与阴影，查顶点、蒙皮和小三角形 |
| 保留模拟，停画一层大面积烟雾 | 检查覆盖、叠加次数、扭曲采样和透明混合 |
| 关闭实时阴影 | 分别对照投影物体、阴影距离、级联和接收端的采样 |
| 逐个停用后处理、相机和 Renderer Feature | 查额外的全屏 Pass、颜色和深度复制、临时 RT |

比如降低分辨率后明显变快，只能说明某些随像素数量变化的工作很重。再保留分辨率，只关闭 Bloom，接着只关闭烟雾，就更容易分清时间花在了哪里。

<a id="urp-cost"></a>

## 捌、 Shader、光照、阴影与 URP 设置

### 1. Shader 里哪些计算可以少做

同一个角色，脸上的高光、盔甲反射、边缘光在角色详情页里能看得很清楚。到了大地图上，角色只剩几十个像素高。可以先关掉其中一项，看它对最终画面的贡献，再决定需不需要优化那几行运算。

| 调整点 | 怎么改，在哪里容易出问题 |
| --- | --- |
| float、half、fixed | 世界坐标、深度、大尺寸图的 UV 先保留 float。颜色、范围合适的方向量试 half。URP 的 HLSL 用 float 或 half，旧 Cg 里的 fixed 在现代平台未必有独立的低精度实现 |
| 精度转换 | Unity 不按字面量的 `h` 后缀保证半精度。需要时显式写 `half(2.0)`，检查中间表达式、生成代码和手机上的画面 |
| 数学计算 | 判断距离用平方值，固定指数的简单幂可对照乘法。用到方向才归一化，处理零向量。别把所有 pow、sin、cos 一律改成查表 |
| 顶点和片元 | 线性 UV 偏移等可在顶点阶段算好再插值。逐像素高光、归一化等非线性计算移过去，低模上容易露出差异，也会增加插值数据 |
| 分支 | 固定功能可以用静态分支，关键字组合会增加变体。动态分支要看同组线程是否走同一条路。分歧大时可能要执行两边的工作 |
| 纹理 | 查清每一层采样的用途，远景对照 Mipmap。斜视的地面可试各向异性过滤，比较清晰度和采样成本 |

[Unity HLSL 精度](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-DataTypesAndPrecision.html) · [Shader 性能](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-ShaderPerformance.html) · [变体与发行包](#shader-stripping)

<a id="shader-cost"></a>
<a id="5-shader-lod-lut"></a>
<a id="5-shader-lod通道合并和-lut-怎么用"></a>

### 2. Shader LOD、通道合并和 LUT 怎么用

**Shader LOD 会随镜头拉远自动降低吗？** 不会。比如自定义水面 Shader 写了两个 SubShader，前面是带折射的 LOD 300，后面是去掉折射的 LOD 100。两个都兼容当前管线和设备时，把这个 Shader 对象的 `maximumLOD` 设为 200，就会跳过第一套，选用第二套。

Unity 按顺序选第一个符合条件的 SubShader，所以 LOD 从高往低写。只有高档实现时，降低上限也不会自动生成简化版。`Shader.globalMaximumLOD` 会影响其他 Shader，切换画质后还要检查角色和特效。

再看水面这个例子。低档水面已经不采样场景颜色了，URP 仍可能在复制颜色缓冲。确认没有其他材质和渲染功能依赖这份数据后，再关掉低画质档的 **Opaque Texture**，用 Frame Debugger 核对复制操作是否消失。

**三张遮罩能不能只采一次？** 假设自定义 Shader 分别采样金属度、环境光遮蔽（AO）和粗糙度。三者共用 UV、分辨率和过滤方式时，可以分别放到一张图的 R、G、B 通道，关掉 **sRGB (Color Texture)**，采样一次取出三个值。若 AO 用的是第二套 UV，即使打进同一张图，也得按另一套坐标再采一次。合并后转动光源，检查压缩有没有让高光出现斑块。

**复杂计算可以提前算好吗？** 比如卡通光照用一条固定曲线把明暗映射到不同色阶。可以先把曲线存成一张 256 × 1 的查找表（LUT），用归一化到 0～1 的明暗值查表，Wrap Mode 选 Clamp。想保留硬边可以试 Point，想让色阶之间平滑过渡就试 Bilinear。存线性数值时关闭 sRGB。查表多了一次纹理采样，原来几条简单运算就能算完的效果，直接算可能更快。用同一镜头对照色阶边缘和 GPU 耗时。

[Shader LOD](https://docs.unity3d.com/cn/2022.3/Manual/SL-ShaderLOD.html) · [遮罩与查找表的线性采样](https://docs.unity3d.com/cn/2022.3/Manual/LinearRendering-LinearTextures.html)

### 3. Forward 路径下，路边的十盏灯都要投影吗

以 URP 14 Forward 为例，先看同一个物体实际受几盏灯影响。附加灯可以在同一个着色 Pass 内参与计算，开十盏灯不能直接推导出模型就画十遍。给灯开了实时阴影，还会有生成阴影贴图的工作。

1. **静态环境。** 先对照烘焙 Lightmap，移动角色用 Light Probe 接收环境光照。转动镜头检查角色经过门洞时的明暗过渡，新增贴图计入[场景资源](#scene-assets)。
2. **附加灯。** 在 URP Asset 的 Additional Lights 下对照 Disabled、Per Vertex、Per Pixel 以及 Per Object Limit。顶点很少的大块地面改成逐顶点光照，可能看不到落在面中央的小光斑。
3. **投影端。** 固定镜头先缩短主光阴影距离，再对照级联数量、贴图分辨率、远处小物体是否投影。点光源的阴影需要覆盖六个方向，局部照明可比较只照一侧的聚光灯。
4. **接收端。** 保持投影物体不变，比较硬阴影和软阴影。生成阴影贴图和在屏幕上采样阴影要分开计时。拉远镜头、移动相机，检查阴影跳变、漏光和边缘抖动。

### 4. URP 开关改了，抓一帧看看少了什么

| 设置或功能 | 先检查什么 |
| --- | --- |
| Depth Texture | 软粒子、深度雾、屏幕空间效果谁在读取。实际是复制深度还是先画 DepthOnly 或 DepthNormals，取决于路径、平台和使用时机 |
| Opaque Texture | 折射、扭曲是否依赖它。可对照降采样和关闭，看 Copy Color 与画质变化 |
| HDR、MSAA | 核对实际颜色格式、样本数、Resolve 和临时 RT。HDR 影响高亮范围，MSAA 对几何边缘有效，不能解决所有闪烁 |
| Renderer Feature | 看注入时点、请求的输入和覆盖哪些相机。停用后检查为它准备的深度、法线或颜色复制是否一起消失 |
| Camera Stack | 检查 Base 和 Overlay Camera 的可见层、清深度设置和后处理。小地图、角色预览关闭后要确认相机真的停了 |
| Bloom、景深、模糊 | 把降采样、模糊和最终合成的目标尺寸逐个列出来。先减中间层分辨率和迭代次数，检查亮边和文字 |

有两个移动端细节影响对照结果。

- 在不支持 StoreAndResolve 的移动平台上，URP 14 开启 Opaque Texture 时会忽略 MSAA 设置。关闭颜色复制后，抗锯齿可能同时恢复了。先固定实际样本数，再测复制的代价。
- 需要深度纹理不代表一定要开 Depth Priming。URP 14 中 Auto 在 Android 和 iOS 上不受支持，MSAA 和部分移动端分块延迟渲染架构也有限制。若透明阶段不用深度纹理，可在满足后续效果的前提下对照复制时机，检查颜色缓冲有没有额外存取。

[URP 14 管线设置](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/universalrp-asset.html) · [Universal Renderer](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/urp-universal-renderer.html) · [相机堆叠](https://docs.unity3d.com/Packages/com.unity.render-pipelines.universal@14.0/manual/camera-stacking.html)

<a id="animation-runtime"></a>

## 玖、 Animator、蒙皮与大规模角色

### 1. 从 Animator 到蒙皮，角色的时间花在哪里

[压缩动画曲线](#animation-assets)可以减少动作数据。一个角色从站立过渡到跑步，运行时还要判断状态、采样动作、混合姿势，把骨骼变换用于蒙皮，最后把角色画到屏幕上。先固定角色数量、动作和镜头，再分别做下面的对照。

- 动作求值　给展示角色临时换成只播一个动作的 Animator Controller，比较原来的多个 Layer、过渡和 Blend Tree。旧项目的 Legacy Animation 也要按实际播的 Clip 和混合方式测。
- IK 和挂点　逐一停用脚底 IK、瞄准、武器跟随脚本，比较动画更新和后续 Transform 访问。
- 骨骼层级　对照 Rig 的 Optimize Game Object。用 Extra Transforms to Expose 保留脚本读取的骨骼，检查挂点和换装。
- 蒙皮　保持动作不变，换低模，再单独降低每顶点骨骼影响数。骨骼总数和每个顶点参与混合的权重数是两笔开销。
- 最终绘制　保持姿势和模型不变，分别关投影、换简单材质。确认时间是否花在了多次绘制角色上。

CPU 蒙皮要在 CPU 上计算变形后的顶点，GPU 蒙皮则把相应计算交给 GPU。换了蒙皮执行位置，Animator 的状态机、动画事件、根运动等仍有自己的开销。用目标 Player 核对实际路径，比较 CPU、GPU 两边的变化。

### 2. 离屏以后还要更新 Animator 吗

离屏时，Animator 的 Cull Update Transforms 会停掉重定向、IK 和 Transform 写入，Cull Completely 会停掉整个动画更新。再检查 SkinnedMeshRenderer 的 Update When Offscreen 和 Bounds。依赖根运动、动画事件或骨骼碰撞的玩法，要验证角色离开视野后逻辑是否仍然正确。

我会让一个正在攻击的角色走出镜头，等攻击结束再回来。若伤害由动画事件触发，直接停止动画可能整次都没打出伤害。可以先把命中判定放到战斗逻辑，允许表现层跳过更新。再测试另一个相机能看见角色、角色仍需投影、武器伸出原包围盒这几种情况。

### 3. 一千个小兵怎样共用 GPUSkin 动画数据

近处主角保留完整 Animator、IK 和换装。中景部队可减少骨骼、关闭不重要的 IK，降低纯表现层刷新频率，按真实经过的动画时间选姿势。远处一队兵还看不出单兵动作时，可以直接减少展示人数。

同一批小兵反复播放有限的几段动作，可以把骨骼矩阵按帧烘焙到纹理里，实例只传动作、时间和变换，顶点着色器取矩阵计算位置。代价包括骨骼纹理、顶点采样，以及过渡、挂点、事件和包围盒要怎么处理。

[GPUSkin 的 1,000 实例对照](Unity-GPUSkin-bone-animation-texture.md#伍--1000-实例性能对比)用的是 Windows 编辑器。原生 Animator 切到烘焙动画时，求值和蒙皮方式都变了。想单看提交差异，应比较文中两组使用相同骨骼纹理的方案。手机上的收益还要在对应画质和芯片上测。

<a id="memory"></a>
<a id="_2"></a>
<a id="一内存的优化"></a>
<a id="gc"></a>
<a id="伍-内存峰值与-gc"></a>
<a id="gc-c"></a>
<a id="伍-内存峰值gc-与-c-代码优化"></a>

## 拾、 Unity 内存管理、GC 与内存泄漏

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

### 4. 已经 Destroy 了，为什么内存还没下来

还是拿背包举例。一个格子脚本里持有 Sprite，Sprite 用的是一页图集。关背包时，格子、预制体、图集有可能分别由三处代码持有。先把这几笔内存分开。

![格子池和快捷栏通过不同 Sprite 引用同一页图集，释放一处后仍可能驻留](image/unity性能优化总结/atlas-lifetime.svg)

这是一个可能的引用关系，实际要沿快照中的引用链确认。托管堆（Managed Heap）存放脚本对象和集合等数据，引擎还会为网格、材质等分配原生内存（Native Memory）。纹理、顶点缓冲和渲染目标等图形资源还要结合 Graphics Memory 的统计查看。UnityEngine.Object 在托管侧有对象，背后还可能有原生对象。销毁了原生对象后，C# 引用还可能存在。Unity 重载了与 null 的比较，判断为 null 也不能证明托管包装对象已经被回收。

- `Destroy(go)`　请求销毁这个 GameObject 和组件，通常在当前 Update 循环结束后才实际执行。共享贴图、外部事件和加载句柄另查。
- GC　回收不可达的托管对象。静态集合、事件或闭包还持有的对象仍然可达。
- `Addressables.Release`　减少这次加载的引用计数。同一个 Bundle 还有其他使用者时，依赖可能继续驻留。
- `Resources.UnloadUnusedAssets`　扫描并卸载未使用的资源，开销可能很大。不要只靠方法栈上的局部变量保活资源，扫描不会遍历脚本执行栈。
- `Dispose` 或插件释放接口　按所有权释放 NativeArray 等原生分配或插件资源，确认异步任务已经结束。

**归还对象以后，内存会降吗？** 箭放回对象池，实例还在，引用的材质和纹理也可能继续驻留。清掉池里多余的箭、销毁实例并释放对应的加载句柄后，再查还有谁在用这些资源。

**Used 降了，Reserved 为什么没降？** 一块内存用完交还给分配器，分配器可能先保留给下次使用。再申请大块连续内存时，零散的空闲块未必满足要求，仍可能继续扩容。要查碎片，先按分配器和申请大小找重复扩容的时间点。仅凭 Used 和 Reserved 差得多还不能下结论。

系统报告的 iOS 内存占用、Android PSS、Unity 追踪到的托管堆、原生内存和图形内存，统计口径有重叠，也有遗漏。进程持续涨，Unity 内部对象数却稳定，可以继续查视频解码器、原生插件和驱动分配。别把几个面板的总数直接相加。

收到 `Application.lowMemory` 时，优先清理可重建的头像缓存、退场特效池和闲置预览纹理。提前定好容量上限并测试清理后的再次打开。系统不保证会在终止进程前留够时间做一次全量清理。

[Memory Profiler](https://docs.unity3d.com/Packages/com.unity.memoryprofiler@1.1/manual/index.html) · [Destroy](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Object.Destroy.html) · [卸载未使用资源](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Resources.UnloadUnusedAssets.html) · [低内存通知](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Application-lowMemory.html)

<a id="resource-cache"></a>

### 5. 排行榜滑了几页，怎样用 LRU 清理头像缓存

排行榜里只复用了 14 个格子，来回滚了几百行，为什么头像纹理有几百张？[对象池](#object-pool)复用的是格子。给格子换一张图，上一个玩家的头像可能还留在资源缓存里。

1. **同一张图只请求一次。** 排行榜和聊天框同时要同一个头像，用资源地址和版本查缓存。已经在下载就共用这次请求，完成后分别检查两个界面是否还需要它。
2. **暂时不用的先留一会儿。** 格子滚出视口就交还它占用的那份引用，聊天框还在显示的头像继续保留。刚滚过去又滚回来，可以直接命中缓存。
3. **超过预算再淘汰。** 给头像缓存定一个内存上限，优先释放无人使用且最久没访问的条目，这就是 LRU 的一种用法。不同头像尺寸差别大时，按字节数比按张数更合适。若活跃头像就已超预算，先考虑请求缩略图。

从字典移除记录后，还要由缓存管理者释放自己持有的[加载句柄](#handle-release)，或销毁自己创建且无人使用的纹理。复测时来回滚同一段列表，再滚到新的一页，看重复请求次数和驻留内存是否符合预期。

<a id="gc-experiments"></a>
<a id="_15"></a>
<a id="具体性能优化"></a>
<a id="捌-unity-api-与-c-的-gc-实测"></a>
<a id="unity-api-c-gc"></a>
<a id="拾-unity-api-与-c-的-gc-实测"></a>

## 拾壹、 C# 程序代码优化与常见误区

下面按 Unity 2022.3 说明怎么复测。三张历史截图来自 **Unity 2021.2.16f1c1**，图中的字节数只对应当时的样本。比较 Android 和 iOS 时，在实际使用的脚本后端和目标 Player 上采样。

<a id="unity-api"></a>
<a id="默认新建对象操作的unity-api"></a>
<a id="1-每帧读取数组的代价"></a>
<a id="1_7"></a>
<a id="1-mesh"></a>
<a id="1-每帧读取-mesh-顶点数组的代价"></a>
<a id="4-mesh"></a>
<a id="4-每帧读取-mesh-顶点数组的代价"></a>

### 1. Mesh 数组和 Input.touches 会分配多少内存

![原版 Input.touches getter 为当前触点创建 Touch 数组](image/unity性能优化总结/2022-04-20-15-30-59.png)

![原版 Profiler 显示 Mesh 数组属性和 Input.touches 的 GC Alloc](image/unity性能优化总结/2022-04-20-15-53-22.png)

原截图中，`Mesh.get_vertices` 和 `Mesh.get_normals` 的采样行各显示 **320 B**，`Input.get_touches` 显示 **32 B**。这些数组属性在读取时会创建数组。旧输入系统可按 `Input.touchCount` 遍历并调用 `Input.GetTouch(i)`。需要多次读取网格数据时，可以用 `Mesh.GetVertices(List<Vector3>)`、`GetNormals(List<Vector3>)` 等重载，把数据写到复用的列表。若网格不变，也可在初始化时读取一次。

截图中的 `MeshFilter.get_mesh` 显示 **0 B GC Alloc**，读取 `mesh` 仍可能实例化原生网格。只读共享资源时先确认是否应访问 `sharedMesh`。同样，`Vector3.zero` 返回值类型，普通读取不会导致托管分配。把值传到 `object` 等边界时再检查装箱。[MeshFilter.mesh](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/MeshFilter-mesh.html)

<a id="params"></a>
<a id="方便可变参数params"></a>
<a id="2-params"></a>
<a id="2-三种-params-调用的对照"></a>
<a id="5-params"></a>
<a id="5-三种-params-调用的对照"></a>

### 2. params 参数和 Debug.LogFormat 的分配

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

| 调用 | GC Alloc | 传参方式 |
| --- | ---: | --- |
| `anyValue()` | 0 B | 截图显示调用了 `Array.Empty` |
| `anyValue` 传 6 个值 | 56 B | 调用点创建了非空 `int[]` |
| `anyValue1` 传 6 个值 | 0 B | 固定参数直接传入 |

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
<a id="6-c"></a>
<a id="6-怎样复测-c-装箱闭包与集合"></a>

### 3. C# 装箱、闭包与集合的 GC 对照

| 要验证的问题 | 对照方式 |
| --- | --- |
| struct 经接口调用是否装箱 | 对照把结构体赋给接口变量后调用，以及带 `where T : struct, IFoo` 约束的泛型调用，将转换放进采样范围 |
| enum 用作字典键是否装箱 | 预先填好字典，比较默认比较器与专用比较器的热查找，记录 Unity 版本和脚本后端 |
| foreach 是否产生分配 | 对照数组、具体 List、通过 `IEnumerable<T>` 访问同一 List 的路径，检查接口枚举是否装箱 |
| 匿名函数何时产生分配 | 对照每次创建捕获局部变量的委托、无捕获委托和复用已创建的委托，把创建和调用分别采样 |
| 集合复用能节省什么 | 对照每帧新建列表、预留容量后 Clear 再填充，并观察容量增长时的分配 |

测试前初始化容器、样本和必要的数据。给每组操作单独打标记，先预热，再重复采样。让结果被实际读取，避免空操作被优化掉。记录每组的 `GC.Alloc` 和 CPU 耗时，把首次初始化与每帧分配分开。

<a id="csharp-tips"></a>
<a id="7-c"></a>
<a id="7-旧项目里的-c-优化经验哪些还适用"></a>

### 4. 旧项目里的 C# 优化经验，哪些还适用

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

### 5. LINQ、委托和反射，少查一次还是少分配一次

把 `ContainsKey` 加下标改成 `TryGetValue`，主要省一次查找。把每帧 `ToArray()` 换成复用结果缓冲，主要省数组分配。两种改动都要核对处理结果，验证指标却不一样。

- 背包筛选　若只想知道有没有一件可穿装备，找到第一件就返回。确实需要完整列表时，再比较 LINQ 和手写循环。把创建查询、枚举、`ToList()` 分开测，延迟执行的查询可能每枚举一次就重新筛一次。
- 高频回调　反复创建捕获变量的委托时对照缓存方案。发布者长期存活，订阅者回池时要解除订阅。用匿名函数订阅要保存原委托，别新建一个去取消。
- 反射配置　配置加载时解析类型和方法，能直接调用的高频入口可用委托或生成代码。缓存也要限制范围，检查发行包的[代码裁剪](#preserve-code)。
- 集合扩容　先按常见规模设 Capacity，观察首次越过容量的帧。偶发大列表在离开场景时释放或缩容，别在每帧来回缩放。

对照 CPU 时间时让结果参与校验，例如累计命中数量和 ID。旧实验里的空方法用于观察调用点如何传参，直接拿它比较 IL2CPP 优化后的执行时间，编译器可能已经省掉了没被使用的计算。

<a id="collection-pool"></a>

### 6. 临时列表和数组什么时候用 ListPool 和 ArrayPool

每帧索敌都往同一个结果列表里写，保留一个 List，下次用之前清空就够了。多个技能临时收集目标，可以从 [ListPool](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Pool.ListPool_1.html) 借出 `List<int>`，结算用完再归还。下帧还要用的目标列表，别在本帧结束前就还掉。Unity 的对象池和集合池不保证线程安全。

收包时可以用 `System.Buffers` 里的数组池。调用 `ArrayPool<byte>.Shared.Rent(1024)` 拿到的数组可能大于 1,024 字节，还可能留着上次的内容。收到 600 字节就只解析这 600 字节。若数据交给后台解码，等最后一个使用者读完，再归还给原来的池。

<a id="save-game"></a>

### 7. 调音量或存档时卡一下，怎样减少磁盘 I/O

音量滑杆拖动时实时调整音量，松手或确认设置时再保存一次。每次值变化都调用 [PlayerPrefs.Save](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/PlayerPrefs.Save.html)，可能在拖动期间反复写盘。

大存档把收集数据、序列化和写文件分开测。先在主线程复制一份一致的存档数据，再把支持后台执行的序列化和写盘交给后台。连续触发两次保存时，按顺序写入，避免旧数据最后写完覆盖新进度。

<a id="ugui-optimization"></a>
<a id="ui"></a>
<a id="ui优化"></a>
<a id="肆-ugui-的重建输入与绘制"></a>
<a id="捌-ugui-的重建输入与绘制"></a>
<a id="ugui"></a>
<a id="陆-ugui-的重建输入与绘制"></a>

## 拾贰、 UGUI、文本、HUD 与界面优化

<a id="1_3"></a>
<a id="1-先查重建范围"></a>

### 1. 先查 Canvas 重建范围

一个倒计时每秒才变一次，先检查是不是每帧都在拼接和设置文本。缓存上次显示的秒数，相同时直接返回。再看它变化时，同一个 Canvas 中有多少内容跟着重建。

比如一键领取十件道具，十次入账都要处理。可以把变化的格子标脏，等这一批处理完再统一刷新数量和红点。若排序发生变化，重新计算一次当前可见的条目。

观察 `Canvas.BuildBatch` 和布局相关样本，按共同更新的频率划分 Canvas。高频刷新区可以拆出，过多 Canvas 也会隔开可合批的元素。地图实战中，把 23 支部队各自的 HUD Canvas 改成按名称层和图标层组织，截图记录的批次从 **46 降到 13**。这个对照测的是 Batches。[地图 HUD 案例](世界地图合批优化实战分享.md#map-hud)

**一个倒计时变化，整页 UI 都会重新生成顶点吗？** 可以先做三次对照。保留面板停掉计时器，只更新文字，再让文字同时改变父节点尺寸。下面几种工作很容易混在一起。

| 哪部分发生变化 | 怎么检查 |
| --- | --- |
| Layout Rebuild | 文字的首选宽度变了，上层 LayoutGroup 或 ContentSizeFitter 是否要重新计算尺寸和位置。倒计时可以预留最宽的显示空间 |
| Graphic Rebuild | 看哪些 Graphic 的顶点或材质变脏了。改一段文字可能只需更新这个文字的网格 |
| Canvas.BuildBatch | 看该 Canvas 要重新分析多少绘制元素。其他图片的网格没变，也可能参与批次重新组织 |
| 射线检测 | 纯展示的图片和文字关 Raycast Target。没有交互的 Canvas 可移除 GraphicRaycaster |
| GPU 绘制 | 对比背景、模糊层、遮罩和半透明弹窗叠加的范围。停止计时器后仍然可能在画这些内容 |

每秒才跳一次的倒计时，单独拆 Canvas 省下来的 CPU 时间可能很少，却让原本能一起绘制的图标分开了。反过来，几百个每帧移动的血条与静态背景放在一起，值得试着分开。前面的部队案例又把很多小 Canvas 合到一起，原因在于它们原本就差不多同时更新。

[UGUI 自动布局](https://docs.unity3d.com/Packages/com.unity.ugui@1.0/manual/UIAutoLayout.html) · [UI Profiler](https://docs.unity3d.com/2022.3/Documentation/Manual/ProfilerUI.html) · [Graphic Raycaster](https://docs.unity3d.com/Packages/com.unity.ugui@1.0/manual/script-GraphicRaycaster.html)

<a id="2_3"></a>
<a id="2-遮罩血条和飘字"></a>

### 2. 遮罩、HUD 血条和飘字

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

<a id="scroll-reuse"></a>

### 4. ScrollRect 里的一万条数据，要建一万个格子吗

假设视口高度 720，固定行高 80，行间距已经算进去了。整行能显示 9 条，滚到两行中间时会露出第 10 条。上下各留 2 条缓冲，先用 14 个格子测试就够了。

1. Content 高度按 10,000 × 80 设置。以顶部为原点，把滚动距离除以行高向下取整，再限制到有效范围。首行索引没变，通常不用重新绑定数据。
2. 只滚过一行，就把离开缓冲区的格子移到另一头。按固定行高直接算位置，避免每帧重排所有子节点。快速拖到另一页时直接重绑可见范围。
3. 头像先加载可见行，再加载缓冲行。限制同时下载的数量，快速滑动时移除已过期的排队请求。异步返回时核对格子的绑定版本和玩家 ID，过期就交还这次占用的[头像引用](#resource-cache)，别覆盖新头像。
4. 聊天内容高度不同，可以缓存行高和累计高度，用二分查找定位首行。补字或图片加载改变高度后，更新受影响的范围，保持用户正在看的消息位置。

**隐藏界面也要看剩下什么。** 只调 CanvasGroup.alpha 不会停掉脚本，交互和射线拦截要单独处理。临时隐藏可对照禁用 Canvas 组件，检查子 Canvas 和输入。长时间不用的界面再考虑停用根节点或销毁并释放资源，复测下次打开时的激活和布局成本。

<a id="texture-platforms"></a>
<a id="_5"></a>
<a id="本机堆的优化"></a>
<a id="2-纹理的磁盘大小与运行时占用"></a>
<a id="2_4"></a>
<a id="壹-同一张纹理ios-和-android-怎么配"></a>
<a id="柒-同一张纹理ios-和-android-怎么配"></a>

## 拾叁、 同一张纹理，iOS 和 Android 怎么配

一张 1024 × 1024 的贴图，用 ETC2 RGBA8 打成 LZ4 资源包，文件有 229.5 KiB。打开 Crunch 后只剩 27.8 KiB。这张渐变图的单个 LZ4 文件缩小了约 88%，为什么加载后这张纹理还是占 1 MiB？换成 ASTC 6×6，文件有 153.1 KiB，GPU 使用的纹理数据却只有 456.9 KiB。先把打包、加载和绘制分开看。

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

**为什么只用了一个图标，却多出十几 MiB？** 绘制 Sprite 时通常只采样它对应的 UV 区域，但需要加载的纹理可能是一整页图集。假设这一页是 4096² 的 ASTC 4×4，光基础层就有 16 MiB。把常驻 HUD 和偶尔打开的活动页放在一起，可能为了一个按钮让整页常驻。按一起显示、一起释放的范围拆图集，检查 Sprite Atlas 的平台页签、打包预览、页数和实际纹理尺寸。[Sprite Atlas 设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-SpriteAtlas.html)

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
<a id="捌-从-mesh-到视频常用资源怎么配"></a>

## 拾肆、 从 Mesh 到视频，常用资源怎么配

### 1. 先找 Importer 里的平台页签

假设要给低配手机做一档资源。把所有贴图的 Max Size 改小，模型面数、动作曲线和背景音乐都不会跟着变。先找这项开销是在哪一步决定的。

| 资源 | 两端配置 | 还要查哪里 |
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

| Mesh 优化 | 调什么，改完怎么验收 |
| --- | --- |
| 下载（Bundle） | Model → **Mesh Compression**。加载时要解压，比较 Bundle 大小、加载耗时、接缝和轮廓 |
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
- **几十个角色同时跑动。** 脚步和撞击声可以试听 ADPCM。复用 AudioSource 时重设位置、音量和音调。给同类音效设并发上限，优先播放玩家附近的几路脚步声。单点空间音效可试单声道，左右声道承担方向或音乐声场时保留立体声。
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
<a id="5-animationclip-怎么减关键帧animator-怎么少做更新"></a>

### 5. AnimationClip 压缩后，Animator 播出来还一样吗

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

如果动作文件小了，同屏角色还是卡，继续查[动画求值、蒙皮和离屏更新](#animation-runtime)。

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

<a id="bundle-management"></a>
<a id="陆-assetbundle加载与释放"></a>
<a id="assetbundle"></a>
<a id="拾-assetbundleaddressables-与资源加载"></a>

## 拾伍、 AssetBundle、Addressables 与资源加载

<a id="bundle-layout"></a>
<a id="3-resourcesstreamingassets-addressables"></a>
<a id="3-resourcesstreamingassets-和-addressables-放哪份"></a>

### 1. Resources、StreamingAssets 和 Addressables 放哪份

假设登录场景直接引用了一个角色预制体，预制体又引用了一张 2048 贴图。后来把这张图放进远程 Addressables 组，包体没降，更新时还要下载。先沿着登录场景的依赖找，看看本地引用有没有断开。

- **随 Player 构建的场景和 Resources** 会带入依赖。Resources 目录下的资源即使没有场景直接引用也会入包。入包和启动时全部加载是两件事。
- **StreamingAssets** 会将文件原样带进构建。把两套平台的成品视频都丢进去，两套都可能跟着走。构建前只准备目标平台的文件。需要修改的存档或配置写到 `persistentDataPath`。[StreamingAssets 读取方式](https://docs.unity3d.com/2022.3/Documentation/Manual/StreamingAssets.html)
- **AssetBundle / Addressables** 要看分组、本地或远端路径，以及隐式依赖。相同的源材质若被两个 Bundle 引用，又没单独分配，可能在两边各存一份。把它抽成共享依赖后，也要确认加载一个小图标会不会顺带引入一大包。

先在 Player 构建报告或 Editor.log 中找体积靠前的资源，再到 Preferences → Addressables 打开 Debug Build Layout，完整构建一次 Addressables。查看 `Library/com.unity.addressables/` 下的 buildlayout 报告，按资源路径、隐式依赖和 Bundle 依赖找重复项。修正后重建，对照旧包、全新安装、老版本更新三种结果。只改了一个小图标却要重下几十 MiB，通常还要检查它所在的图集页和更新的 Bundle 粒度。

[Unity AssetBundle 包体优化实践](Unity-AssetBundle-size-optimization.md) · [AssetBundle 的平台限制](https://docs.unity3d.com/2022.3/Documentation/Manual/AssetBundlesIntro.html) · [Addressables 构建报告](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/BuildLayoutReport.html) · [远端内容更新](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/RemoteContentDistribution.html)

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
| 回调很快，显示那一帧卡住 | 分开测 Instantiate、OnEnable、布局和首次渲染。背包只建可见项和缓冲，滚动时[复用格子](#scroll-reuse)。最终都要显示的场景物体再[分帧创建](#frame-slicing) |
| 退出后立即再进又要加载 | 看引用计数是否刚好归零，检查过渡期间能否短暂复用共享资源 |

边跑地图边加载下一片区域时，在真机 Profiler 里看 `Application.Integrate Assets in Background`。如果资源在主线程整合时造成长帧，可以对照调低 [Application.backgroundLoadingPriority](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Application-backgroundLoadingPriority.html)，同时记录下一片区域晚了多久才就绪。这项设置只在构建后的 Player 生效，自己写的同步创建循环仍要单独安排。

<a id="handle-release"></a>

### 3. 界面关闭后，Addressables 句柄交给谁释放

比如背包只加载一次格子预制体，滚动时复用 20 个格子。把预制体的加载句柄交给格子池管理。单个格子滚出屏幕，只归还实例。关闭背包时如果还要保留整个池，预制体和它依赖的图集也得跟着留。销毁池中实例并确认不再使用后，再释放那一次加载的句柄。

`LoadAssetAsync` 返回的句柄要有明确的释放方。用普通 `Object.Instantiate` 克隆已加载的预制体，Addressables 不会为每个克隆自动加引用。等克隆和池中对象都不再使用后，再 `Addressables.Release(handle)`。用 `Addressables.InstantiateAsync` 创建的实例，按对应方式 `ReleaseInstance`，关闭跟踪时保留实例化句柄。释放句柄后同包里还有其他资源在用，内存也可能暂时不降。[Addressables 内存管理](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/MemoryManagement.html)

<a id="startup"></a>

### 4. 进度条到 90%，为什么还要等几秒

进地图时，把计时终点放在「可以操作角色」上。场景加载回调已经执行，玩家可能还在看黑屏。冷启动要从进程启动算起，第一段 C# 代码之前的时间要靠系统工具看。应用在后台恢复、进程被杀后重启、应用内第二次进入同一张地图要分开记录。

![从点击到角色能操作，分别记录读包、激活、上传和首帧显示的时点](image/unity性能优化总结/map-loading.svg)

这个图用来选计时点。实际上传、加载和实例化可能交错，首帧也可能先用低清资源。各段的时间有重叠时，以起止时间为准。

**一种容易卡住的写法。** 先调用 `LoadSceneAsync`，把 `allowSceneActivation` 设为 false。等进度到 0.9 后再发起 `UnloadSceneAsync`，打算等旧场景卸载完才放行激活。前一个操作的 `isDone` 仍是 false，后续卸载可能就排在它后面。这样两个操作一直互相等，旧资源也还在。

可以先切到轻量过渡场景，卸掉旧场景独占资源后再加载新场景。若确实需要新旧场景同时存在，就按内存峰值定预载范围，准备好后放行激活，再处理后续卸载。Addressables 的 `activateOnLoad = false` 同样要留意这一点。

[场景激活与异步队列](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AsyncOperation-allowSceneActivation.html) · [Addressables 场景加载](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/LoadingScenes.html)

### 5. 异步加载后，纹理一定在后台上传到 GPU 吗

拿一张地图贴图举例。Unity 2022.3 的异步上传路径要求贴图关闭 Read/Write、放在 Resources 目录之外，Android 构建还要检查 Build Settings 的 LZ4 压缩条件。运行时用 `LoadImage` 从字节解码的图片会走同步上传。Mesh 另有条件，例如 BlendShapes、读写和其他模块对顶点数据的需求。

在 Profiler 看 `AsyncUploadManager.ScheduleAsyncRead`、`AsyncReadManager.ReadFile` 和 AsyncRead 线程。仅看到异步上传系统在更新，还不能确认目标纹理走了这条路径。用同一批资源单独调整 Quality 里的 Async Upload Time Slice 和 Buffer Size。时间片大，上传可能更早完成，也可能抢走当帧的时间。缓冲太小要扩容，常驻太大又占内存。

如果第一次打开背包还要卡一下，先只加载格子预制体，再分开试实例化、激活、首次绘制。字体首次补字、材质首次使用和图形管线创建都有可能集中在最后一步。只预热确认会用到的变体。在 Metal、Vulkan 上还要尽量匹配实际顶点布局和渲染状态，最后用真正的技能播放验证。

[纹理和网格上传条件](https://docs.unity3d.com/2022.3/Documentation/Manual/LoadingTextureandMeshData.html) · [Shader 预热](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/ShaderVariantCollection.WarmUp.html)

### 6. Addressables 请求还没结束，玩家已经退出

点开背包又立即关闭，异步结果仍可能在几帧以后回来。为这次打开分配一个版本号。回调先确认版本和请求状态，再把结果交给当前界面。过期请求不再更新 UI，每个手动管理的句柄有且只有一个释放方。提前 Release 不保证底层工作马上取消，尤其要避免关闭时释放一次，完成回调又释放一次。

用原生 AssetBundle 时，`Unload(false)` 保留已经加载的对象。随后重新加载同一包，旧对象还在就可能多出一份。`Unload(true)` 会卸掉从该包加载的对象，仍在使用它们的实例可能丢材质或贴图。用 Addressables 管理的包交给它处理依赖，不要再从外面手动卸一次。

[异步句柄的生命周期](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/AddressableAssetsAsyncOperationHandle.html) · [AssetBundle.Unload](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AssetBundle.Unload.html)

<a id="async-instantiate"></a>

### 7. 用了 InstantiateAsync，为什么还会卡在创建那一帧

假设地图上要摆 300 棵相同的树，树的预制体已经加载好了。下面两个接口名字很像，实际做的事情有区别。

- [Addressables.InstantiateAsync](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/api/UnityEngine.AddressableAssets.Addressables.InstantiateAsync.html) 在 Addressables 1.21 中异步加载预制体和依赖，实例化这一步同步执行。资源已就绪时，循环调用 300 次，创建工作就可能集中在这一帧。
- [Object.InstantiateAsync](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Object.InstantiateAsync.html) 从 Unity 2022.3.20f1 开始提供。拿到预制体后，可以用 `Object.InstantiateAsync(prefab, 300)` 批量创建。大部分工作可以异步执行，最后的整合和需要执行的 Awake 仍在主线程。

测第二种做法时，可以用 [AsyncInstantiateOperation.SetIntegrationTimeMS](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AsyncInstantiateOperation.SetIntegrationTimeMS.html) 调整每帧用于异步实例化整合的目标时间。这个静态设置只管整合阶段。若完成回调里又给 300 棵树一次性挂上脚本、初始化特效，这部分还得自己[分帧](#frame-slicing)。

若预制体来自 `Addressables.LoadAssetAsync`，自己用 Object 接口创建的克隆不会分别增加 Addressables 的引用计数。等创建操作结束、这些树和池里的备用实例都不再使用，再释放[原来的加载句柄](#handle-release)。

[Unity 2022.3.20f1 版本说明（Markdown 下载）](https://storage.googleapis.com/live-platform-resources-prd/templates/assets/2022_3_20f1_c77b98f121/2022_3_20f1_c77b98f121.md)

<a id="network-cost"></a>

## 拾陆、 网络消息、配置表与 GC Alloc

### 1. 一条地图消息，为什么能把主线程拖慢（Sproto 实例）

同一个位置突然刷出 300 支部队。先看是数据很晚才到，还是数据早就到了，画面过了一会儿才更新。收到完整消息时记一次时间，再分别给解压、反序列化、派发、模型创建和 HUD 刷新打标记。只看网络往返时间，很难知道最后这几步花了多久。

在以前的 [Sproto 缓冲区和协议对象池实验](Unity-Sproto-buffer-pooling.md#performance)里，同一帧解析 50 次地图初始化协议，每条有 60 个对象。下面是 Windows 编辑器中 `NetData` 样本的三组历史读数。

| 方案 | GC Alloc | NetData 耗时 |
| --- | ---: | ---: |
| 优化前 | 15.9 MB | 484.02 ms |
| 进一步共享业务字典 | 1.5 MB | 415.43 ms |
| 选择性入池，业务字典独立 | 4.8 MB | 478.46 ms |

**为什么最后用了 4.8 MB 这一版？** 共享业务字典的版本出现了业务异常。解析用的对象可以回收，业务代码还要用的数据得有自己的生命周期。最终版这次采样少分配了约 11.1 MB。每个方案只截了一帧，CPU 耗时有没有稳定下降还得重复测。

### 2. 从收包到 HUD 刷新，哪些可以合起来处理

- **读数据。** 复用接收缓冲区时，按实际有效长度解析。需要跨线程或排队使用的内容要复制，或者把整个缓冲区的使用权交给消费者，处理结束再归还。
- **派发。** 同一个单位在同一帧收到了几条绝对坐标，若只显示最终位置，可以在表现层合并刷新。增量位移、伤害、创建和销毁要按协议顺序处理，不能随意丢弃中间值。
- **显示。** 逻辑层及时更新，先创建视口内需要的模型，装饰和远景分帧补。同步记录队列长度和最早一条消息已等待多久，避免帧时间好看了，画面却越落越后。
- **跨语言。** Lua 和 C# 之间传一批位置或 ID，减少逐对象调用。还要测打包数组、字符串转换和回写的开销。[xLua 性能测试](xlua性能测试.md)

比如断线重连后，先按协议恢复战斗状态。远处部队的模型还在排队创建，下一条消息已经通知这支部队撤走，就把它从待创建列表里移除。这样既少建了一个模型，也避免玩家看到已经撤走的部队又闪现一下。

### 3. 配置表从 JSON 换成二进制，一定更省吗

假设只要查一个技能的冷却时间。启动时把所有技能的文字、特效地址和数值都解析进字典，查一次很快，代价集中在启动。可以把常用数值和多语言描述拆开，按 ID 索引。不常玩的章节可以等进入时再读。

比较两种格式时，用相同的字段、记录数和查询序列，测文件大小、首次可查时间、解析峰值、稳定后的常驻量以及重复查询耗时。还要核对默认值、精度、中文和旧版本数据。若解码后仍然逐条创建同样的对象，文件压小了，常驻内存也可能没变。[Prefab 和配置表的引用关系](#prefab-assets)

<a id="asset-loading"></a>
<a id="_13"></a>
<a id="打包和资源加载"></a>
<a id="ios-android_1"></a>
<a id="叁-ios-和-android-打包后为什么不一样"></a>
<a id="玖-ios-和-android-打包il2cpp-与代码裁剪"></a>

## 拾柒、 iOS 和 Android 打包、IL2CPP 与代码裁剪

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

<a id="mobile"></a>
<a id="柒-移动端-fps画质和发热"></a>
<a id="玖-移动端-fps画质和发热"></a>
<a id="拾壹-移动端-fps画质和发热"></a>

## 拾捌、 移动端 FPS、画质和发热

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

<a id="frame-pacing"></a>

### 4. 都是 30 FPS，为什么一个看着更抖

假设屏幕固定在 60 Hz。第一组每隔两次刷新换一帧，呈现间隔约为 33.3、33.3、33.3、33.3 ms。第二组有时隔一次，有时隔三次，间隔约为 16.7、50、16.7、50 ms。两组平均下来都约为 30 FPS，镜头匀速移动时，第二组更容易看出顿挫。

- **Android** 在 Player Settings 的 Resolution and Presentation 里对照 Optimized Frame Pacing。固定屏幕模式，用系统跟踪工具对比实际呈现间隔、长帧和输入延迟。
- **iOS** 检查 ProMotion 选项和当前设备实际给到的刷新率。分别在正常、低电量和连续战斗后复测，不要只记录脚本写入的目标 FPS。
- **输入延迟** 可以用高速摄影同时拍到手指和屏幕，从触碰到第一帧反馈数相隔几帧。游戏内从收到事件到处理完成的耗时，只覆盖其中一段。

[Android 帧节奏设置](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/PlayerSettings.Android-optimizedFramePacing.html) · [iOS Player 设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-PlayerSettingsiOS.html)

### 5. 如何按 CPU 和 GPU 负载分档，避免画质来回跳

可以先按最低支持档、主力档和高刷新率档保存几套配置。用实测结果调整初始档，再根据运行期间的情况逐级变化。以下是测试顺序。

| 观察到的现象 | 先调一项，再看哪些结果 |
| --- | --- |
| GPU 随分辨率变化明显 | 降一级 Render Scale，检查 UI 可读性、远景闪烁和 GPU 时间。运行时动态分辨率要先确认平台和目标纹理支持 |
| 大量单位出现，主线程超预算 | 减少远处单位表现更新，保留战斗结算频率，验证选中和命中反馈 |
| 持续运行后开始超预算 | 对齐设备温控状态、CPU 和 GPU 时间。确认瓶颈后减少对应负载，必要时降低帧率目标 |
| 大厅静止，画面几乎没变化 | 降低刷新频率、暂停预览相机，用相同亮度和时长比较耗电，测恢复输入的首帧 |

降档要求连续一段时间超预算，升档要求更长时间有余量。每次只动一档，切换后等它稳定，再判断下一步。进图、加载、切后台造成的一次长帧单独记录，避免它触发战斗画质反复切换。

从后台回来，再查一次当前刷新率、音视频播放状态、网络重连、准备中的资源请求和临时 RT。若进程已经被系统回收，按冷启动恢复进度。用同一段操作测恢复后的第一帧和第一次点击。

<a id="device-checklist"></a>
<a id="玖-真机验收与-profiler-检查清单"></a>
<a id="拾壹-真机验收与-profiler-检查清单"></a>
<a id="profiler_1"></a>
<a id="拾贰-真机验收与-profiler-检查清单"></a>

## 拾玖、 上线前的 iOS、Android 真机验收清单

如果只能拿到两台手机，我会先选最低支持档的 iPhone 和一台能代表主要用户的 Android 手机。Android 有多种图形 API 或纹理分发路径时，再补齐还没有走到的组合。

### 1. CPU、GPU 与内存对照表

下面这张表可以直接复制。每台手机单独填，写清楚版本、图形 API、分辨率、目标 FPS、测试时长、画质档和温控状态。两版轮换先后顺序，保持操作路线一致。没有采到的指标写「未采集」，避免把它当成 0。

| 同一段回放 | 原版 | 新版 |
| --- | --- | --- |
| 主线程、渲染线程工作时间与等待时间（ms） | — | — |
| GPU 帧时间和最慢的 Pass（ms） | — | — |
| 呈现间隔 P50 / P95 / P99、最长一帧（ms） | — | — |
| 超预算帧数、最长连续超预算帧数与总帧数 | — | — |
| 分帧任务最多积压多少项、最久等了多少 ms | — | — |
| 对象池同时借出峰值、临时新建数、退场后保留数 | — | — |
| Draw Calls、Batches、SetPass Calls、三角形数 | — | — |
| 每帧 GC Alloc、最长回收停顿（ms） | — | — |
| 进程内存峰值、返回大厅稳定值（MiB） | — | — |
| 冷启动、首进和重进地图到可操作的时间（秒） | — | — |
| 进地图到全部装饰物就绪的时间（秒） | — | — |
| 持续战斗后的 FPS、温控状态、相同时长耗电量 | — | — |
| 商店下载、安装、首进追加资源、老包更新（MiB） | — | — |
| 命中结果、输入延迟、遮挡、画质与音画同步 | — | — |

例如项目给 60 FPS 档的一段 60 秒稳定战斗定了目标，GPU 工作时间 P95 控制在 14 ms 内，给波动留点余量。改完到了 13 ms，仍有几帧切武器要停 100 ms。GPU 这一项可以达标，切武器还得单独查。这里的 14 ms 是举例，具体门槛由目标机型和玩法决定。

### 2. iOS 和 Android 上线前的回归场景

| 测试 | 每个平台都留一份记录 |
| --- | --- |
| 构建 | 提交号、Unity 版本、Build Settings、资源目录版本、图形 API、质量档位 |
| 全新安装和旧版升级 | 实际下载量、安装占用、第一次进游戏追加下载、更新后缓存大小 |
| 进入同一张地图 | 首次和再次加载时间、内存峰值、同一张纹理的尺寸和格式、画面对照 |
| 开关界面、反复切场景 | 回到相同状态后的对象数、常驻内存和未释放的依赖 |
| 固定战斗回放 | 帧时间中位数、P95、超预算次数、最慢帧原因、持续运行后的表现 |
| 连续刷怪和清场 | 第一波和第二波分别测创建、激活和回收。中途退出再进入，检查延迟回调、池中数量和资源释放 |
| 传送与断线重连 | 验证碰撞和战斗状态及时恢复，过期的表现任务已移除，队列能消化完 |
| 进后台再恢复 | 音视频、相机、网络重连、第一次交互延迟，检查低内存清理后能否重新加载 |
| 角色与动画 | LOD 切换前后、足底打滑、武器挂点、离屏逻辑、蒙皮耗时 |
| 音频与视频 | 首次发声延迟、并发数、转场双路播放、视频首帧、切后台恢复和退出后的缓冲 |
| 地图与 UI | 烘焙贴图页数、地形 Pass、探针更新、字体补字、图集和临时 RT 是否还在占用 |
| 代码裁剪 | 两端发行配置下登录、反射调用、旧存档、原生插件和远程预制体是否正常 |
| [HybridCLR](#hybridclr) | 按平台和主包版本检查新 DLL 的依赖。用线上旧主包加载新 DLL 和资源，验证新增功能和回滚流程 |
| Shader 裁剪 | 各质量档的远程材质与运行时关键字能否正确显示，是否出现编译错误或变体缺失 |
| 崩溃定位 | iOS 归档和 dSYM、Android 对应 ABI 的原生符号能否匹配本次发布 |

回到开头那场战斗。进地图卡一下，把加载和实例化分开计时。几百个单位同时找目标，比较分帧前后最慢的几帧。技能铺满屏幕，先关掉一层烟雾，再看 GPU 时间。如果这三处都调过，最后还要把它们放回同一场战斗，连续跑到手机温度趋稳，再用原来的预算验收。
