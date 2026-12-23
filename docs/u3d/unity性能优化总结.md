---
title: "Unity 移动端性能优化总结——iOS 和 Android 的资源配置与真机排查"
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

# Unity 移动端性能优化总结——iOS 和 Android 的资源配置与真机排查

美术给了一张 2048 × 2048 的 PNG，才 78 KiB。切到 Android 平台导入，光纹理的第 0 级就占了 4 MiB。换个压缩格式，纹理数据少了一半多，打出来的 LZ4 资源包反而更大了。哪里配错了？

这张图经历了三次不同的处理。PNG 用来存源图，ASTC 或 ETC2 决定 GPU 怎么存这张纹理，LZ4 再把资源包压小，方便存储和传输。

先记住一句话，**下载时看包，加载时看峰值，显示时看实际使用的资源和每帧耗时。** 三个阶段量的是不同的东西。

| 遇到的问题 | 先从这里查 |
| --- | --- |
| 同一张图，iOS 清楚，Android 发糊或者内存很大 | [平台格式与导入实测](#texture-platforms) · [图集和 Mipmap](#texture-usage) |
| 角色太大、动作抖、第一次播声音卡一下 | [模型、动画、音频与视频](#other-assets) |
| 安装包变大，热更新又下载了一份 | [两端打包与资源依赖](#asset-loading) |
| 进地图慢、切场景闪退、关界面内存不降 | [加载过程](#loading-stages) · [内存快照](#memory) |
| 战斗掉帧、滑列表卡、运行一会儿才卡 | [真机定位](#profiling-workflow) · [CPU](#cpu-hotspots) · [GPU](#rendering) · [UGUI](#ugui-optimization) · [发热](#mobile) |
| Profiler 中经常出现 GC.Alloc | [原项目的 GC 实验](#gc-experiments) |

本文的导入和 AssetBundle 对照用 **Unity 6.3 LTS（6000.3.29f1）**，渲染以 URP Forward 为例。使用 Unity 2022.3 的项目，构建入口看 Build Settings，Unity 6 用 Build Profiles。文中会把编辑器实验、旧项目截图和需要在手机上验证的内容分开说明。

<a id="texture-platforms"></a>
<a id="_5"></a>
<a id="本机堆的优化"></a>
<a id="2-纹理的磁盘大小与运行时占用"></a>
<a id="2_4"></a>

## 壹、 同一张纹理，iOS 和 Android 怎么配

### 1. 选 ASTC 还是 ETC2

先看普通颜色贴图，包括带透明度的 UI。这里讨论的是常规动态范围（LDR）的图片。两端可以使用同一份源图，格式怎么选取决于最低支持的设备和资源怎么发给玩家。

| 发布方式 | 建议先这样配 | 为什么 |
| --- | --- | --- |
| iOS，Unity 6.3 支持范围内的 iPhone、iPad | 普通彩色贴图先试 ASTC 6×6 | 这版 Unity 的设备要求从 A8 起，已支持 ASTC LDR，无需沿用早期项目的 PVRTC 方案 |
| Android，目标设备都验证过支持 ASTC LDR | 可以和 iOS 共用 ASTC 规格 | 同一分辨率和块大小下，两端纹理数据量相同 |
| Android，只发一份 APK 或一套远端资源，需覆盖不支持 ASTC 的设备 | 以支持 ETC2 的设备为范围，无 Alpha 试 ETC2 RGB，有渐变透明试 ETC2 RGBA8 | ETC2 是 OpenGL ES 3.0 的标准能力，兼容范围较广 |
| Android，通过 Google Play 分发多种格式 | AAB 配置 ETC2 兜底，再加 ASTC | Google Play 可按设备能力下发对应的纹理资源 |

**最容易算错的是回退。** 假如 Android 手机上不支持这张 ASTC LDR 纹理，Unity 可能在加载时把它解压成 RGBA32。2048² 的 ASTC 6×6 基础层原来约 1.78 MiB，展开后就是 16 MiB，还多了一次解压。自己下发资源时，先用 `SystemInfo.SupportsTextureFormat(TextureFormat.ASTC_6x6)` 判断，再选对应的资源目录。

高动态范围（HDR）的天空盒、反射探针要单独检查格式支持，能用 ASTC LDR 的设备未必能用 ASTC HDR。也不要把以前 PVRTC 的尺寸要求套到所有格式上。

[Unity 6.3 系统要求](https://docs.unity3d.com/6000.3/Documentation/Manual/system-requirements.html) · [Apple GPU 能力表](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf) · [Unity 分平台选格式](https://docs.unity3d.com/6000.3/Documentation/Manual/texture-choose-format-by-platform.html)

<a id="texture-test"></a>

### 2. 实测 PNG、纹理数据和资源包各占多少

用 RGBA32 做一张容易复现的渐变图。宽高都是 2048，红色和 Alpha 从左往右递增，绿色从下往上递增，蓝色固定为 128。每 8 个像素增加一级，8 位颜色刚好从 0 变到 255。用 `EncodeToPNG()` 保存，文件共 **79,415 字节**。这种图有大量重复数据，特别容易被压缩。

在 Texture Importer 中选择 Default 类型，保留源 Alpha，Max Size 设为 2048。先在 iOS 页签勾选 Override，指定 ASTC 6×6，再到 Android 页签指定 ETC2 RGBA8。切换到对应的构建平台，分别关掉和打开 Generate Mipmaps，重新导入。第 0 级就是原始分辨率的那一层，接下来每级宽高各减半，直到 1 × 1。

| 构建目标与本次手动指定的格式 | 只保留第 0 级 | 含完整 12 级 Mipmap |
| --- | ---: | ---: |
| iOS，ASTC 6×6 | 1,871,424 B | 2,497,712 B |
| Android，ETC2 RGBA8 | 4,194,304 B | 5,592,432 B |

这一步为了读出数据临时打开了 Read/Write。在编辑器脚本里拿到重新导入的 `Texture2D` 后可以这样打印。

```csharp
static void PrintTexture(UnityEngine.Texture2D tex)
{
    if (!tex.isReadable) return;
    int first = tex.GetPixelData<byte>(0).Length;
    int total = tex.GetRawTextureData<byte>().Length;
    UnityEngine.Debug.Log($"{tex.name} {tex.width}x{tex.height} {tex.format} " +
                          $"mips={tex.mipmapCount}, level0={first} B, all={total} B");
}
```

读到的是 **CPU 可读副本中的纹理数据长度**。它可以用来核对压缩块的计算结果。真机实际占用还要考虑驱动对齐、驻留层级、格式回退和可读副本等因素。不要为了在线上统计内存给所有贴图打开 Read/Write。[GetPixelData](https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Texture2D.GetPixelData.html) · [GetRawTextureData](https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Texture2D.GetRawTextureData.html)

**再打一次资源包。** 关闭 Read/Write 和 Mipmap，只把这张图放进一个 AssetBundle。iOS 和 Android 各自都打 ASTC 和 ETC2 两版，改变外层压缩方式。这次两端相同格式的文件长度一致。下表只统计单个 Bundle，不含 manifest。

| 纹理格式 | Bundle 不压缩 | LZ4 | LZMA |
| --- | ---: | ---: | ---: |
| ASTC 6×6 | 1,876,144 B | 631,747 B | 79,552 B |
| ETC2 RGBA8 | 4,199,024 B | 346,156 B | 80,659 B |

看 LZ4 这一列，ETC2 的文件反而更小。外层压缩能省多少，取决于这批数据中有多少重复内容。还原 Bundle 后，ETC2 的基础层依然是 4 MiB。换成一张细节丰富的角色贴图，文件大小的关系还可能变。**如果目标是降低下载量，就拿实际的美术资源打包比较。**

复测时用 `BuildPipeline.BuildAssetBundles`，三列依次用 `UncompressedAssetBundle`、`ChunkBasedCompression` 和默认压缩（`None`），分别输出到空目录。这里的 `None` 指没有指定额外选项，默认会用 LZMA。[AssetBundle 压缩格式](https://docs.unity3d.com/6000.3/Documentation/Manual/assetbundles-compression-format.html)

### 3. ASTC 里的 4×4、6×6 和 8×8 是什么意思

ASTC 每块占 **16 字节**。4×4 是用这 16 字节描述 16 个像素，8×8 则要描述 64 个。块越大，数据量越小，细节越容易损失。边缘不足一块的地方仍按整块算。

拿刚才的 2048² 贴图举例。每行需要的块数为 2048 ÷ 6 向上取整，得到 342。整个基础层就是 **342 × 342 × 16 = 1,871,424 字节**。每个 Mip 级别也要分别向上取整后再求和。

| 格式 | 每像素平均位数 | 2048² 基础层 | 1024² 基础层 |
| --- | ---: | ---: | ---: |
| RGBA32 | 32 | 16 MiB | 4 MiB |
| ETC2 RGB | 4 | 2 MiB | 0.5 MiB |
| ETC2 RGBA8 | 8 | 4 MiB | 1 MiB |
| ASTC 4×4 | 8 | 4 MiB | 1 MiB |
| ASTC 6×6 | 约 3.56 | 约 1.78 MiB | 约 0.45 MiB |
| ASTC 8×8 | 2 | 1 MiB | 0.25 MiB |

- **去掉 Alpha 一定能省一半吗？** ETC2 RGBA8 换成 ETC2 RGB 可以。ASTC 同样的块大小，RGB 和 RGBA 占用一样。先确认 Alpha 里有没有粗糙度、遮罩等数据。
- **把压缩质量从 Normal 改成 Best 呢？** 固定 ASTC 块大小和尺寸后，编码器可以花更多时间找更合适的结果，每块仍是 16 字节。
- **Crunch 能再省显存吗？** 它给支持的 DXT、ETC 系列格式增加一层存储压缩，加载时还原为对应的块格式。它不能叠加到 ASTC 上，使用时要测加载时间。[GPU 纹理格式表](https://docs.unity3d.com/6000.3/Documentation/Manual/texture-formats-reference.html)

<a id="texture-usage"></a>

### 4. 角色、场景和 UI 分别怎么调

| 用途 | 起步配置 | 放到实际画面里看什么 |
| --- | --- | --- |
| 角色脸部、带细线的图标 | ASTC 4×4 或 5×5，对照 6×6 | 眼睛、发丝、描边、透明边缘有没有色块 |
| 场景颜色贴图 | 先试 ASTC 6×6，远景对比 8×8 | 拉远和移动镜头时，地面是否闪烁 |
| 法线 | 设为 Normal map，用 4×4 或 5×5 做对照 | 转动光源看高光断层和接缝 |
| 金属度、粗糙度、AO 等数据图 | 按线性数据采样，关闭 sRGB | 暗部和高光是否变了，合并通道后能否共用 UV 和分辨率 |
| 大面积渐变、半透明特效 | 对比小块 ASTC 和未压缩参考图 | 色带、暗边以及叠加多层后的效果 |

这些是试验起点。若角色在屏幕上最多只有几百像素高，先对照 2048 和 1024 两档。边长减半，基础层通常只剩四分之一，往往比来回调压缩质量更管用。

**Mipmap 什么时候关？** 一张大尺寸二维纹理带完整层级，通常多占约三分之一的数据。地面、远近变化的角色和世界空间 UI 用小一级纹理能减少远处的闪烁和采样带宽。固定像素显示的屏幕 UI 可以先关。会明显缩小的卡牌和小地图，缩到最小时再比较一次。

**为什么只用了一个图标，却多出十几 MiB？** Sprite 打进图集后，采样的是整张图集页。假设这一页是 4096² 的 ASTC 4×4，光基础层就有 16 MiB。把常驻 HUD 和偶尔打开的活动页放在一起，可能为了一个按钮让整页常驻。按一起显示、一起释放的范围拆图集，检查 Sprite Atlas 的平台页签、打包预览、页数和实际纹理尺寸。[Sprite Atlas 设置](https://docs.unity3d.com/6000.3/Documentation/Manual/class-SpriteAtlas.html)

**同一张图只有一端发糊，按这个顺序找。**

1. 看实际绘制用的是源图、图集页，还是运行时下载后解码出来的纹理。运行时直接解码 PNG 不会自动套用项目里同名图片的导入设置。
2. 对比平台 Override 的 Max Size、Format，再核对 Build Profiles 中有没有为了加快开发构建而设置的 Asset Import Overrides。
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

[贴图导入选项](https://docs.unity3d.com/6000.3/Documentation/Manual/texture-type-default.html) · [Quality 设置](https://docs.unity3d.com/6000.3/Documentation/Manual/class-QualitySettings.html)

<a id="other-assets"></a>
<a id="3-网格动画与音频"></a>
<a id="3_1"></a>

## 贰、 模型、AudioClip 和视频怎么配

### 1. 先找 Importer 里的平台页签

项目里如果有一份 iOS 资源规范、一份 Android 资源规范，我会先把两边相同的项放回 Default，只保留确实需要覆盖的差异。否则哪天把默认采样率调低了，老资源还勾着 Override，重新打包也看不到变化。

| 资源 | iOS 和 Android 可以分别设置什么 | 两端共用或需要另行处理什么 |
| --- | --- | --- |
| Texture、Sprite Atlas | 各自平台页签的 Max Size、Format、压缩设置 | 源图的用途、色彩空间、透明通道含义。图集要单独检查 |
| AudioClip | Load Type、编码格式、质量、采样率等，按该平台可选项设置 | 是否混成单声道要根据声音用途决定 |
| VideoClip | 可分平台设置转码、编码和尺寸 | 直接放进 StreamingAssets 的成品视频要自己准备 |
| FBX、AnimationClip | 可用不同质量档、LOD、预制体或构建流程选择资源 | 普通 Model Importer 的网格压缩、动画误差等由同一份导入设置控制 |
| Shader、材质 | 按 Metal、Vulkan、OpenGL ES 等目标编译，检查各档位实际保留的变体 | 材质参数、运行时打开的关键字和远端依赖要一起验证 |
| 文本、配置、字体 | 可按语言和功能组织资源包 | 仅新建名叫 iOS、Android 的普通资源目录，Unity 不会自动替你二选一 |

### 2. Mesh Compression 和 Vertex Compression 有什么区别

一个角色的 FBX 从 8 MiB 压到了 3 MiB，进游戏后蒙皮还是很慢，这很正常。先看看自己改了哪一项。

- **Mesh Compression** 在模型导入时设置，主要减少序列化的网格数据。加载时要解压。调高后重点看轮廓、UV 接缝和法线误差。
- **Vertex Compression** 在 Player Settings 中配置，把符合条件的部分顶点通道改用较低精度，可能减少内存和带宽。Unity 6.3 要求目标支持 FP16，网格关闭 Read/Write 和 Mesh Compression，且不能是蒙皮网格，还要满足动态合批方面的条件。两项都拉满不会叠加收益。
- **Read/Write** 决定是否保留脚本可访问的网格数据。只渲染的静态模型可以试关。运行时改顶点、合并网格、构建部分碰撞体等操作可能需要可读数据，关掉后要在 Player 中走到相应功能。
- **每帧实际画多少** 要看 LOD、剔除、子网格、材质和 Pass。一个角色在颜色、阴影和深度阶段都参与绘制，光看建模软件里的面数很难判断成本。

角色动画先删掉没用到的片段和曲线，再逐步调整关键帧压缩误差。让角色原地站立看脚底滑动，给手挂上武器看末端抖动，最后测多人同屏时的 Animator 和蒙皮耗时。开启 Optimize Game Objects 后，还要检查脚本和挂点依赖的骨骼是否需要显式暴露。

[网格压缩](https://docs.unity3d.com/6000.3/Documentation/Manual/mesh-compression.html) · [顶点压缩的适用条件](https://docs.unity.com/en-us/engine/6000.3/manual/analysis/graphics-performance-profiling/compressing-mesh-data-optimization/configure-vertex-compression) · [骨骼动画纹理与 GPU 蒙皮](Unity-GPUSkin-bone-animation-texture.md)

### 3. AudioClip 的压缩和播放要分开看

拿一段 **2 秒、48 kHz、双声道** 的 WAV 做个对照。两个平台都选 Vorbis、Quality 0.6（脚本设置）、Compressed In Memory。只在 Android 把采样率改成 24 kHz，iOS 保留 48 kHz。切换构建目标后读回 AudioClip 的属性。

| 构建目标 | frequency | channels | samples（每声道） | length |
| --- | ---: | ---: | ---: | ---: |
| iOS | 48,000 Hz | 2 | 96,000 | 2 秒 |
| Android | 24,000 Hz | 2 | 48,000 | 2 秒 |

把设置反过来，哪个平台降采样就影响哪个平台。这里故意拉开采样率方便观察，实际项目按声音用途和听感选。降低采样率会损失高频，采样点减半也不能推出 Vorbis 文件和运行内存都减半。

| 声音 | 可以先试 | 重点观察 |
| --- | --- | --- |
| 高频点击声、很短的提示音 | 小片段用 PCM 或 ADPCM，配合 Decompress On Load | 常驻多少段，第一次点按钮声音是否及时 |
| 脚步、撞击等大量并发音效 | 对比 ADPCM 和 Vorbis，限制同类声音同时播放数量 | 高并发时的 DSP CPU、失真和听感 |
| 成批对白 | Vorbis + Compressed In Memory，按章节加载 | 播放时解码开销，切章节后能否释放 |
| 几分钟的背景音乐 | Streaming，转场时同时播两首做对照 | Streaming CPU、读取和每路流的缓冲 |

Compression Format 影响音频怎么存，Load Type 影响何时读、何时解码。长音乐如果 Decompress On Load，即使打包时压得很小，加载后也可能占一大块内存。关闭 Preload Audio Data 后，可在进入玩法前用 `LoadAudioData()` 提前加载，检查 `loadState`，避免第一次播放才等数据。空间定位的单点音效可试听 Force To Mono，背景音乐要保留需要的声场。[AudioClip 导入设置](https://docs.unity3d.com/6000.3/Documentation/Manual/class-AudioClip.html)

### 4. VideoClip、字体和配置文件

过场视频先准备一份 H.264 + AAC 的 MP4，让两端最低配置机型都跑一次。看首帧、拖动、音画同步和循环处。需要 H.265 时单独确认解码能力和实际功耗。用 VideoClip 导入可以按平台转码，成品已符合要求就避免重复有损转码。别漏算播放用的 RenderTexture 和解码缓冲。[视频格式与兼容性](https://docs.unity3d.com/6000.3/Documentation/Manual/video-sources.html)

多语言 UI 要检查 TMP 字体图集、Fallback 链和首次出现生僻字时的耗时。打开聊天窗口输入一批新字符，观察动态字体图集会增加几页。按语言拆包前确认主字体、回退字体和原始字体文件有没有被常驻界面直接引用。

旧项目的配置表里有大量相同字段。把字段名集中保存，按行或列存值，Lua 侧通过 metatable 保留按字段访问的方式。这类修改可以拿同一张表比较文件大小、解析时间、解析时峰值和最终常驻内存。若大部分内容根本不会读到，先按实际使用范围拆表。

<a id="asset-loading"></a>
<a id="_13"></a>
<a id="打包和资源加载"></a>
<a id="陆-assetbundle加载与释放"></a>
<a id="assetbundle"></a>

## 叁、 iOS 和 Android 打包后为什么不一样

<a id="build-diff"></a>

### 1. 一份工程，分别构建 Player 和资源包

同一张贴图只改一份源文件就够了。到了构建阶段，要分别确定目标平台、质量设置、图形 API 和资源输出位置。

| 核对项 | iOS | Android |
| --- | --- | --- |
| 构建产物 | 常用流程是 Unity 导出 Xcode 工程，再归档、签名和分发 | 直接生成 APK、AAB，或导出 Gradle 工程构建 |
| 图形 API 和 Shader | Metal，验证真机编译结果与首次使用 | 检查实际启用的 Vulkan、OpenGL ES 路径和运行时选择 |
| 资源包 | 用 iOS 目标构建 Bundle 和对应目录文件 | 用 Android 目标构建。自行分发多种纹理时再按格式区分 |
| 包内原始文件 | 用 `Application.streamingAssetsPath` 取得只读目录 | 返回的可能是 APK 内的 URL，通过 UnityWebRequest 读取 |
| 原生插件 | 检查 iOS 平台勾选、原生库和 framework 的链接与嵌入 | 检查 AAR、各 ABI 的 .so 和依赖，避免重复打入 |
| 玩家实际下载量 | 查看 Xcode 的 App Thinning Size Report 或 App Store Connect 对应设备数据 | 用 bundletool 针对设备生成 APK 集合，或查看 Play Console 的分发大小 |

两端都用 ASTC 也不能直接共用一份 AssetBundle。比如把同一份源资源分别构建到 `iOS/v12/` 和 `Android/v12/`，每套目录都放对应的清单和 Bundle。发布前核对 Addressables Profile 的 Build Path、Load Path 以及 Player 使用的目录地址，避免 Android 客户端读到上一版或 iOS 的清单。

AAB 包含多个设备可能用到的内容，Xcode 的归档还可能带符号等文件。拿 AAB 和整个 Xcode 工程比较，很难看出玩家多下载了什么。两端都要分开记录**首次下载、安装后占用、进游戏追加下载和缓存**。[Apple 体积报告](https://developer.apple.com/documentation/xcode/reducing-your-app-s-size) · [Android App Bundle 测试](https://developer.android.com/guide/app-bundle/test)

<a id="android-tct"></a>

### 2. Android 配了多种纹理格式，为什么还是拿到 ASTC

前面的实验为了固定结果，给单张贴图强制指定了格式。做 Google Play 多格式分发时，这个操作恰好容易让分发结果和预期不同。

1. 在 Unity 6.3 的 Android Build Profile 中启用 **Build App Bundle (Google Play)**。如果导出 Gradle 工程，检查 Export for App Bundle。
2. 打开 Android Player Settings → Other Settings → Rendering → **Texture Compression Formats**。例如第一项填 ETC2 作为默认格式，再添加 ASTC。检查 Asset Import Overrides 没有设为 Force Uncompressed。
3. 对希望跟随分发格式的纹理保留 Automatic。检查是否有平台 Override、导入脚本或者图集把最终格式写死。**单张纹理明确指定的格式优先于按设备选择的默认格式。**
4. 用 Play 内部测试轨道或 bundletool 按设备安装。进入同一个场景，核对真机图形 API、`Texture2D.graphicsFormat`、纹理尺寸和图集页。不支持 ASTC 的设备再检查加载时有没有解压和内存峰值。

开启纹理压缩定向分发后，Unity 会忽略 Android 构建设置中单独的 Texture Compression 选项。普通 APK 没有 Play 按设备选包这一步。未启用定向分发时，先看构建设置有没有覆盖 Player Settings，再看单张图的设置。

**自己 CDN 上的 Bundle 也会自动换格式吗？** 不会。可以只维护一套兼容资源，或者给 Android 另建 ETC2 和 ASTC 两套目录，启动时根据能力选择匹配的目录和清单。要一起评估多一套资源带来的构建、下载缓存和更新成本。

[Unity 6.3 的 Google Play 分发设置](https://docs.unity.com/en-us/engine/6000.3/manual/platform-specific/android/building-and-delivering/distribution/google-play#texture-compression-targeting) · [Google Play 纹理定向分发](https://developer.android.com/guide/playcore/asset-delivery/texture-compression)

### 3. Resources、StreamingAssets 和 Addressables 放哪份

假设登录场景直接引用了一个角色预制体，预制体又引用了一张 2048 贴图。后来把这张图放进远程 Addressables 组，包体没降，更新时还要下载。先沿着登录场景的依赖找，看看本地引用有没有断开。

- **随 Player 构建的场景和 Resources** 会带入依赖。Resources 目录下的资源即使没有场景直接引用也会入包。入包和启动时全部加载是两件事。
- **StreamingAssets** 会将文件原样带进构建。把两套平台的成品视频都丢进去，两套都可能跟着走。构建前只准备目标平台的文件。需要修改的存档或配置写到 `persistentDataPath`。[StreamingAssets 读取方式](https://docs.unity3d.com/6000.3/Documentation/Manual/StreamingAssets.html)
- **AssetBundle / Addressables** 要看分组、本地或远端路径，以及隐式依赖。相同的源材质若被两个 Bundle 引用，又没单独分配，可能在两边各存一份。把它抽成共享依赖后，也要确认加载一个小图标会不会顺带引入一大包。

先在 Player 构建报告或 Editor.log 中找体积靠前的资源，再打开 Addressables 的 Build Layout 查同名资源、GUID、隐式依赖和 Bundle 依赖。修正后重建，对照旧包、全新安装、老版本更新三种结果。只改了一个小图标却要重下几十 MiB，通常还要检查它所在的图集页和更新的 Bundle 粒度。

[AssetBundle 的平台限制](https://docs.unity3d.com/6000.3/Documentation/Manual/AssetBundlesIntro.html) · [Addressables 构建报告](https://docs.unity3d.com/Packages/com.unity.addressables@2.7/manual/BuildLayoutReport.html) · [远端内容更新](https://docs.unity3d.com/Packages/com.unity.addressables@2.7/manual/RemoteContentDistribution.html)

<a id="loading-stages"></a>
<a id="1-资源从什么时候加载何时释放"></a>
<a id="1_5"></a>
<a id="2-把加载过程拆开测量"></a>
<a id="2_5"></a>

### 4. AssetBundle 从下载到显示，慢在哪一步

点开背包到看见道具，先把这段时间拆开。**下载或读缓存 → 解压与反序列化 → 实例化 → 激活和布局 → 纹理上传与首次绘制**。这些工作可能重叠，分别给请求开始、加载完成、实例化完成和第一帧显示打标记。

| 对照结果 | 下一步怎么查 |
| --- | --- |
| 清缓存后慢，再进很快 | 分开测网络、校验、解压、缓存写入。LZMA 读取前要整包解压，LZ4 可按块读取 |
| 文件早就在本地，加载回调仍然很晚 | 看依赖数量、读盘、反序列化和主线程处理，检查是否反复卸了又加载 |
| 回调很快，显示那一帧卡住 | 分开测 Instantiate、OnEnable、布局、首次渲染。先只创建首屏条目，再分帧补齐 |
| 退出后立即再进又要加载 | 看引用计数是否刚好归零，检查过渡期间能否短暂复用共享资源 |

`LoadAssetAsync` 返回的句柄要有明确的释放方。用普通 `Object.Instantiate` 克隆已加载的预制体，Addressables 不会为每个克隆自动加引用。等克隆和池中对象都不再使用后，再 `Addressables.Release(handle)`。用 `Addressables.InstantiateAsync` 创建的实例，按对应方式 `ReleaseInstance`，关闭跟踪时保留实例化句柄。释放句柄后同包里还有其他资源在用，内存也可能暂时不降。[Addressables 内存管理](https://docs.unity3d.com/Packages/com.unity.addressables@2.7/manual/MemoryManagement.html)

<a id="_3"></a>
<a id="优化程序代码的内存占用"></a>
<a id="3-代码兼容性和裁剪"></a>
<a id="3_2"></a>

### 5. 只在发行包出错，再查 Shader 和代码裁剪

同一材质在编辑器正常，真机变粉或者少了一层效果，先看设备日志、Shader 编译错误和实际启用的渲染管线。把不同质量档、远程材质和运行时启用的关键字都走一遍。若确认是变体被裁掉，再有针对性地保留。把所有 Shader 变体都塞回去会增加构建时间和包体。

如果反射创建的类型、序列化回调或 Lua 桥接只在发行包失效，再对照两端的脚本后端、Managed Stripping Level 和原生插件。按使用范围配置 `[Preserve]` 或 `link.xml`。API Compatibility Level 解决可用 API 的兼容性问题，代码裁剪另有设置。[托管代码裁剪](https://docs.unity3d.com/6000.0/Documentation/Manual/managed-code-stripping.html)

<a id="profiling-workflow"></a>
<a id="_1"></a>
<a id="基本优化"></a>
<a id="壹-帧时间预算与-profiler-排查"></a>

## 肆、 帧时间预算与 Profiler 排查

### 1. 先定场景和预算

30、60、90、120 FPS 每帧分别约有 **33.33、16.67、11.11、8.33 ms**。想稳定在 60 FPS，平时 12 ms、每次放技能突然到 80 ms，玩家还是会觉得卡。

先固定机型、图形 API、画质、分辨率和帧率目标。同一场战斗按相同的时间放技能。记录帧时间中位数、P95、最慢几帧和超过预算的次数。P95 为 20 ms 表示约 95% 的帧在 20 ms 内完成，偶尔出现的 80 ms 仍要单独看。首次进入、缓存命中、连续运行一段时间要分开记。

CPU 和 GPU 通常流水并行。主线程 10 ms、渲染线程 6 ms、GPU 12 ms，不能相加得出这帧花了 28 ms。先在 Timeline 看线程何时工作、何时等待，再对齐 GPU 帧和显示同步。

<a id="unity_1"></a>
<a id="unity优化工具"></a>

### 2. 在真机上取证

用 Development Build 把 Unity Profiler 连到手机，先录一段能稳定复现的操作。选中一帧长帧，再选一帧相邻的正常帧，看哪段工作多出来了。

| 看到了什么 | 做一次对照 |
| --- | --- |
| 主线程的脚本、物理或动画占用高 | 暂停一组单位的逻辑，比较对应样本和帧时间 |
| 渲染线程忙，绘制事件很多 | Frame Debugger 看 Pass 和批次，再对比关闭阴影或一组 Renderer 的结果 |
| `Gfx.WaitForPresentOnGfxThread` 很长 | 同时看渲染线程、GPU 和帧率限制。等待显示同步也会出现这类样本 |
| 降低 Render Scale 后明显变快 | 先查屏幕覆盖、透明层、后处理和读写带宽 |
| 第一次打开界面卡，再次正常 | 对齐加载、激活、字体生成和 Shader 首次使用的时点 |
| `GC.Alloc` 频繁出现 | 开分配调用栈找来源，再查回收是否真的落在长帧上 |

Hierarchy 要注意当前选中的线程。追踪托管分配可先打开 GC.Alloc 调用栈，Deep Profiling 留给需要深入追踪的小范围复现。采样本身有开销，最后用接近发行版的构建复核。

Android 可以用 Perfetto 看线程调度，在支持的设备上用 Android GPU Inspector 等工具看 GPU。iOS 可以用 Instruments 看 CPU、内存，用 Xcode GPU Frame Capture 看 Metal 绘制与纹理。Frame Debugger 适合解释这一帧画了什么，GPU 花了多少时间还要看计时工具。

[真机采样](https://docs.unity3d.com/6000.0/Documentation/Manual/profiling-target-device.html) · [CPU Profiler](https://docs.unity3d.com/6000.0/Documentation/Manual/profiler-cpu-introduction.html) · [早期项目的 Android USB 连接记录](UnityProfiler使用Android真机连接测试.md)

<a id="memory"></a>
<a id="_2"></a>
<a id="一内存的优化"></a>

## 伍、 内存峰值与 GC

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

### 2. 切场景时用 Profiler 抓内存峰值

假设大厅独占 300 MiB，战斗独占 450 MiB，切换时还有 80 MiB 临时解压数据。三者同时存在就有 **830 MiB**，还没算引擎和共用资源。只在战斗加载完成后抓快照，很容易漏掉这个峰值。

先看连续内存曲线，找到新旧资源重叠的时间段。试着先关旧界面、清理不再使用的池，释放旧场景独占的资源，再加载下一批。共享资源保留到新场景接手，避免刚释放又加载。需要 `Resources.UnloadUnusedAssets` 时放到可接受停顿的过渡阶段，比较回落幅度和耗时。

### 3. GC.Alloc 和 GC.Collect 分开看

`GC.Alloc` 记录托管分配，`GC.Collect` 等样本用来观察回收。纹理、网格和原生插件占用还要另查。增量 GC 能把部分回收工作摊到多帧，长期持有的对象仍会存活。

稳定循环优先消掉高频临时分配。复用 List 时，`Clear()` 会保留容量。若只在一次大型战斗用过很大的列表，回到大厅后要考虑是否值得一直留着。静态引用、订阅没取消的事件和没有上限的池也要检查。[托管内存优化](https://docs.unity3d.com/6000.0/Documentation/Manual/performance-garbage-collection-best-practices.html) · [原项目的 GC 实验](#gc-experiments)

<a id="cpu-hotspots"></a>
<a id="cpu"></a>
<a id="二cpu的方面的优化"></a>
<a id="贰-cpu-热点与-update-调度"></a>

## 陆、 CPU 热点与 Update 调度

<a id="_11"></a>
<a id="程序代码优化"></a>

### 1. 减少无效更新

假设有 600 个单位每帧找一次目标，在 60 FPS 下就是每秒 36,000 次。若其中 500 个远处单位只需要每秒检查 5 次，剩余 100 个保持原来的频率，就降到每秒 8,500 次。把低频任务错开，避免每隔一段时间又集中到同一帧。战斗判定、输入和画面表现分别决定更新频率。

- 先缩小范围查询的候选集合，再看热点里有没有反复查找组件、拼字符串、跨 Lua 和 C# 逐条同步。旧项目的处理方式是把一批数据集中传一次。[xLua 性能测试](xlua性能测试.md)
- 缓存生命周期明确的组件和 Shader 属性 ID。多相机或切场景时要更新缓存。新版 `Camera.main` 已使用带标签对象的缓存，不必按每次都遍历整个场景来估算。[Camera.main](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/Camera-main.html)
- 对象池适合频繁创建和销毁的同类对象。归还时重置状态、停止动画和回调，按正常峰值确定容量，离开玩法时释放多余实例。

### 2. 大批量计算与线程调度

筛选后仍有大批独立计算，可以对照 Job System、Burst 和连续存储的数据布局。把准备输入、调度、`JobHandle.Complete` 的等待和回写都算上。刚调度就立即等待，主线程可并行做的工作很少。明确 NativeArray 的所有权，等依赖完成后再释放。[Job System](https://docs.unity3d.com/2022.3/Documentation/Manual/JobSystem.html) · [Burst](https://docs.unity3d.com/Packages/com.unity.burst@1.8/manual/index.html)

<a id="_6"></a>
<a id="物理组件"></a>
<a id="_14"></a>
<a id="模型方面"></a>

### 3. 物理和动画

一帧突然变长，后面可能要在同一个渲染帧内补做多次固定步长模拟。先数 FixedUpdate 和物理模拟次数，再查碰撞体复杂度、Layer Collision Matrix 和查询的 LayerMask。增大 Fixed Timestep 会影响碰撞精度和手感，改完用快速移动的物体复测。

只取最近命中可以用单命中射线。需要多结果时复用 `RaycastNonAlloc` 缓冲区，返回数量等于容量时有可能没装下全部命中，结果也不保证按距离排序。需要大量独立射线再评估 RaycastCommand。

离屏角色也可能在更新 Animator、蒙皮和阴影。调整剔除或更新频率前，先确认根运动、动画事件和挂点是否参与游戏逻辑。

<a id="rendering"></a>
<a id="gpu"></a>
<a id="三gpu的优化"></a>
<a id="叁-draw-call-与-gpu-渲染"></a>

## 柒、 Draw Call 与 GPU 渲染

<a id="drawcall"></a>
<a id="drawcall如何优化"></a>

### 1. 先确定项目正在使用的绘制路径

同一个颜色 Pass 里有 100 棵树。SRP Batcher 可以让 CPU 更快地准备这些绘制，仍然可能有 100 条 Draw。若同一网格、同一材质满足实例化条件且能一次装下，GPU Instancing 可以用一条带 100 个实例的绘制命令。加上阴影、额外 Pass 或分组限制，整帧要重新数。

Draw Calls 记录绘制调用，Batches 记录 Unity 处理的绘制批次，SetPass Calls 记录设置 Shader Pass 的次数。用 Frame Debugger 对照具体事件，观察渲染线程时间有没有下降。[Draw Call 与合批原理](Unity-draw-call-batching.md) · [SRP Batcher 和 GPU Instancing](../shader/SRP-Batcher-and-GPU-Instancing.md)

| 方法 | 适合先验证 | 代价或限制 |
| --- | --- | --- |
| SRP Batcher | 相同 Shader 变体的兼容 Renderer | 常规 Renderer 使用 MaterialPropertyBlock 会失去这条路径的兼容性 |
| GPU Instancing | 大量重复网格 | 检查实例属性、分组、剔除以及实际选中的绘制路径 |
| Static Batching | 静止的兼容网格 | 重复网格可能产生多份顶点数据，比较内存和构建体积 |
| Dynamic Batching | 管线支持且满足限制的小网格 | CPU 要变换顶点，在现代图形 API 上可能得不偿失 |

Unity 6 的 URP 项目还可以检查 GPU Resident Drawer 的渲染路径、设备和对象要求。开启后用抓帧确认哪些对象实际走了这条路径。避免无意中通过 `Renderer.material` 为每个对象复制材质。[GPU Resident Drawer](https://docs.unity3d.com/6000.0/Documentation/Manual/urp/gpu-resident-drawer.html) · [百辆车的合批对照](世界地图合批优化实战分享.md#hundred-vehicles)

<a id="_7"></a>
<a id="顶点优化减少顶点数量"></a>
<a id="overdrawoverdraw"></a>
<a id="片元优化减少片元数量减少overdrawoverdraw指的就是一个像素被绘制了多次透明物体"></a>

### 2. 减少实际提交的网格和像素

先固定镜头。把远处模型切到低 LOD，观察顶点处理和阴影耗时。手动合并网格会改变剔除粒度，把广场上的小物件全合起来，可能只露出一角就要画整片。可以按区域合并再比较。

如果关掉一层烟雾收益最大，先看它覆盖了多少屏幕，同一像素叠了多少层。透明混合通常要读取当前颜色再混合，透明度接近零的区域也可能执行片元着色。改成 Alpha Clip 又会改变边缘、排序和深度表现。[Unity 渲染顺序](../shader/Unity渲染顺序.md) · [全屏边框对照](#ui-overdraw)

<a id="_8"></a>
<a id="减少计算复杂度"></a>
<a id="_9"></a>
<a id="其他优化"></a>
<a id="_10"></a>
<a id="优化内存带宽"></a>

### 3. 控制光照、Pass 和带宽

- 先缩短实时阴影距离、减少投影物体和阴影灯，检查阴影贴图和级联。静态环境可对照 Lightmap 和 Light Probe，也要把新增的光照贴图算进内存和包体。
- 依次停用额外相机、Renderer Feature、后处理。核对是否真的需要深度纹理、不透明纹理、HDR 和 MSAA。反射相机可减少参与绘制的层、降低分辨率或更新频率。
- 一张 1920 × 1080 的 RGBA8 颜色缓冲，单采样、单层就约 7.91 MiB。降到一半宽高后约 1.98 MiB。全屏模糊可以先试降采样，再比较边缘和 GPU 时间。深度、多重采样、临时 RT 和多缓冲要另外核算。
- Shader 里适合低精度的颜色计算可以试 `half`，用目标 GPU 核对收益。大范围坐标和高分辨率 UV 要看精度误差。首次放技能卡顿时，把 Shader 或图形管线首次使用和预制体加载分开测，再决定要预热什么。

<a id="ugui-optimization"></a>
<a id="ui"></a>
<a id="ui优化"></a>
<a id="肆-ugui-的重建输入与绘制"></a>

## 捌、 UGUI 的重建、输入与绘制

### 1. 先查重建范围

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

<a id="mobile"></a>
<a id="柒-移动端-fps画质和发热"></a>

## 玖、 移动端 FPS、画质和发热

<a id="1-按刷新率设置帧率"></a>
<a id="1_6"></a>

### 1. 按刷新率设置目标 FPS

Android 和 iOS 用 `Application.targetFrameRate` 选择目标帧率，`QualitySettings.vSyncCount` 在这些平台被忽略。目标值与设备当前刷新率的关系会影响实际帧率，例如 60 Hz 屏幕上指定 45 FPS 可能落到 30 FPS。在 iOS 上要跑 120 FPS，还要确认设备支持 ProMotion 并在项目中启用。Android 也要确认当前显示模式，不能只看屏幕标称的最高刷新率。低交互界面可用较低帧率，进入战斗或恢复操作后检查切换的稳定性和输入延迟。[targetFrameRate](https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Application-targetFrameRate.html)

<a id="2-测持续性能与资源预算"></a>
<a id="2_6"></a>

### 2. 用 Render Scale 对照持续性能

GPU 受像素处理限制时，先对照 URP Render Scale、阴影与后处理档位，再决定是否动态调节。原项目曾试过把渲染分辨率的宽高都降到约 85%，受缩放影响的渲染目标只剩约 72% 的像素。CPU 逻辑、固定分辨率的阴影和其他未缩放的 Pass 仍有原来的开销。复测要观察细线、UI 文字和画面稳定性。固定场景跑到足以看到长期温控影响，比较刚进入与温度趋稳后的帧时间，观察频率和功耗变化。条件允许时在不同刷新率和不同 GPU 的目标机型上复验。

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

<a id="gc-experiments"></a>
<a id="_15"></a>
<a id="具体性能优化"></a>
<a id="捌-unity-api-与-c-的-gc-实测"></a>

## 拾、 Unity API 与 C# 的 GC 实测

以下三张截图来自原文的 **Unity 2021.2.16f1c1** 测试。图中的字节数对应当时的调用与样本。复测请在目标 Player、实际脚本后端和编译设置下观察分配。

<a id="unity-api"></a>
<a id="默认新建对象操作的unity-api"></a>
<a id="1-每帧读取数组的代价"></a>
<a id="1_7"></a>

### 1. 每帧读取 Mesh 顶点数组的代价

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

| 调用 | 原截图 GC Alloc | 当时的调用方式 |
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
<a id="3-怎样复测装箱闭包与集合"></a>
<a id="3_3"></a>

### 3. 怎样复测 C# 装箱、闭包与集合

| 要验证的问题 | 对照方式 |
| --- | --- |
| struct 经接口调用是否装箱 | 对照把结构体赋给接口变量后调用，以及带 `where T : struct, IFoo` 约束的泛型调用，将转换放进采样范围 |
| enum 用作字典键是否装箱 | 预先填好字典，比较默认比较器与专用比较器的热查找，记录 Unity 版本和脚本后端 |
| foreach 是否产生分配 | 对照数组、具体 List、通过 `IEnumerable<T>` 访问同一 List 的路径，检查接口枚举是否装箱 |
| 匿名函数何时产生分配 | 对照每次创建捕获局部变量的委托、无捕获委托和复用已创建的委托，把创建和调用分别采样 |
| 集合复用能节省什么 | 对照每帧新建列表、预留容量后 Clear 再填充，并观察容量增长时的分配 |

测试前初始化容器、样本和必要的数据。给每组操作单独打标记，先预热，再重复采样。让结果被实际读取，避免空操作被优化掉。记录每组的 `GC.Alloc` 和 CPU 耗时，把首次初始化与每帧分配分开。

<a id="device-checklist"></a>
<a id="玖-真机验收与-profiler-检查清单"></a>

## 拾壹、 真机验收与 Profiler 检查清单

如果只能拿到两台手机，我会先选最低支持档的 iPhone 和一台能代表主要用户的 Android 手机。Android 有多种图形 API 或纹理分发路径时，再补齐还没有走到的组合。

| 测试 | 每个平台都留一份记录 |
| --- | --- |
| 构建 | 提交号、Unity 版本、Build Profile、资源目录版本、图形 API、质量档位 |
| 全新安装和旧版升级 | 实际下载量、安装占用、第一次进游戏追加下载、更新后缓存大小 |
| 进入同一张地图 | 首次和再次加载时间、内存峰值、同一张纹理的尺寸和格式、画面对照 |
| 开关界面、反复切场景 | 回到相同状态后的对象数、常驻内存和未释放的依赖 |
| 固定战斗回放 | 帧时间中位数、P95、超预算次数、最慢帧原因、持续运行后的表现 |
| 发行配置 | 远端材质、角色挂点、首次播放声音、视频、字体、反射和原生插件是否正常 |

回到开头那张图。要省下载量，比较的是那两个 LZ4 文件。要省纹理内存，比较的是手机实际使用的格式和尺寸。要解决进入场景时闪退，还得把旧场景没释放的资源一起算进去。每次只改一个影响因素，按同一条路线再跑一遍，才知道这次改动解决了什么。
