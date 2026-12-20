---
title: "我开源了一个 Unity AI 自动化工具 UPilot，让 AI 直接操作 Unity 编辑器"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - MCP
  - AI
  - 编辑器扩展
---

# 我开源了一个 Unity AI 自动化工具 UPilot，让 AI 直接操作 Unity 编辑器

<!-- series-nav:start -->

> **UPilot 工程实践 · 第一卷**　**框架架构与设计原理**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 从系统分层走到真实请求，理解工程身份、主线程和任务归属。
>
> - [01　UPilot 架构设计](UPilot-architecture.md) · 读懂框架分层
> - **02　安装、配置与 Agent 集成 · 接通并核对工程（当前篇）**
> - [03　Unity MCP 调用架构](UPilot-mcp-architecture.md) · 追踪跨端请求
> - [04　生命周期与异步调度](UPilot-domain-reload.md) · 定位重载和等待
> - [05　可靠执行与任务所有权](UPilot-reliable-execution.md) · 判断任务与结果
>
> **阅读建议**　先读 **01 → 03**。排查就绪与重连看 **04**，设计工具的执行边界看 **05**。
>
> [上一篇](UPilot-architecture.md) · [下一篇](UPilot-mcp-architecture.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

在 Unity 里摆 25 个立方体，排成 5 行 5 列。接着告诉 AI，再把**刚才那 25 个**摆成一个圆，颜色跟着方块走。

![UPilot 在 Unity 中把五排彩色立方体重新排成一圈，每排的五个同色方块在圆上连成一段](image/UPilot-introduction/grid-to-ring.gif)

看左下角的青色方块。它是方阵里的第一个，最后跑到了圆环右侧。只看这张动图，能确定 AI 移动了原来的方块，还是删掉它们又建了一批吗？

我在改动前后各让 AI 问了 Unity 一次。两次返回的 `Cube_00` 实例 ID 都是 `4294964214`，坐标从 `(-4, 0.6, -4)` 变成了 `(7, 0.6, 0)`。另外 24 个也可以逐一核对。这就是我开发 [UPilot](https://github.com/codingriver/upilot) 想解决的问题。AI 操作完编辑器，还能回到同一个工程里检查自己做得对不对。

这是 UPilot 系列的安装与上手篇。下面从安装讲到第一次操作，最后回到 Unity 核对这 25 个方块。

UPilot 已公开源码，采用 MIT 许可证。仓库里可以查看 Unity 包、MCP Server、Flow、分发 Skill 和示例。遇到安装或运行问题时，可在 Issues 附上 Unity 版本、包来源以及脱敏后的错误摘要。[UPilot 开源仓库](https://github.com/codingriver/upilot) · [许可证](https://github.com/codingriver/upilot/blob/main/LICENSE.md) · [问题反馈](https://github.com/codingriver/upilot/issues)

## 壹、 我为什么要做 UPilot

用 AI 写 Unity 代码时，我经常充当一个传话人。AI 改完脚本，我切回 Unity 等编译，把 Console 里的错误复制过去。编译通过后我再点一次运行，发现画面不对，又要截一张图，补充一句“这个对象是运行时创建的，你在场景文件里找不到”。

拿上面的方阵来说，在项目里搜索 `Cube_00` 很可能什么也搜不到。它只在这次 PlayMode 中存在。要知道它挂在哪个父节点下、实际位置是多少，最直接的办法就是问正在运行的 Unity。

于是我把 UPilot 做成了一个开源的 Unity 编辑器扩展。装进工程后，Codex、Claude Code、Cursor、OpenCode 等客户端可以通过 MCP 调用一组 Unity 工具。MCP 是模型上下文协议，放在这个例子里，可以简单理解成一套约定，AI 能据此知道有哪些工具可用、调用时要给哪些参数，以及怎样读取返回结果。

## 贰、 哪些事情可以交给 AI

我通常会把“做什么”和“做完看什么”写在同一条需求里。下面几个例子都可以从日常开发中直接拿来用。

| 开发时遇到的问题 | 让 AI 做的事 | 希望拿到的结果 |
| --- | --- | --- |
| 打开别人做的场景，不熟悉层级 | 查看已加载场景，查找指定对象 | 场景名、对象路径、组件和缺失脚本 |
| 改了脚本，想知道能否运行 | 等待本次编译结束，读取错误 | 出错的文件、行号和错误信息 |
| 改了相机，担心 UI 被裁掉 | 运行场景，截取 Game 视图 | 玩家实际能看到的画面 |
| 修了一个只在特定条件下触发的问题 | 查找并运行对应的测试 | 具体跑了哪些测试，哪条断言失败 |

比如之前写 [RuneForge 的框架设计](../u3d/RuneForge-framework-design.md) 时，我用 UPilot 调用 Unity Test Framework 跑了 10 项测试。其中一项让两个战场共用同一份配置，销毁 A 之后继续推进 B，检查它的计时是否还正常。这个问题看一张游戏截图很难回答，写一条断言就清楚了。

这次先从最容易看到变化的方块开始。

## 叁、 通过 Package Manager 安装

准备一个可以随时退出运行模式的测试工程。UPilot 的最低 Unity 版本是 2022.3。本文的安装界面来自 Windows 上的 Unity 2022.3，立方体演示用的是 Unity 6.3 和 URP。通过 Git URL 安装前，先确认 Unity 能调用 Git。

1. 打开 **Window → Package Manager**。
2. 点击左上角的 **+**，选择 **Add package from git URL...**。
3. 输入下面的地址，点 **Add**，等待 Unity 导入并完成编译。

```text
https://github.com/codingriver/upilot.git#3a948379f404999c06981cc063f0ccda542adde2
```

![Unity Package Manager 左侧选中 Codingriver 下的 UPilot，右侧显示包名和版本 0.3.78](image/UPilot-introduction/package-manager.png)

截图里的 `Local` 表示当时引用的是本地源码。通过 Git 地址安装后，核对包名 `io.github.codingriver.upilot` 和版本字段 `0.3.78`。截至 2026-12-20，公开仓库暂无 Git 标签或 Release，上面的完整提交号用于固定源码。想跟随默认分支可以使用 `https://github.com/codingriver/upilot.git#main`，复现实验时建议保留固定提交号。[固定源码提交](https://github.com/codingriver/upilot/commit/3a948379f404999c06981cc063f0ccda542adde2) · [公开包清单](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/package.json)

## 肆、 配置 Agent，先认准工程

### 1. 在 Unity 里启动服务

首次导入后会打开设置窗口。如果窗口没有出现，从菜单 **UPilot → 打开 UPilot** 进入。保留端口自动分配和 Server 环境自动配置，点击 **自动配置并启动**。首次准备 Python 环境和相关依赖可能需要一点时间。

窗口里有一个选项叫 **允许 Agent 通过 MCP 修改当前 Unity 项目**。只想查看项目时可以取消勾选。后面的场景演示需要允许写入，建议先在独立测试工程里尝试。

![Unity 2022.3 中的 UPilot 主面板，服务已连接，MCP 地址为 8014，四种 Agent 的项目配置均已完成](image/UPilot-introduction/agent-setup.png)

这里容易混淆两个状态。面板上方的“服务已连接”说明 Unity 和本地服务已经连上。下方的“已配置”说明对应客户端的项目配置已经准备好。客户端是否加载了工具，还需要实际调用一次。首次配置后，重启 Agent 客户端或重新加载当前项目窗口。

### 2. 同时开着两个 Unity 工程怎么办

上图的地址是 `http://127.0.0.1:8014/mcp`。再看我同时打开的另一个工程。

![Unity 6.3 测试工程的 UPilot 面板，连接地址为 http://127.0.0.1:8011/mcp](image/UPilot-introduction/mcp-address.png)

两边的服务都正常，端口却不同。接下来我要在第二个工程里摆方块，所以先在这个工程的 Agent 会话里发一条只读请求。

> 请调用 `unity_mcp_status`，告诉我 connected、serverReady、当前 Unity 版本和 paths.unityProjectAbsolute。再列出已加载的场景和相机。只读，不修改工程。

这次两边的 `connected` 和 `serverReady` 都是 `true`。我对照了工程完整路径，确认 `UPilotTest2022` 用的是 Unity 2022.3.62f3c1，`UPilotTest` 用的是 Unity 6000.3.30f1。下面只列出工程目录名。

| 工程 | MCP 端口 | 初始场景 |
| --- | --- | --- |
| UPilotTest2022 | 8014 | `Assets/test.unity` |
| UPilotTest | 8011 | `Untitled`，尚未保存 |

**以自己工程面板上的地址和返回的完整路径为准。** 如果路径不对，先检查客户端打开的工作目录和项目级 MCP 配置。切换到另一个 Unity 窗口，并不会把已经建立的 MCP 连接也切过去。

## 伍、 用两句话改一次场景

### 1. 先摆一个方阵

开始之前，`UPilotTest` 的 Hierarchy 里只有两个对象。调用 `unity_scene_summary`，结果是 1 个场景、2 个节点、1 台相机和 1 盏灯。

![演示前的 Untitled 场景，只有 Main Camera 和 Directional Light](image/UPilot-introduction/scene-before.png)

下面是整理后可以直接复制的需求。自己的场景如果已经放了业务对象，先换到空白测试场景。

> 进入 PlayMode，在临时场景 UPilotDemo 中创建父节点 CubeGroup。创建 25 个边长 1.2 的立方体，按行命名为 Cube_00 到 Cube_24。在 XZ 平面排成居中的 5×5 方阵，中心间距为 2，Y 坐标为 0.6。每排一种颜色，依次用青、蓝、紫、红、黄。加一块深色地面 Stage，调整主相机和方向光，拍一张能看到全部方块的图。读回并保留每个方块的实例 ID、父节点和坐标。不要保存场景，先保持运行。

![正交相机拍到的五行五列方阵，每排有五个相同颜色的立方体](image/UPilot-introduction/grid.png)

这里的间距指两个方块**中心之间的距离**。边长为 1.2，中心间距为 2，两个相邻方块之间还剩 0.8。第一行的 X 坐标依次是 `-4、-2、0、2、4`，整排的 Z 坐标是 `-4`。方块中心抬高 0.6，底面正好贴在地面上。

再读一次场景摘要，节点数从 2 变成了 **29**。多出的 27 个对象里，25 个是方块，剩下两个是地面 `Stage` 和父节点 `CubeGroup`。把 Hierarchy 展开就能一一对上。

![UPilotDemo 下有地面 Stage 和 CubeGroup，展开后是 Cube_00 到 Cube_24，选中了中间的 Cube_12](image/UPilot-introduction/hierarchy.png)

### 2. 让同一批方块围成一圈

> 保持运行。只移动和旋转 CubeGroup 下面已有的 25 个方块，保留名字和颜色。以原点为圆心，在 XZ 平面围成半径为 7 的圆，Y 仍为 0.6。Cube_00 从 X 轴正方向开始，按编号向 Z 轴正方向排列。调整正交相机让整个圆入镜。再拍一张图，并把每个对象的 ID 和位置与上一次记录对照。

![原先的五排立方体围成半径为 7 的圆，每种颜色在圆上占五个位置](image/UPilot-introduction/ring.png)

这里有一个值得留意的细节。第一排有五个青色方块，改成圆环后，它们占了相邻的五个位置。如果名称按字符串排序，`Cube_10` 很容易排在 `Cube_2` 前面。所以我从一开始就用两位数给它们编号。

### 3. AI 在 Unity 里实际执行了什么

单独创建对象可以用 `unity_gameobject_create`。这次还要反复计算 25 个位置、旋转和相机取景，我让 UPilot 用 `diagnostic_module` 在当前运行会话中编译了一段临时 C#，再通过 `unity_reflection_call` 调用它的排列方法。下面摘出计算起点和终点的部分，`i` 从 0 到 24。

```csharp
float a = 2 * Mathf.PI * i / 25;
var start = new Vector3(2 * (i % 5 - 2), 0.6f, 2 * (i / 5 - 2));
var end = new Vector3(7 * Mathf.Cos(a), 0.6f, 7 * Mathf.Sin(a));
```

一圈有 360°，相邻方块相差 14.4°。最后一个用的是第 24 个角度间隔，再走一步才回到起点。这里如果把分母写成 24，首尾两个方块就会叠在一起，Hierarchy 里却依然有 25 个对象。

为了做开头的动图，我把从方阵到圆环的过渡分成 32 步，中间给不同列加了一点高度差，再用 `unity_snapshot_capture` 连同起始画面采集了 33 张相机图。GIF 按步骤合成，播放速度和 Agent 调用工具的耗时无关。只想得到最终场景时，直接设置终点坐标即可。

> **注意**　临时模块会在编辑器中执行完整的 C#，只适合可信代码。这次没有把演示脚本写进工程的 Assets，退出 PlayMode 后也不保留这些方块。

## 陆、 怎样确认改对了

### 1. 先看正中间的紫色方块

选中 `Cube_12`。它原来在第三行第三列，正好位于方阵中心。变化后它走了 12 个角度间隔，也就是 172.8°，所以应该在圆的左侧，Z 坐标略大于 0。

![同一个 Cube_12 的 Inspector，左边位于方阵中心，右边移动到圆上，缩放保持 1.2](image/UPilot-introduction/cube-12.png)

我另外调用了两次 `unity_gameobject_find`，用 `Cube_` 查找对象，返回上限设为 60。两次都返回了 25 条，`truncated` 都为 `false`。下面摘出其中四条，坐标只列 X 和 Z，保留四位小数。

| 对象 | 前后相同的实例 ID | 方阵 (X, Z) | 圆环 (X, Z) |
| --- | --- | --- | --- |
| Cube_00 | `4294964214` | (−4, −4) | (7, 0) |
| Cube_06 | `4294964154` | (−2, −2) | (0.4395, 6.9862) |
| Cube_12 | `4294964094` | (0, 0) | (−6.9448, 0.8773) |
| Cube_24 | `4294963974` | (4, 4) | (6.7801, −1.7408) |

按名称逐个对照，25 个实例 ID 都没变，父节点 ID 都是 `4294964228`，与单独查到的 `CubeGroup` 一致。拿未取整的读回值计算每个方块到圆心的水平距离，与 7 相差最多约 **0.00000043 个 Unity 单位**。再按编号核对目标坐标，25 个都落在各自的位置上。

实例 ID 只用来比较同一次运行中的对象。你在自己的工程里重做这个实验，ID 会不同。

### 2. 最后再看 Game 视图

前面的两张大图来自指定相机。这个工程的 Game 视图是 9∶16 竖屏，沿用横图的正交相机尺寸，左右两侧可能被裁掉。我把相机的 `Orthographic Size` 分别调到 11 和 15.5，又采集了两张 720×1280 的 Game 视图。

![两张 Unity Game 视图并排对照，左边的方阵和右边的圆环在竖屏宽度内都完整可见](image/UPilot-introduction/game-view.png)

上图只裁掉了上下的空白，保留了左右边界。可以自己算一下取景范围。圆环左右两端还要算上方块自身的宽度，半宽至少要留出约 7.6。竖屏里尺寸设成 15.5，画面半宽是 `15.5 × 9 / 16 ≈ 8.72`，能留出一些余量。

把两组数据对照完，记得收尾。

> 请清理这次演示创建的对象和临时场景，恢复相机和灯光，关闭这次创建的临时模块和会话。查一下还有多少个名称包含 Cube_ 的对象，再退出 PlayMode，确认原场景的节点数和保存状态。

本次演示清理后，`Cube_` 匹配数回到了 0，原场景仍然只有两个节点，`isDirty` 为 `false`。

## 柒、 一条请求怎样到达 Unity

以第一次读取场景为例，整个过程可以画成下面这张图。

```mermaid
sequenceDiagram
    participant A as AI 客户端
    participant S as 本地 MCP Server
    participant B as Unity Bridge
    participant E as Unity 主线程
    A->>S: unity_scene_summary
    S->>B: resource.sceneSummary
    B->>E: 将查询放入主线程队列
    E->>E: 遍历已加载的场景和节点
    E-->>B: 节点数、相机、灯光和扫描范围
    B-->>S: 返回本次请求的结果
    S-->>A: 场景摘要
```

AI 客户端通过面板上的 HTTP 地址访问本地 Python 服务。服务再通过 WebSocket 与 Unity 里的 Bridge 通信。Unity 的场景 API 需要在主线程调用，所以 Bridge 收到这条查询后，会把工作放进队列，等编辑器更新时再执行。

想顺着源码读，可以先看 Python 端的 [unity_scene_summary](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/upilotserver~/src/upilot_mcp/mcp_tools/resource_tools.py)，再看 Unity 端的 [HandleSceneSummaryAsync](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Core/UPilotResourceService.cs)。在后者里能看到 `EnqueueTracked` 和 `SceneManager.GetSceneAt`。这也解释了为什么刚创建、还没保存的临时场景能出现在结果里。

场景大了，一次查询可能只遍历一部分节点。本文读到 29 个节点时，返回的 `coverageComplete` 为 `true`。遇到它为 `false` 的情况，先检查扫描范围，别急着把已访问的数量当成整个场景的总数。

## 捌、 从自己的工程开始

第一次在实际项目里使用 UPilot，我建议先让 AI 找一个你熟悉的对象，比如主界面的开始按钮。

> 只读检查当前工程。先告诉我工程完整路径，再找出场景中所有名为 StartButton 的对象，包括未激活对象。列出各自的层级路径和组件。如果没有找到，说明你查了哪些场景、结果有没有被截断。

这样只需对照一次 Hierarchy，就能知道它连的是哪个工程，查到的是哪个按钮。[编译和测试实战](UPilot-ai-programming.md)把这套方法用到代码修改上，从一条编译错误开始，一直跟到 Unity 测试给出结果。

[官方配置说明](https://github.com/codingriver/upilot#首次配置教程) · [变更记录](https://github.com/codingriver/upilot/blob/main/CHANGELOG.md)

立方体实验使用当时的 UPilot 0.3.78 本地开发源码，在 Unity 6000.3.30f1、URP 17.6.0 的 Editor PlayMode 中完成。截图、实例 ID 和坐标来自该轮运行。公开源码链接作为现在安装与阅读实现的入口。

<a id="upilot-series"></a>

## 玖、 UPilot 系列阅读目录

本系列目录已经移到 [UPilot 导论与全系列索引](UPilot-engineering.md#series)。

## 当前开发版导读

从导论开始，可以按任务选择安装与配置、工具能力、Flow、扩展开发和测试套件。本文的立方体实验保留了当时的 Editor 与部署环境。

安装后先核对实际包路径、当前 Python Server 的版本与工程身份，再查看 Agent 本地安装的规则和 Skill 是否已同步。同名工程可以共存，核对完整工程路径及对应的端点。系列导论记录了公开提交、包版本和历史实验环境。

> **Agent 规则模板**　先确认工程、端点与 Skill 版本。只读查询时保留现场，明确请求的改动完成后按原对象身份回读。
