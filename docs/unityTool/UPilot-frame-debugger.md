---
title: "200 个 Image 会有多少次绘制？用 UPilot 和 Frame Debugger 检查合批"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - UGUI
  - 性能优化
---

# 200 个 Image 会有多少次绘制？用 UPilot 和 Frame Debugger 检查合批

<!-- series-nav:start -->

> **UPilot 工程实践 · 第三卷**　**可观测性与工程诊断**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 沿对象、CPU、渲染、资源、内存和画面分别取证。
>
> - [11　UI 属性与调用追踪](UPilot-ui-tracer.md) · 找出属性变化来源
> - [12　Profiler 与性能采集](UPilot-profiler.md) · 对照工作量与采样
> - **13　Frame Debugger 与渲染诊断 · 解释绘制变化（当前篇）**
> - [14　AssetProbe 资源审计](UPilot-assetprobe.md) · 确认精确引用
> - [15　Memory Explorer 内存分析](UPilot-memory-explorer.md) · 区分引用与持有
> - [16　视觉验证与基线管理](UPilot-visual-regression.md) · 比较截图并定位差异
>
> **阅读建议**　先确定需要哪种证据。调用看 **11**，性能看 **12 → 13**，资源与内存看 **14 → 15**，视觉比较看 **16**。
>
> [上一篇](UPilot-profiler.md) · [下一篇](UPilot-assetprobe.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

如果界面上有 200 个方向箭头，把 200 个 Image 合成一张 Mesh，能省多少次绘制？

我翻出 UPilot 在 Unity 2022.3 里采的三组 Frame Debugger 记录。最让我感兴趣的是前两组。一个用 200 个 Image，一个自己生成整张网格，两个窗口的截图居然一模一样。

![Game 视图中央的 200 个双色箭头，排成 10 列 20 行](image/UPilot-frame-debugger/arrow.png)

上图裁去了 Game 视图两侧的黑边。三组原始 PNG 都是 1280 × 720，文件 SHA256 相同。先确定最后显示的东西一致，再看 Unity 是怎么把它画出来的。

## 壹、 只改变箭头的组织方式

这组实验在 UPilotTest2022 的 `Assets/test.unity` 运行，Unity 2022.3.62f3c1，Built-in 管线。PlayMode 里程序生成一张箭头贴图，排成 10 × 20。三组都用 `UI/Default`。

| 组别 | 组织方式 | 要回答的问题 |
| --- | --- | --- |
| A | 200 个 Image 共用 Canvas | Unity 自己能合到什么程度 |
| B | 一份合并网格 | 手工拼顶点后，事件还会减少吗 |
| C | 每个箭头单独放进 Canvas | 拆开画布有什么影响 |

自己复现时，A 组可以先用一个 Screen Space Overlay 的 Canvas，复制同一张 Simple Image。用顶点色区分红绿，保持材质、纹理一致，中间别插 Mask 或其他图形。C 组给每个箭头加独立画布，保持位置和排序。即使暂时没写合并网格，也能先对照这两组。

## 贰、 从最后一个 Draw Mesh 往上找

### 1. 共用画布

![A 组的 Frame Debugger 显示 6 个事件，Canvas.RenderOverlays 下只有一个 Draw Mesh](image/UPilot-frame-debugger/shared.png)

左上角的 `Camera.Render` 有 4 个事件。展开 `UGUI.Rendering.RenderOverlays`，除清理外，`Canvas.RenderOverlays` 下面只剩一条 Draw Mesh。窗口选中的是第 6 个事件。

一个矩形有 4 个顶点，两个三角形共用 6 个索引。200 个矩形一共 800 个顶点、1200 个索引。此处读回的事件详情刚好是这两个数。

### 2. 每个箭头独立画布

![C 组的 Frame Debugger 右侧显示第 205 个事件，左侧连续出现 Draw Mesh](image/UPilot-frame-debugger/separate.png)

这里有个很容易误读的数字。最后一条事件的 Draw Call 仍然是 1。可它只画了 4 个顶点、6 个索引，刚好一个箭头。要知道整层 UI 有多少这样的事件，还得读完整个列表。

## 叁、 把事件数和单条详情分开记

| 组别 | 全帧事件 | Overlay Mesh 事件 | 末条顶点 / 索引 |
| --- | ---: | ---: | ---: |
| A · Images | 6 | 1 | 800 / 1200 |
| B · Combined | 6 | 1 | 800 / 1200 |
| C · SeparateCanvases | 205 | 200 | 4 / 6 |

C 组分了三页才读完。三组都只取了最后一条匹配事件的详细信息，均为 `detailsAvailable=true`，其中的 Draw Call 都是 1。表格中间统计的是指定路径下的 Mesh 事件，不能把 205 写成全帧绘制调用数，也不能把最后一条的 1 写成 C 组 UI 总数。

这组数据回答了开头的问题。**从 A 换到 B，Overlay Mesh 事件少了 0 条。** 在同一画布、同一纹理和材质下，UGUI 已经把这批箭头放到一起了。手工合并是否能降低布局、组件更新、重建或射线检测成本，需要给这些工作分别计时。

## 肆、 让 UPilot 采一帧

这组截图来自 0.3.78 本地开发工作树。单帧接口是当时的开发功能，先查工具列表和 `unity_rendering_capabilities.frameDebugger`。如果安装版里还没有这些接口，可以打开 Unity 的 **Window → Analysis → Frame Debugger**，按上面的路径人工对照。

> 只检查当前编辑器的一帧，允许临时暂停。列出 Overlay 路径下所有 Mesh 事件，读完分页，只取最后一条的顶点、索引、Shader 和绘制调用信息。完成后恢复原来的暂停状态。

1. 确认没有其他人已启用调试器，停止并发的 Profiler 录制。给 `unity_frame_debugger_start` 一个新的请求 ID 和本次服务的 `expectedServerLifecycleId`。
2. 用 `unity_frame_debugger_status` 等待 ready，记下 `snapshotId`。调用 `unity_frame_debugger_events` 时固定快照和筛选条件，沿 `nextOffset` 读到 −1。
3. 把原始事件的 `eventIndex` 给 `unity_frame_debugger_select`，确认选择生效，再读取 `unity_frame_debugger_details`。窗口的 #205 在 API 里是 204。筛选结果的行号也不能代替这个下标。
4. 无论读详情是否成功，最后都用原请求调用 `unity_frame_debugger_stop`，核对 `cleanup=verified` 和原先的暂停状态，之后再切下一组。

## 伍、 遇到项目里的合批问题怎么查

如果实际项目里 A 组就出现了几十条事件，我会先在相邻两条的详情里比较纹理、材质和裁剪状态，再看它们之间是否插入了必须保持顺序的透明图形。先找出第一处分开的地方，改一个条件后回到同一个镜头复查。

换成场景里的大量相同模型，还可以用 [Rendering Diagnostics 示例](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Samples~/RenderingDiagnostics/README.md) 对照普通渲染、静态合批和实例化。示例的每组工作量是 100 个三角形，预热 60 帧，采集 300 帧，重复三轮。那是另一套实验，先检查当前渲染管线能否提供指定计数器。耗时变化可以参考[Profiler 的逐帧采集方法](UPilot-profiler.md)。

## 当前开发版导读

公开源码已包含 Frame Debugger MCP 工具。使用前查看当前工具目录、模块开关与渲染能力。隔离实验依次固定场景工作量、预热、帧数、轮数，表格同时给出管线和可用计数器。每轮读原始测量后再比较，缺少计数器时保留缺失状态。[工具注册源码](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/upilotserver~/src/upilot_mcp/mcp_tools/rendering_diagnostics_tools.py)

> **Agent 规则模板**　先核对当前管线与可用指标，再记录帧事件、计数范围和渲染耗时。
