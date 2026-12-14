# 王国庆的博客

这是个人技术博客的源码仓库，同时也可以作为博客的基础阅读版使用。

- **高级版在线阅读**：[https://codingriver.github.io/](https://codingriver.github.io/)
- **基础版仓库入口**：当前仓库首页与 `docs/` 目录

站点使用 Astro Starlight 构建。使用 Node.js 24 和 pnpm 10，运行 `pnpm install --frozen-lockfile` 后，通过 `pnpm dev` 启动本地预览。生产构建使用 `pnpm build`，输出到 `dist/`，由 GitHub Actions 发布到 GitHub Pages。[仓库协作规则与维护技能](AGENTS.md)

---

## 📚 完整文章索引


### AI编程

- **2026-12-14** - [给 AI 写项目规则：我的 AGENTS.md 是如何设计的](docs/ai-programming/01-agents-md.md)
- **2026-12-14** - [当 AGENTS.md 越写越长，如何按需加载 Agent 规则](docs/ai-programming/02-rule-routing.md)
- **2026-12-14** - [从 Prompt 到 Skill：把一次代码导读变成可复用的技能](docs/ai-programming/03-code-guide.md)
- **2026-12-14** - [AGENTS.md、Skill、MCP 和 SubAgent 到底怎么分工？](docs/ai-programming/04-agent-tools.md)
- **2026-12-14** - [当项目有了 42 个 Skill，如何避免 AI 选错技能？](docs/ai-programming/05-skill-routing.md)

### Android 开发

- **2020-12-13** - [Android-App内打开自带浏览器](docs/Android/Android-App内打开自带浏览器.md)
- **2020-12-13** - [Android　分享App-Icon透明图片到微信变黑的问题](docs/Android/Android　分享App-Icon透明图片到微信变黑的问题.md)
- **2020-12-13** - [Android，iOS-通过浏览器打开app](docs/Android/Android，iOS-通过浏览器打开app.md)

### C# 语言与工程

- **2022-06-30** - [IL指令集](docs/csharp/IL指令集.md)
- **2022-03-30** - [俩问号和值类型加问号分别是什么意思](docs/csharp/俩问号和值类型加问号分别是什么意思.md)
- **2021-12-20** - [CSharp中Struct内存大小](docs/csharp/CSharp中Struct内存大小.md)
- **2021-04-07** - [C# 特性详解（Attribute）](docs/csharp/CSharp的特性详解.md)
- **2021-04-07** - [SynchronizationContext线程上下文简单说明](docs/csharp/SynchronizationContext线程上下文简单说明.md)
- **2021-04-07** - [C# async与await的使用说明](docs/csharp/async与await的使用说明.md)
- **2021-04-07** - [new关键字的几种用法](docs/csharp/new关键字的几种用法.md)
- **2021-04-07** - [字符串比较效率测试](docs/csharp/字符串比较效率测试.md)
- **2021-04-07** - [闭包Closure](docs/csharp/闭包Closure.md)
- **2020-12-13** - [C#-Unicode编码和中文互转](docs/csharp/CSharp-Unicode编码和中文互转.md)
- **2020-12-13** - [CSharp用Process类调用cmd执行及命令行首字母乱码问题](docs/csharp/CSharp用Process类调用cmd执行及命令行首字母乱码问题.md)
- **2020-12-13** - [CSharp语言6-字符串插值](docs/csharp/CSharp语言6-字符串插值.md)
- **2020-12-13** - [Enum_Int_String的互相转换](docs/csharp/Enum_Int_String的互相转换.md)
- **2020-12-13** - [中文和unicode互转](docs/csharp/中文和unicode互转.md)
- **2020-12-13** - [客户端开发CSharp命名规范手册](docs/csharp/客户端开发CSharp命名规范手册.md)

### Lua 语言

- **2021-04-07** - [lua中类的实现](docs/lua/lua中类的实现.md)
- **2021-04-07** - [lua闭包和and-or操作符及其它的说明](docs/lua/lua闭包和and-or操作符及其它的说明.md)

### Shader 与图形学

- **2024-03-01** - [Gamma和Linear及sRGB说明](docs/shader/Gamma和Linear及sRGB说明.md)
- **2022-03-06** - [泛光（Bloom）实现](docs/shader/Bloom实现.md)
- **2021-12-22** - [ShaderLearn-(一)漫反射](docs/shader/ShaderLearn-(一)漫反射.md)
- **2021-12-22** - [ShaderLearn-(三)RampTex](docs/shader/ShaderLearn-(三)RampTex.md)
- **2021-12-22** - [ShaderLearn-(二)镜面反射](docs/shader/ShaderLearn-(二)镜面反射.md)
- **2021-12-22** - [Shader光照模型-漫反射](docs/shader/Shader光照模型-漫反射.md)
- **2021-12-22** - [Shader光照模型-高光反射](docs/shader/Shader光照模型-高光反射.md)
- **2021-12-22** - [边缘光和流光特效](docs/shader/边缘光和流光特效.md)
- **2021-12-22** - [边缘光特效](docs/shader/边缘光特效.md)
- **2021-12-20** - [Shader学习-1.1基础概要](docs/shader/Shader学习-1.1基础概要.md)
- **2021-12-20** - [【Shader学习】前言](docs/shader/Shader学习-前言.md)
- **2021-12-20** - [模糊实现](docs/shader/模糊实现.md)
- **2021-11-23** - [Shader消融特效](docs/shader/Shader消融特效.md)
- **2021-08-15** - [【Shader】常用函数（UnityShader内置函数、CG 和 GLSL 内置函数等）和内置变量](docs/shader/UnityShader常用函数.md)
- **2021-04-07** - [Shader水波纹效果](docs/shader/Shader水波纹效果.md)
- **2021-04-07** - [Shader纹理动画](docs/shader/Shader纹理动画.md)
- **2020-12-13** - [Shader法线纹理](docs/shader/Shader法线纹理.md)
- **2020-12-13** - [Shader法线贴图](docs/shader/Shader法线贴图.md)
- **2020-12-13** - [Shader法线贴图（世界空间）](docs/shader/Shader法线贴图（世界空间）.md)

### Unity 工具

- **2026-12-14** - [Unity AI 编程实战：让 AI 自己编译、排错和验证代码](docs/unityTool/UPilot-ai-programming.md)
- **2026-12-14** - [Unity 批量替换 Sprite：用 AssetProbe 找出嵌套 Prefab 里的引用](docs/unityTool/UPilot-assetprobe.md)
- **2026-12-14** - [Unity 进入播放模式后，AI 为什么还在等？一次 UPilot 超时排查](docs/unityTool/UPilot-domain-reload.md)
- **2026-12-14** - [Unity 自动化测试实战：使用 YAML 编写 UPilot Flow 测试](docs/unityTool/UPilot-flow-automation.md)
- **2026-12-14** - [UPilot Flow 源码解析：一份 YAML 如何变成可执行的自动化测试](docs/unityTool/UPilot-flow-internals.md)
- **2026-12-14** - [200 个 Image 会有多少次绘制？用 UPilot 和 Frame Debugger 检查合批](docs/unityTool/UPilot-frame-debugger.md)
- **2026-12-14** - [我开源了一个 Unity AI 自动化工具 UPilot，让 AI 直接操作 Unity 编辑器](docs/unityTool/UPilot-introduction.md)
- **2026-12-14** - [从零理解 Unity MCP：AI 是如何控制 Unity Editor 的](docs/unityTool/UPilot-mcp-architecture.md)
- **2026-12-14** - [Unity 内存排查实战：用 UPilot Memory Explorer 追踪谁还持有资源](docs/unityTool/UPilot-memory-explorer.md)
- **2026-12-14** - [UPilot Tracer 源码解析：用 MonoHook 追踪方法调用，编写自定义 Provider](docs/unityTool/UPilot-monohook.md)
- **2026-12-14** - [Unity 性能优化实战：让 AI 使用 Profiler 分析性能问题](docs/unityTool/UPilot-profiler.md)
- **2026-12-14** - [Unity 到底是谁修改了我的 UI 属性？使用 UPilot Tracer 追踪调用来源](docs/unityTool/UPilot-ui-tracer.md)
- **2021-12-20** - [ByteHelper字节数组辅助工具](docs/unityTool/ByteHelper字节数组辅助工具.md)
- **2021-12-20** - [JsonHelper工具](docs/unityTool/JsonHelper工具.md)
- **2021-12-20** - [StringHelper编码辅助工具](docs/unityTool/StringHelper编码辅助工具.md)
- **2021-12-20** - [生成分布式唯一ID](docs/unityTool/生成分布式唯一ID.md)
- **2021-12-20** - [遍历打印对象的所有变量和属性](docs/unityTool/遍历打印对象的所有变量和属性.md)
- **2021-04-18** - [Unity-Assert断言工具](docs/unityTool/Unity-Assert断言工具.md)
- **2020-12-13** - [Md5计算工具](docs/unityTool/Md5计算工具.md)
- **2020-12-13** - [ProfilerHelper辅助工具](docs/unityTool/ProfilerHelper辅助工具.md)
- **2020-12-13** - [URLHelper-URL编码解码工具](docs/unityTool/URLHelper-URL编码解码工具.md)
- **2020-12-13** - [ZipHelper压缩工具](docs/unityTool/ZipHelper压缩工具.md)

### Unity 开发

- **2026-12-12** - [Unity 弹道系统的 UPM 包设计浅谈](docs/u3d/Unity-Projectile-UPM-packaging.md)
- **2026-12-11** - [Unity GPUSkin 的骨骼动画烘焙与播放原理](docs/u3d/Unity-GPUSkin-bone-animation-texture.md)
- **2026-12-11** - [Unity 弹道系统的设计与实现：轨迹、发射编排与可视化编辑器](docs/u3d/Unity-Projectile-system-design.md)
- **2026-12-10** - [Unity 效应工坊 RuneForge 的设计与实现](docs/u3d/RuneForge-framework-design.md)
- **2026-03-20** - [世界部队DrawCall分析和优化](docs/u3d/世界部队DrawCall分析和优化.md)
- **2025-10-13** - [DrawCall优化实战](docs/u3d/DrawCall优化实战.md)
- **2023-12-19** - [RenderDoc-调试](docs/u3d/RenderDoc-调试.md)
- **2022-04-29** - [unity性能优化总结](docs/u3d/unity性能优化总结.md)
- **2022-04-24** - [Unity脚本执行顺序](docs/u3d/Unity脚本执行顺序.md)
- **2022-04-24** - [unity脚本MonoBehaviour默认方法执行顺序测试](docs/u3d/unity脚本MonoBehaviour默认方法执行顺序测试.md)
- **2022-03-09** - [Unity渲染顺序](docs/u3d/Unity渲染顺序.md)
- **2022-03-06** - [xlua性能测试](docs/u3d/xlua性能测试.md)
- **2021-12-24** - [Unity-性能优化相关知识(转)](docs/u3d/Unity-性能优化相关知识(转).md)
- **2021-12-20** - [UGUI-Text换行问题](docs/u3d/UGUI-Text换行问题.md)
- **2021-12-20** - [Unity-Texture2D的SetPiexl严重耗时的优化方案](docs/u3d/Unity-Texture2D的SetPiexl严重耗时的优化方案.md)
- **2021-12-20** - [Unity平台宏定义常用说明](docs/u3d/Unity平台宏定义常用说明.md)
- **2021-12-20** - [unity矩阵变换从模型空间到屏幕空间的转换](docs/u3d/unity矩阵变换从模型空间到屏幕空间的转换.md)
- **2021-08-15** - [c++_structunion数据对齐](docs/u3d/c++_structunion数据对齐.md)
- **2021-07-08** - [UnityProfiler使用Android真机连接测试](docs/u3d/UnityProfiler使用Android真机连接测试.md)
- **2021-04-07** - [UGUI-Image图片置灰](docs/u3d/UGUI-Image图片置灰.md)
- **2021-04-07** - [UGUI优化-使用镜像图片](docs/u3d/UGUI优化-使用镜像图片.md)
- **2021-04-07** - [unity-脚本设置AssetBundleName和Variant](docs/u3d/unity-脚本设置AssetBundleName和Variant.md)
- **2021-04-07** - [xLua-第三方扩展的添加和编译](docs/u3d/xLua-第三方扩展的添加和编译.md)
- **2021-04-07** - [修改Prefab实例将Transform变为RectTransform](docs/u3d/修改Prefab实例将Transform变为RectTransform.md)
- **2020-12-13** - [CSharp命名规范手册](docs/u3d/CSharp命名规范手册.md)
- **2020-12-13** - [UGUI中CustomFont（BMFont）字体使用与制作](docs/u3d/UGUI中CustomFont（BMFont）字体使用与制作.md)
- **2020-12-13** - [UGUI事件介绍](docs/u3d/UGUI事件介绍.md)
- **2020-12-13** - [UGUI事件系统](docs/u3d/UGUI事件系统.md)
- **2020-12-13** - [UGUI使用富文本RichText](docs/u3d/UGUI使用富文本RichText.md)
- **2020-12-13** - [UGUI运用美术字体](docs/u3d/UGUI运用美术字体.md)
- **2020-12-13** - [Unity Editor和Player日志文件的存放](docs/u3d/Unity%20Editor和Player日志文件的存放.md)
- **2020-12-13** - [Unity-GameObject-销毁（Destroy）后的几种状态](docs/u3d/Unity-GameObject-销毁（Destroy）后的几种状态.md)
- **2020-12-13** - [Unity-使用Android-Splash](docs/u3d/Unity-使用Android-Splash.md)
- **2020-12-13** - [Unity-日志文件的存放](docs/u3d/Unity-日志文件的存放.md)
- **2020-12-13** - [UnityEditor-iOS-Xcode报错](docs/u3d/UnityEditor-iOS-Xcode报错.md)
- **2020-12-13** - [Unity中获取依赖信息出现其他未引用字体问题](docs/u3d/Unity中获取依赖信息出现其他未引用字体问题.md)
- **2020-12-13** - [Unity切入后台，切入前台，获取焦点，失去焦点等](docs/u3d/Unity切入后台，切入前台，获取焦点，失去焦点等.md)
- **2020-12-13** - [Unity判断机型是否为iPhoneX等](docs/u3d/Unity判断机型是否为iPhoneX等.md)
- **2020-12-13** - [Unity加载场景](docs/u3d/Unity加载场景.md)
- **2020-12-13** - [Unity和IOS交互char-作为方法返回值到CSharp中bug](docs/u3d/Unity和IOS交互char-作为方法返回值到CSharp中bug.md)
- **2020-12-13** - [Unity截屏](docs/u3d/Unity截屏.md)
- **2020-12-13** - [Unity粒子特效缩放](docs/u3d/Unity粒子特效缩放.md)
- **2020-12-13** - [unity--android获取电量和wifi信号强度](docs/u3d/unity--android获取电量和wifi信号强度.md)
- **2020-12-13** - [unity-3DCamera根据宽度适配(3D相机适配)](docs/u3d/unity-3DCamera根据宽度适配(3D相机适配).md)
- **2020-12-13** - [unity-Font-Test测试](docs/u3d/unity-Font-Test测试.md)
- **2020-12-13** - [unity-ios审核ipv6](docs/u3d/unity-ios审核ipv6.md)
- **2020-12-13** - [unity-响应Android返回键](docs/u3d/unity-响应Android返回键.md)
- **2020-12-13** - [unity-打包Android报错CommandInvokationFailure--Unable-to-convert-classes-i](docs/u3d/unity-打包Android报错CommandInvokationFailure--Unable-to-convert-classes-i.md)
- **2020-12-13** - [unity-模型显示锯齿问题](docs/u3d/unity-模型显示锯齿问题.md)
- **2020-12-13** - [unity3d中的LayerMask用法](docs/u3d/unity3d中的LayerMask用法.md)
- **2020-12-13** - [unity优化-相同模型的多个实例设置各自的颜色优化](docs/u3d/unity优化-相同模型的多个实例设置各自的颜色优化.md)
- **2020-12-13** - [unity创建新脚本自动添加版权声明，文件名，作者，创建时间等](docs/u3d/unity创建新脚本自动添加版权声明，文件名，作者，创建时间等.md)
- **2020-12-13** - [unity发布android版本-so静态库打不进去](docs/u3d/unity发布android版本-so静态库打不进去.md)
- **2020-12-13** - [unity和android交互bug](docs/u3d/unity和android交互bug.md)
- **2020-12-13** - [unity接入声网sdk视频bug](docs/u3d/unity接入声网sdk视频bug.md)
- **2020-12-13** - [unity禁止屏幕休眠](docs/u3d/unity禁止屏幕休眠.md)
- **2020-12-13** - [unity设置屏幕分辨率](docs/u3d/unity设置屏幕分辨率.md)
- **2020-12-13** - [unity读取StreamingAssets文本文件](docs/u3d/unity读取StreamingAssets文本文件.md)
- **2020-12-13** - [untiy-ios透明ui-的透明区域渲染错误](docs/u3d/untiy-ios透明ui-的透明区域渲染错误.md)
- **2020-12-13** - [使用TexturePacker命令行的一个坑](docs/u3d/使用TexturePacker命令行的一个坑.md)
- **2020-12-13** - [苹果内购](docs/u3d/苹果内购.md)

### Unity 编辑器扩展

- **2026-12-10** - [Unity 批量编辑器 FieldForge 实现原理：从差异预览到可撤销提交](docs/unity-editor/FieldForge-batch-editing.md)
- **2022-03-09** - [MeshRenderer在Inspector设置SorttingLayerName和SorttingOrder](docs/unity-editor/MeshRenderer在Inspector设置SorttingLayerName和SorttingOrder.md)
- **2021-12-20** - [SerializedObject获取所有属性](docs/unity-editor/SerializedObject获取所有属性.md)
- **2021-04-07** - [Unity编辑器扩展菜单项](docs/unity-editor/Unity编辑器扩展菜单项.md)
- **2020-12-13** - [unity编辑器-自定义Inspector面板](docs/unity-editor/unity编辑器-自定义Inspector面板.md)

### iOS 开发

- **2021-12-20** - [Xcode查看真机app沙盒内容，查看app缓存（Cache）文件](docs/IOS/Xcode查看真机app沙盒内容，查看app缓存（Cache）文件.md)
- **2021-12-20** - [xcode接sdk时报错Undefined-symbols-for-architecture-arm64-](docs/IOS/xcode接sdk时报错Undefined-symbols-for-architecture-arm64-.md)
- **2020-12-13** - [CSharp基础笔记](docs/IOS/CSharp基础笔记.md)
- **2020-12-13** - [IOS中Xcode-framework无法识别headers目录问题，头文件读不出来](docs/IOS/IOS中Xcode-framework无法识别headers目录问题，头文件读不出来.md)
- **2020-12-13** - [Xcode工程配置](docs/IOS/Xcode工程配置.md)
- **2020-12-13** - [Xcode项目发布App-Store商品审核](docs/IOS/Xcode项目发布App-Store商品审核.md)
- **2020-12-13** - [iOS-11-升级后无法真机调试（could-not-locate-device-support-files）](docs/IOS/iOS-11-升级后无法真机调试（could-not-locate-device-support-files）.md)
- **2020-12-13** - [ios-object-c-UIImage图片缩放](docs/IOS/ios-object-c-UIImage图片缩放.md)
- **2020-12-13** - [ios-object-c-获取App图标使用的图片名字AppIcon](docs/IOS/ios-object-c-获取App图标使用的图片名字AppIcon.md)
- **2020-12-13** - [ios-配置ItunesConnect添加应用](docs/IOS/ios-配置ItunesConnect添加应用.md)
- **2020-12-13** - [ios配置开发者证书及添加AppID](docs/IOS/ios配置开发者证书及添加AppID.md)

### 图形学

- **2021-12-20** - [DirectX环境搭建](docs/Graphics/DirectX环境搭建.md)

### 工具与系统

- **2024-03-15** - [Nodejs初始化配置](docs/other/nodejs初始化配置.md)
- **2022-08-29** - [六种常用设计模式](docs/other/六种常用设计模式.md)
- **2021-12-27** - [三次握手和四次挥手](docs/other/三次握手和四次挥手.md)
- **2021-04-07** - [Json的float单精度浮点数类型支持](docs/other/Json的float单精度浮点数类型支持.md)
- **2021-04-07** - [Sourcetree基本使用教程](docs/other/Sourcetree基本使用教程.md)
- **2021-04-07** - [Sourcetree安装教程（windows）](docs/other/Sourcetree安装教程（windows）.md)
- **2021-04-07** - [Windows创建点开头的文件或者点开头的文件夹](docs/other/Windows创建点开头的文件或者点开头的文件夹.md)
- **2021-04-07** - [mac设置Library 显示](docs/other/mac设置Library%20显示.md)
- **2021-04-07** - [win10-iis-http建站](docs/other/win10-iis-http建站.md)
- **2021-04-07** - [添加网络位置（共享目录）](docs/other/添加网络位置（共享目录）.md)
- **2021-04-07** - [申请TexturePacker免费注册码(2018年11月份申请的)](docs/other/申请TexturePacker免费注册码(2018年11月份申请的).md)
- **2020-12-13** - [3500个常用汉字(字体裁剪用)](docs/other/3500个常用汉字(字体裁剪用).md)
- **2020-12-13** - [GitHub-ssh失败Permission-denied-(publickey)](docs/other/GitHub-ssh失败Permission-denied-(publickey).md)
- **2020-12-13** - [LuaForWindows-安装报错](docs/other/LuaForWindows-安装报错.md)
- **2020-12-13** - [MAC-创建-IPv6-WIFI热点，不用以太网接口](docs/other/MAC-创建-IPv6-WIFI热点，不用以太网接口.md)
- **2020-12-13** - [SVN-trunk(主线)-branch(分支)-创建和合并教程](docs/other/SVN-trunk(主线)-branch(分支)-创建和合并教程.md)
- **2020-12-13** - [SVN无法提交--a和--so文件](docs/other/SVN无法提交--a和--so文件.md)
- **2020-12-13** - [Sourcetree-Mac安装跳过注册登陆和选择服务器](docs/other/Sourcetree-Mac安装跳过注册登陆和选择服务器.md)
- **2020-12-13** - [VS2013+LUA代码高亮配置教程](docs/other/VS2013+LUA代码高亮配置教程.md)
- **2020-12-13** - [VS2013创建新脚本自动添加版权声明，文件名，作者，创建时间等](docs/other/VS2013创建新脚本自动添加版权声明，文件名，作者，创建时间等.md)
- **2020-12-13** - [Xlua-线程问题](docs/other/Xlua-线程问题.md)
- **2020-12-13** - [linux gcc版本如何升级到gcc4.8.2](docs/other/linux%20gcc版本如何升级到gcc4.8.2.md)
- **2020-12-13** - [tar(child)-lbzip2-Cannotexec解决方法](docs/other/tar(child)-lbzip2-Cannotexec解决方法.md)
- **2020-12-13** - [win7安装Vs2015失败的解决方案(安装vs多个版本的问题)](docs/other/win7安装Vs2015失败的解决方案(安装vs多个版本的问题).md)
- **2020-12-13** - [用astash 画UML类图](docs/other/用astash%20画UML类图.md)

### 数学与图形学基础

- **2024-03-13** - [透视校正差值](docs/math/透视校正差值.md)
- **2021-12-20** - [LinearEyeDepth推导](docs/math/LinearEyeDepth推导.md)
- **2021-12-20** - [屏幕空间变换](docs/math/屏幕空间变换.md)
- **2021-12-20** - [法线变换矩阵推导](docs/math/法线变换矩阵推导.md)
- **2021-12-20** - [点乘和叉乘的计算和应用](docs/math/点乘和叉乘的计算和应用.md)
- **2021-12-20** - [透视投影变换推导](docs/math/透视投影变换推导.md)
- **2021-12-20** - [齐次坐标的意义](docs/math/齐次坐标的意义.md)
- **2021-08-15** - [两个平面矩形相交（不旋转）](docs/math/两个平面矩形相交（不旋转）.md)
- **2021-04-07** - [三角函数和差公式的推导](docs/math/三角函数和差公式的推导.md)
- **2021-04-07** - [基本求导法则与导数公式](docs/math/基本求导法则与导数公式.md)
- **2021-04-07** - [微分和积分数学公式大全](docs/math/微分和积分数学公式大全.md)
- **2020-12-13** - [线性代数的本质](docs/math/线性代数的本质.md)

### 数据结构与算法

- **2021-04-07** - [AVL树详解](docs/datastruct/AVL树详解.md)
- **2021-04-07** - [A星算法理解](docs/datastruct/A星算法理解.md)
- **2021-04-07** - [二叉查找树](docs/datastruct/二叉查找树.md)
- **2021-04-07** - [伸展树详解](docs/datastruct/伸展树详解.md)
- **2021-04-07** - [十大经典排序算法及比较与分析](docs/datastruct/十大经典排序算法及比较与分析.md)
- **2021-04-07** - [树和二叉树基本讲解](docs/datastruct/树和二叉树基本讲解.md)

### 数据结构基础

- **2021-04-07** - [浮点数的内存存储和运算](docs/datastructbase/浮点数的内存存储和运算.md)

### 系统基础

- **2021-12-20** - [ASCII，Unicode和UTF-8](docs/basesystem/ASCII，Unicode和UTF-8.md)
- **2021-04-07** - [多字节大小端说明](docs/basesystem/多字节大小端说明.md)
- **2021-04-07** - [深入理解计算机系统第二章部分练习题](docs/basesystem/深入理解计算机系统第二章部分练习题.md)
- **2020-12-13** - [URL编码与解码原理](docs/basesystem/URL编码与解码原理.md)
- **2020-12-13** - [为什么用补码，为什么有符号单字节最小是-128](docs/basesystem/为什么用补码，为什么有符号单字节最小是-128.md)
- **2020-12-13** - [位操作符介绍](docs/basesystem/位操作符介绍.md)
- **2020-12-13** - [位运算实现加减乘除](docs/basesystem/位运算实现加减乘除.md)
- **2020-12-13** - [十进制和二进制互相转换](docs/basesystem/十进制和二进制互相转换.md)
- **2020-12-13** - [原码、反码、补码和移码详解](docs/basesystem/原码、反码、补码和移码详解.md)

### 项目记录与随笔

- **2026-03-21** - [web开发笔记](docs/ANote/web开发笔记.md)
- **2025-12-23** - [日常笔记](docs/ANote/日常笔记.md)
- **2025-02-06** - [SSH笔记](docs/ANote/SSH笔记.md)
- **2024-07-22** - [NAS笔记](docs/ANote/NAS笔记.md)
- **2024-07-18** - [cloudflare反向代理工具](docs/ANote/cloudflare反向代理工具.md)
- **2024-07-05** - [Shell笔记](docs/ANote/Shell笔记.md)
- **2024-03-13** - [UI笔记](docs/ANote/UI笔记.md)
- **2024-01-26** - [Linux笔记](docs/ANote/Linux笔记.md)
- **2023-12-19** - [DrawCall优化实战演讲稿](docs/ANote/DrawCall优化实战演讲稿.md)
- **2023-08-14** - [DOTS笔记](docs/ANote/DOTS笔记.md)
- **2023-07-28** - [jenkins记录](docs/ANote/jenkins记录.md)
- **2023-04-27** - [IGG开发笔记](docs/ANote/IGG开发笔记.md)
- **2023-04-03** - [IGG性能分析笔记](docs/ANote/IGG性能分析笔记.md)
- **2023-01-05** - [EOC项目笔记](docs/ANote/EOC项目笔记.md)
- **2022-10-11** - [视频处理](docs/ANote/视频处理.md)
- **2022-09-01** - [设计模式笔记](docs/ANote/设计模式笔记.md)
- **2022-07-05** - [CSharp笔记](docs/ANote/CSharp笔记.md)
- **2022-06-27** - [EOC项目分析笔记1](docs/ANote/EOC项目分析笔记1.md)
- **2022-06-24** - [梳理](docs/ANote/梳理.md)
- **2022-03-30** - [Git笔记](docs/ANote/Git笔记.md)
- **2022-03-24** - [Shader案例](docs/ANote/Shader案例.md)
- **2022-03-24** - [Shader笔记2](docs/ANote/Shader笔记2.md)
- **2022-03-24** - [shader记录](docs/ANote/shader记录.md)
- **2022-03-10** - [SRPBatcher和GPUInstance](docs/ANote/SRPBatcher和GPUInstance.md)
- **2022-03-09** - [Shader笔记](docs/ANote/Shader笔记.md)
- **2022-03-09** - [unity编辑器笔记](docs/ANote/unity编辑器笔记.md)
- **2022-03-09** - [包体大小优化笔记](docs/ANote/包体大小优化笔记.md)
- **2022-03-06** - [PBR笔记](docs/ANote/PBR笔记.md)
- **2022-03-06** - [ParticleEffectForUGUI使用教程](docs/ANote/ParticleEffectForUGUI使用教程.md)
- **2022-03-06** - [golang笔记](docs/ANote/golang笔记.md)
- **2022-03-06** - [操作系统笔记](docs/ANote/操作系统笔记.md)
- **2022-03-06** - [日常使用命令](docs/ANote/日常使用命令.md)
- **2022-03-06** - [矩阵笔记](docs/ANote/矩阵笔记.md)
- **2022-02-12** - [caddy笔记](docs/ANote/caddy笔记.md)
- **2021-12-22** - [Unity-URP笔记](docs/ANote/Unity-URP笔记.md)
- **2021-12-20** - [00-Test](docs/ANote/00-Test.md)
- **2021-08-15** - [CSharp记录](docs/ANote/CSharp记录.md)
- **2021-08-15** - [Unity记录](docs/ANote/Unity记录.md)
- **2021-08-15** - [其他记录](docs/ANote/其他记录.md)
- **2021-08-15** - [问题](docs/ANote/问题.md)
- **2020-12-13** - [2018-09-26](docs/ANote/2018-09-26.md)
- **2020-12-13** - [socket测试结果](docs/ANote/socket测试结果.md)
- **2020-12-13** - [记录](docs/ANote/记录.md)

### 项目记录与随笔

详见 [ANote 栏目](docs/ANote/index.md)

