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

一张 1024 × 1024 的贴图，用 ETC2 RGBA8 打成 LZ4 资源包，文件有 229.5 KiB。打开 Crunch 后只剩 27.8 KiB。省了将近九成的下载量，为什么加载后这张纹理还是占 1 MiB？

这张图如果换成 ASTC 6×6，文件有 153.1 KiB，GPU 使用的纹理数据却只有 456.9 KiB。先把打包、加载和绘制分开看，就能解释这几个数字。

<a id="recommendations"></a>

> **Unity 2022.3 移动端优化，先记住这几条**
>
> **下载慢看包体，加载时闪退看内存峰值，玩起来卡看帧时间。** 比如上面这张图，想少下载可以试 Crunch，想少占纹理内存就得调尺寸、格式或驻留的 Mipmap 层级。
>
> 1. **纹理先看显示尺寸。** 支持 ASTC 的设备，普通颜色贴图先试 6×6，细线图标试 4×4，远景试 8×8。还要覆盖不支持 ASTC 的手机时，准备 ETC2 兼容资源。
> 2. **模型和动画先看同屏数量。** 远处角色先降 LOD，离屏角色检查动画和蒙皮更新。要减包体再试网格压缩和动画减键，复查脚底和武器挂点。
> 3. **音视频按使用方式配。** 短而频繁的提示音先试加载时解压，长背景音乐先试 Streaming。小窗口播视频，源视频和输出纹理一起降分辨率。
> 4. **UI 和资源包按使用时机拆。** 常驻 HUD 和限时活动分开打图集。列表先加载首屏，点开详情再加载模型，关闭后检查引用有没有释放。
> 5. **渲染先看哪一步慢。** 渲染线程忙，查合批和额外 Pass。降低渲染分辨率后明显变快，先查全屏特效、透明叠加和后处理。
>
> **最后用同一台手机、同一段玩法复测。** 每次只改一项，对照画质、内存峰值和超出帧时间预算的次数。

| 遇到的问题 | 先从这里查 |
| --- | --- |
| 打包文件很小，加载后为什么占这么多内存 | [1024² 纹理对比](#texture-test) · [CPU 解压与 GPU 采样](#texture-cpu) |
| 同一张图，iOS 清楚，Android 发糊或者内存很大 | [平台格式与导入实测](#texture-platforms) · [图集和 Mipmap](#texture-usage) |
| 模型打包后很大，同屏角色多了就掉帧 | [模型和 LOD](#model-assets) · [动画和蒙皮](#animation-assets) |
| 音效第一次播慢半拍，过场视频黑屏 | [音频](#audio-assets) · [视频](#video-assets) |
| 换语言、开活动页或者进地图后内存上涨 | [图集与字体](#ui-assets) · [材质和特效](#effect-assets) · [场景资源](#scene-assets) · [预制体和配置](#prefab-assets) |
| 安装包变大，热更新又下载了一份 | [两端打包与资源依赖](#asset-loading) |
| 进地图慢、切场景闪退、关界面内存不降 | [加载过程](#loading-stages) · [内存快照](#memory) |
| 战斗掉帧、滑列表卡、运行一会儿才卡 | [真机定位](#profiling-workflow) · [CPU](#cpu-hotspots) · [GPU](#rendering) · [UGUI](#ugui-optimization) · [发热](#mobile) |
| Profiler 中经常出现 GC.Alloc | [原项目的 GC 实验](#gc-experiments) |

本文以 **Unity 2022.3 LTS、URP 14 的 Forward 路径**为例，Addressables 按 1.21 说明。资源实验使用 **2022.3.62f1**，分别切换到 iOS 和 Android 构建 AssetBundle。文章中的 Bundle 大小来自实际文件，纹理和缓冲区的数据量按格式计算。真机的内存峰值、解码耗时和帧时间需要另外测。文末保留了旧项目的 Profiler 截图，方便对照同一段代码。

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

## 贰、 从 Mesh 到 AudioClip，常用资源怎么优化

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

下面的对照都用同一个小工程。每次只指定一个主资源打进一个 Bundle，文件大小计入了依赖和序列化信息，不含 manifest。测试工程用来隔离资源导入和打包差异，后文的 URP 设置另行说明。本章表格中的**不压缩**都指 Bundle 外层使用 `UncompressedAssetBundle`，模型、音频、视频各自的编码仍然生效。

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

| 想解决的问题 | 调什么 | 怎么验收 |
| --- | --- | --- |
| 下载的网格太大 | Model → Mesh Compression，加载时要解压 | 比较 Bundle、加载耗时、接缝和轮廓 |
| 顶点带宽高 | Player Settings → Other Settings → Vertex Compression，符合条件的通道可用 FP16 | 看实际顶点布局和精度，尤其是大坐标和 UV |
| 多了一份可读数据 | 检查 Read/Write Enabled | 在 Player 中走一遍运行时合并、改顶点和碰撞体烘焙 |
| 远处角色仍然很慢 | LOD Group、剔除、阴影和材质槽 | 记录切换前后的顶点数、Pass 和帧时间 |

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

一个技能第一次放很卡，第二次流畅，十个人一起放又卡。先只放一次，再连续放，最后固定镜头同时放十份。三次要查的内容不同。

| 现象 | 先查什么 | 可以怎么改 |
| --- | --- | --- |
| 第一次出现长帧 | 依赖加载、实例化、Shader 和图形管线首次使用 | 分开计时，只预加载和预热确认会用到的资源 |
| 同一技能反复放，材质数不断涨 | 脚本访问 `Renderer.material` 是否产生实例 | 样式固定就共用材质。确实需要单独实例时管理好销毁时机 |
| 十份一起放，CPU 忙 | 粒子模拟、碰撞、拖尾、子发射器、脚本更新 | 按远近关闭部分模块，限制并发和 Max Particles，复用后重置播放状态 |
| 十份一起放，GPU 忙 | 烟雾覆盖面积、叠加层数、扭曲采样和额外 Pass | 先关掉覆盖最大的那层，缩小透明空白，再比较 GPU 时间 |

Shader 变体也属于包体。假设某个 Pass 有 4 组互相独立的二选一关键字，裁剪前就有 16 种组合。URP 14 要把 Graphics 和各质量等级实际引用的 URP Asset 一起检查。删除不用的功能前，先核对远程材质和运行时切换的关键字。iOS 在 Metal 上走一遍，Android 按启用的 Vulkan 或 OpenGL ES 路径分别验证。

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

旧项目的 Lua 配置表有大量相同字段。把字段名集中保存，值按行或列存，通过 metatable 保留按字段访问的方式。这样做要一起测加载、查询和常驻内存。下一章再看同一份资源为什么可能同时出现在首包和热更新里。

[ScriptableObject](https://docs.unity3d.com/2022.3/Documentation/Manual/class-ScriptableObject.html) · [TextAsset](https://docs.unity3d.com/2022.3/Documentation/Manual/class-TextAsset.html) · [构建依赖与重复打包](#asset-loading)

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

在 Unity 2022.3 的普通 Android 构建中，先按这个顺序检查一张图的格式。

1. **单张纹理或图集。** 先看 Android 页签有没有明确指定 Format。前面的实验为了固定结果就这样做了。需要跟随默认设置的贴图，应检查是否保留了 Automatic，导入脚本有没有改写设置。
2. **File → Build Settings → Android → Texture Compression。** 明确选择 ASTC 或 ETC2 时，会覆盖 Player Settings 里的默认格式。还要检查 Asset Import Overrides 中的 Max Texture Size 和 Texture Compression 有没有留着开发时的强制覆盖。
3. **Player Settings → Android → Other Settings → Rendering → Texture compression format。** 当 Build Settings 选择 Use Player Settings 时，再看这里的默认值。
4. **看真机实际拿到的资源。** 记录图形 API、纹理的 `graphicsFormat`、质量等级和图集页。若只有热更新资源不对，检查最新 Bundle 的构建目标和缓存版本。

**勾上 Build App Bundle (Google Play) 就够了吗？** 这个选项决定输出 AAB。用本文这版编辑器的常规构建流程选一个默认纹理格式，并不会自动为同一资源再生成一份 ETC2。若要让 Google Play 按设备分发，需要把不同格式的资源分别构建好，通过支持纹理压缩定向分发的流程组织成资产包。例如默认目录放 ETC2，另一个带 `#tcf_astc` 后缀的目录放对应的 ASTC 版本。用 bundletool 或 Play 内部测试轨道安装后，核对收到的文件和实际纹理格式。

**自己 CDN 上的 Bundle 也会自动换格式吗？** 不会。可以只维护一套兼容资源，或者给 Android 另建 ETC2 和 ASTC 两套目录，启动时根据能力选择匹配的目录和清单。要一起评估多一套资源带来的构建、下载缓存和更新成本。

[Android 纹理设置优先级](https://docs.unity3d.com/2022.3/Documentation/Manual/android-requirements-and-compatibility.html) · [Unity 2022.3 的 AAB 构建](https://docs.unity3d.com/2022.3/Documentation/Manual/android-distribution-google-play.html) · [Google Play 纹理定向分发](https://developer.android.com/guide/playcore/asset-delivery/texture-compression)

### 3. Resources、StreamingAssets 和 Addressables 放哪份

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

### 4. AssetBundle 从下载到显示，慢在哪一步

点开背包到看见道具，先把这段时间拆开。**下载或读缓存 → 解压与反序列化 → 实例化 → 激活和布局 → 纹理上传与首次绘制**。这些工作可能重叠，分别给请求开始、加载完成、实例化完成和第一帧显示打标记。

| 对照结果 | 下一步怎么查 |
| --- | --- |
| 清缓存后慢，再进很快 | 分开测网络、校验、解压、缓存写入。LZMA 读取前要整包解压，LZ4 可按块读取 |
| 文件早就在本地，加载回调仍然很晚 | 看依赖数量、读盘、反序列化和主线程处理，检查是否反复卸了又加载 |
| 回调很快，显示那一帧卡住 | 分开测 Instantiate、OnEnable、布局、首次渲染。先只创建首屏条目，再分帧补齐 |
| 退出后立即再进又要加载 | 看引用计数是否刚好归零，检查过渡期间能否短暂复用共享资源 |

`LoadAssetAsync` 返回的句柄要有明确的释放方。用普通 `Object.Instantiate` 克隆已加载的预制体，Addressables 不会为每个克隆自动加引用。等克隆和池中对象都不再使用后，再 `Addressables.Release(handle)`。用 `Addressables.InstantiateAsync` 创建的实例，按对应方式 `ReleaseInstance`，关闭跟踪时保留实例化句柄。释放句柄后同包里还有其他资源在用，内存也可能暂时不降。[Addressables 内存管理](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/MemoryManagement.html)

<a id="_3"></a>
<a id="优化程序代码的内存占用"></a>
<a id="3-代码兼容性和裁剪"></a>
<a id="3_2"></a>

### 5. 只在发行包出错，再查 Shader 和代码裁剪

同一材质在编辑器正常，真机变粉或者少了一层效果，先看设备日志、Shader 编译错误和实际启用的渲染管线。把不同质量档、远程材质和运行时启用的关键字都走一遍。若确认是变体被裁掉，再有针对性地保留。把所有 Shader 变体都塞回去会增加构建时间和包体。

如果反射创建的类型、序列化回调或 Lua 桥接只在发行包失效，再对照两端的脚本后端、Managed Stripping Level 和原生插件。按使用范围配置 `[Preserve]` 或 `link.xml`。API Compatibility Level 解决可用 API 的兼容性问题，代码裁剪另有设置。[托管代码裁剪](https://docs.unity3d.com/2022.3/Documentation/Manual/ManagedCodeStripping.html)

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

[真机采样](https://docs.unity3d.com/2022.3/Documentation/Manual/profiler-profiling-applications.html) · [CPU Profiler](https://docs.unity3d.com/2022.3/Documentation/Manual/ProfilerCPU.html) · [早期项目的 Android USB 连接记录](UnityProfiler使用Android真机连接测试.md)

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

稳定循环优先消掉高频临时分配。复用 List 时，`Clear()` 会保留容量。若只在一次大型战斗用过很大的列表，回到大厅后要考虑是否值得一直留着。静态引用、订阅没取消的事件和没有上限的池也要检查。[托管内存优化](https://docs.unity3d.com/2022.3/Documentation/Manual/performance-garbage-collection-best-practices.html) · [原项目的 GC 实验](#gc-experiments)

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
- 缓存生命周期明确的组件和 Shader 属性 ID。多相机或切场景时要更新缓存。Unity 2022.3 的 `Camera.main` 已使用带标签对象的缓存，不必按每次都遍历整个场景来估算。[Camera.main](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Camera-main.html)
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

URP 14 中，常规 MeshRenderer 同时满足 SRP Batcher 和自动 GPU Instancing 的条件时，Unity 优先使用 SRP Batcher。抓一帧看看实际走了哪条路径，别只看材质上的 Enable GPU Instancing。还要检查有没有通过 `Renderer.material` 为每个对象复制材质。[实例化与 SRP Batcher 的兼容性](https://docs.unity3d.com/2022.3/Documentation/Manual/GPUInstancing.html) · [百辆车的合批对照](世界地图合批优化实战分享.md#hundred-vehicles)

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

Android 和 iOS 用 `Application.targetFrameRate` 选择目标帧率，`QualitySettings.vSyncCount` 在这些平台被忽略。目标值与设备当前刷新率的关系会影响实际帧率，例如 60 Hz 屏幕上指定 45 FPS 可能落到 30 FPS。在 iOS 上要跑 120 FPS，还要确认设备支持 ProMotion 并在项目中启用。Android 也要确认当前显示模式，不能只看屏幕标称的最高刷新率。低交互界面可用较低帧率，进入战斗或恢复操作后检查切换的稳定性和输入延迟。[targetFrameRate](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Application-targetFrameRate.html)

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

下面按 Unity 2022.3 说明怎么复测。三张历史截图来自 **Unity 2021.2.16f1c1**，图中的字节数只对应当时的样本。比较 Android 和 iOS 时，在实际使用的脚本后端和目标 Player 上采样。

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
| 构建 | 提交号、Unity 版本、Build Settings、资源目录版本、图形 API、质量档位 |
| 全新安装和旧版升级 | 实际下载量、安装占用、第一次进游戏追加下载、更新后缓存大小 |
| 进入同一张地图 | 首次和再次加载时间、内存峰值、同一张纹理的尺寸和格式、画面对照 |
| 开关界面、反复切场景 | 回到相同状态后的对象数、常驻内存和未释放的依赖 |
| 固定战斗回放 | 帧时间中位数、P95、超预算次数、最慢帧原因、持续运行后的表现 |
| 角色与动画 | LOD 切换前后、足底打滑、武器挂点、离屏逻辑、蒙皮耗时 |
| 音频与视频 | 首次发声延迟、并发数、转场双路播放、视频首帧、切后台恢复和退出后的缓冲 |
| 地图与 UI | 烘焙贴图页数、地形 Pass、探针更新、字体补字、图集和临时 RT 是否还在占用 |
| 发行配置 | 远端材质、运行时关键字、反射调用和原生插件是否正常 |

回到开头那张图。要把 ETC2 的下载文件压小，可以试 Crunch，同时检查透明边缘和加载耗时。要把 GPU 使用的 1 MiB 降下来，就得换纹理格式、减小尺寸，或者减少驻留的 Mip 层级。要解决进入场景时闪退，还得把旧场景没释放的资源一起算进去。每次只改一个影响因素，按同一条路线再跑一遍，才知道这次改动解决了什么。
