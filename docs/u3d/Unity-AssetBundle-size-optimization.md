---
title: "Unity AssetBundle 包体优化实践"
date: "2022-03-09"
categories:
  - u3d
tags:
  - Unity
  - AssetBundle
  - 性能优化
  - Shader
comments: true
---
# Unity AssetBundle 包体优化实践

一次 Unity 移动端项目的 Android 构建中，AssetBundle 输出目录从 1.25 GB 降到 798 MB。优化主要针对纹理、FBX 动画和 Shader 变体。以一段角色动画为例，调整导入设置和曲线后，对应 Bundle 从 1,553 KB 降到 310 KB。

本文整理的是 2022 年该项目的构建与编辑器测试。目录体积、单个 Bundle 大小和 Inspector 显示的资源大小分别记录。切换 Unity、URP 版本或目标平台后，需要重新测量产物和运行表现。

## 壹、 建立 Android AssetBundle 体积基线

先保留一次构建的完整产物，记录输出目录、最大的 Bundle，以及纹理、动画和 Shader 在包内的占用。逐项比较时固定目标平台、输入资源、分包规则和 Bundle 压缩选项，改动一个设置后再打包。全量目录大小用来衡量最终收益，单包对照用来定位收益来自哪里。

检查纹理或 Shader 是否出现在多个 Bundle 中。如果多个包依赖的同一资源没有显式分配到共享 Bundle，构建时可能将其复制进各个依赖包。拆分时也要考虑加载时机和更新范围。把低频使用的资源放进常驻包，或者把各语言资源放进同一个首包，都会让玩家下载当前场景或语言用不到的内容。

差分更新与托管代码裁剪可分别在补丁和 Player 构建阶段评估。排查资源包时，先用 AssetBundle 构建产物确认资源改动的效果。[bsdiff 参考](https://www.cnblogs.com/startkey/p/10678173.html) · [Unity 托管代码裁剪](https://docs.unity3d.com/2020.3/Documentation/Manual/ManagedCodeStripping.html)

## 贰、 纹理与 Sprite Atlas

### 1. 源图片和构建产物分别量大小

对同一张 RGBA 图集源图做无损压缩，在 Android 导入设置中使用记录中的 `RGBA Crunched ETC2` 格式，然后分别以 2048 和 1024 的最大尺寸构建 Bundle。

| 测量对象 | 最大尺寸 | 压缩前 | 压缩后 |
| --- | ---: | ---: | ---: |
| 源图片文件 | 原尺寸 | 1,564 KB | 481 KB |
| AssetBundle 文件 | 2048 | 268 KB | 260 KB |
| AssetBundle 文件 | 1024 | 96 KB | 89 KB |

这组记录里，源图片减少了约 69%，固定导入尺寸比较时，Bundle 只少了 7 至 8 KB。Unity 导入后会按目标平台设置重新编码纹理。排查 Bundle 体积时，优先比较实际导入尺寸、平台纹理格式和图集利用率。降低尺寸后要在目标分辨率检查文字、图标边缘和透明渐变。

### 2. 核对 Android 纹理格式

同一图集对照使用 ETC2 和 Crunch 时，记录中的普通 ETC2 Bundle 约为 Crunch 版本的三倍。Crunch 在加载时需要 CPU 解码为底层纹理格式，因此需要把包文件大小、加载耗时以及纹理内存分开测量。可在支持 ASTC 的目标设备上选取几个块尺寸对照，再为其他设备确认可用格式。[Unity 纹理压缩格式](https://docs.unity3d.com/2022.3/Documentation/Manual/texture-compression-formats.html)

![Android 图集样本使用 ETC2 时的 Unity 导入预览](image/Unity-AssetBundle-size-optimization/2022-01-20-11-52-38.png)

![同一图集启用 Crunch 后的 Unity 导入预览](image/Unity-AssetBundle-size-optimization/2022-01-20-11-53-24.png)

## 叁、 FBX 动画剪辑与 AnimationClip 大小

以 `R220002@ui_comeout.fbx` 为例，源 FBX 为 4,322 KB。先将 `Anim. Compression` 从 `Keyframe Reduction` 改为 `Optimal`，同时关闭 `Resample Curves`。然后在导入后处理中移除确认未使用的缩放曲线，并降低曲线数值精度。

| 导入配置 | Inspector 显示的动画大小 | AssetBundle 文件 |
| --- | ---: | ---: |
| 原设置 | 2.0 MB | 1,553 KB |
| `Optimal`，关闭 `Resample Curves` | 0.6 MB | 499 KB |
| 再移除冗余缩放曲线并降低精度 | 452.6 KB | 310 KB |

![FBX 导入设置选中 Optimal 并关闭 Resample Curves](image/Unity-AssetBundle-size-optimization/2022-01-20-15-41-33.png)

![同一动画三次打包的文件大小依次为 1553、499、310 KB](image/Unity-AssetBundle-size-optimization/2022-01-20-16-34-32.png)

源 FBX 文件在三次构建中都保持原大小，收益来自导入后的动画数据。模型重新导入时会重新生成剪辑，项目里应把曲线清理写进导入后处理，让构建与本地重新导入得到相同结果。如果某个骨骼存在有意制作的缩放轨道，应将它保留。

这段动画在 Windows 编辑器里对比时，原记录未观察到明显动作差异，真机效果当时未测。推广到其他角色前，先检查缩放、根运动和接触点，再在目标设备回放。若 Inspector 出现 `__preview_Take 001` 等预览剪辑，用包内容清单核对哪些剪辑实际进入产物。这个样本的 Bundle 中未发现该预览剪辑。[Unity 动画剪辑导入设置](https://docs.unity3d.com/2022.3/Documentation/Manual/class-AnimationClip.html)

## 肆、 Shader 变体裁剪与 URP 打包

### 1. 用最小构建观察关键字组合

下面的测试有两组 `multi_compile`，分别有 2 和 3 个选项，因此在这个实验里可观察到 6 种基础组合。`shader_feature` 的保留结果还取决于构建时被纳入的材质、着色器变体剔除设置等因素。第一组里的 `_` 表示这一组选项均未启用。

```hlsl
#pragma multi_compile COM_M COM_N
#pragma multi_compile COM_X COM_Y COM_Z
#pragma shader_feature _ A B
#pragma shader_feature E F
```

单独打包 Shader 时，样本中观测到的是无 `A` 或 `B`、带 `E` 的组合。将启用了 `A` 的材质一同打包后，该次样本里也能看到带 `A` 的组合，而两组 `multi_compile` 的组合仍然存在。如果业务会在运行时切换关键字，要把相应状态纳入构建验证。可以用 Shader Variant Collection 记录所需变体，随后检查目标包和实际渲染。[Unity 着色器关键字](https://docs.unity3d.com/2022.3/Documentation/Manual/SL-MultipleProgramVariants.html)

![包内关键字列表同时出现带 A 和不带 A 的 multi_compile 组合](image/Unity-AssetBundle-size-optimization/2022-01-27-18-46-29.png)

### 2. 逐项检查图形 API 和 Shader 归属

每个目标图形 API 都可能带来一份编译产物。原项目测试时收窄 Android 图形 API 至 OpenGL ES 3，也比较了调整 Graphics Tier 设置后的构建结果。实际项目应根据设备覆盖范围、渲染管线和兼容性保留所需 API，再从构建日志确认实际变化。

### 3. 单独验证 URP Shader 的打包方式

原项目的 `Universal Render Pipeline/Lit` 在构建中报出 `too many Shader variants`。另一个最小测试将 `Unlit/Color` 和自定义 `custom/Cube2` 加入 `Always Included Shaders` 后重新构建。在当时的包内容检查中，内置的 `Unlit/Color` 改为由 Player 提供，自定义 `custom/Cube2` 仍留在 Bundle 中，URP Package 中的 Shader 也观察到了类似表现。

处理 URP 时，先检查 Shader 是否被多个 Bundle 重复携带，再决定是否用 `AssetBundleBuild` 显式定义共享包，或者通过 Addressables 管理依赖。`Always Included Shaders` 会影响变体保留，调整后应分别检查 Player 和 Bundle 的体积及加载结果。[Unity AssetBundle 依赖](https://docs.unity3d.com/2022.3/Documentation/Manual/AssetBundles-Dependencies.html) · [Unity AssetBundle 中的 Shader](https://docs.unity3d.com/2022.3/Documentation/Manual/AssetBundles-Troubleshooting.html)

## 伍、 TypeTree 与 Bundle 构建结果

项目的一次全量构建对比中，优化前后的目录分别为 1,351,780,271 和 837,167,066 字节，下降约 38%。这些目录包含的文件数量不同，因此这个比例用于描述整次优化的整体结果。单项收益以同一资源、同一构建条件的对照为准。

![AssetBundle 输出目录从 1.25 GB 降至 798 MB，左侧为优化后](image/Unity-AssetBundle-size-optimization/2022-01-27-10-17-42.png)

### 1. 评估 DisableWriteTypeTree 的适用条件

`BuildAssetBundleOptions.DisableWriteTypeTree` 会省略 Bundle 中的 TypeTree。原项目单包对照从约 46.9 KB 降到约 41.1 KB，小包占比较高时值得测量累计收益。TypeTree 用于描述序列化结构。启用该选项前，要核对 Player 和资源构建使用的 Unity 版本、序列化类型是否一致，并测试仍在线上的客户端能否读取会下发的资源包。

```csharp
BuildPipeline.BuildAssetBundles(
    outputDirectory,
    bundleBuilds,
    BuildAssetBundleOptions.ChunkBasedCompression |
    BuildAssetBundleOptions.DisableWriteTypeTree,
    BuildTarget.Android);
```

![同一个 Bundle 写入 TypeTree 时约 46.9 KB，省略后约 41.1 KB](image/Unity-AssetBundle-size-optimization/2022-01-26-17-18-18.png)

## 陆、 AssetBundle 与 Asset 的生命周期

旧项目通过 Manifest 同步加载 Bundle 及依赖，并缓存 Bundle 和 `LoadAsset` 的结果。大部分非场景资源留到切场景时统一清理。清缓存字典只会移除这批引用，运行中的对象仍可能持有资源；Bundle 卸载与依赖释放也需要单独管理。

当时提出的改造方案是为 Bundle、依赖和业务持有的 Asset 建立明确的获取与释放关系，按引用计数决定何时卸载。对常驻图集、跨场景共享资源和场景临时资源分别确定生命周期。同步、异步加载入口共用这套归属关系，避免异步完成后把已释放的资源重新放回缓存。

核对卸载行为时，区分 `AssetBundle.Unload(false)` 释放 Bundle 自身数据并保留已经加载的对象，与 `Unload(true)` 同时卸载已加载对象的行为。用重复进出场景、资源并发加载和共享依赖仍有持有者的场景验证内存是否回落，以及实例引用是否仍有效。这部分属于运行时内存和加载流程，单独记录结果。[Unity AssetBundle 卸载](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AssetBundle.Unload.html)
