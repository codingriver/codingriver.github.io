---
title: "Unity 进入播放模式后，AI 为什么还在等？一次 UPilot 超时排查"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - MCP
  - 编辑器扩展
---

# Unity 进入播放模式后，AI 为什么还在等？一次 UPilot 超时排查

<!-- series-nav:start -->

> **UPilot 工程实践 · 第一卷**　**框架架构与设计原理**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 从系统分层走到真实请求，理解工程身份、主线程和任务归属。
>
> - [01　UPilot 架构设计](UPilot-architecture.md) · 读懂框架分层
> - [02　安装、配置与 Agent 集成](UPilot-introduction.md) · 接通并核对工程
> - [03　Unity MCP 调用架构](UPilot-mcp-architecture.md) · 追踪跨端请求
> - **04　生命周期与异步调度 · 定位重载和等待（当前篇）**
> - [05　可靠执行与任务所有权](UPilot-reliable-execution.md) · 判断任务与结果
>
> **阅读建议**　先读 **01 → 03**。排查就绪与重连看 **04**，设计工具的执行边界看 **05**。
>
> [上一篇](UPilot-mcp-architecture.md) · [下一篇](UPilot-reliable-execution.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

我这次碰到的超时有点奇怪。AI 让 Unity 进入播放模式。Unity 那边已经进入了 play，Server 还在等 enteringPlay。连接断开后又连上，认证一直成功，最后却报了超时。

如果只看最后一句 `service_operation_timeout`，很容易想到把超时从两分钟再往上加。把两边的日志按时间排到一起，能看到等待发生在什么位置。

## 壹、 一次启动，三种等待

下面是 2026 年 12 月 14 日 Unity 2022.3 测试工程的记录。时间统一用本地时间，去掉了机器路径、连接标识和无关消息。

| 时间 | 观察到的事件 |
| --- | --- |
| 10:16:32.584 | 收到进入播放的 playmode.set |
| 10:16:36.349 | 编辑器记录 PlayModeIdle |
| 10:16:37.165 | Unity 侧记录本地模式转到 play |
| 10:16:37.170 | 重连后的 Hello 认证成功 |
| 此后 | Server 等待 bootstrap，单次预算 7 秒 |
| 10:18:36.445 | 同步阶段耗尽服务操作总预算 |

这段记录里，一共出现了 15 次 Hello 认证成功，对应的初始化同步都没完成。启动调用自身还有 30 秒的等待上限，先报了 `PLAYMODE_START_TIMEOUT`。后面的服务操作继续消耗原有预算，最终停在 `Synchronizing`。

三个时间尺度分别约束单次同步、播放启动调用和服务操作。它们可以重叠，直接把 7 秒乘以 15 再加 30 秒，算不出时间线上的总耗时。

## 贰、 为什么认证成功后仍然不能接命令

开启 Domain Reload 进入播放模式时，编辑器进程可以仍在，但原来那一代托管对象和静态状态已经改变。UPilot 需要让 Server 重新拿到这次连接对应的工程、配置与编辑器状态。

```mermaid
sequenceDiagram
    participant U as Unity Editor
    participant S as Python Server
    U->>S: 重连与 Hello
    S-->>U: bootstrap 请求
    U->>U: 读取配置并构建状态快照
    U->>S: 发送快照
    S-->>U: ACK
    U->>U: 校验进程与当前连接身份
    U->>U: 提交 Ready
```

这是正常握手的顺序图。故障现场能确定 Hello 成功、同步未完成。旧日志缺了图中间几步，无法直接断定是哪一行 C# 没返回。

还有一条重要线索。那段时间里 Editor 更新仍有活动，Player 却一直停在第 2 帧。后台文件读取结束后，等待它的代码能不能继续运行？这个问题要看异步方法把后续工作交给了谁。

## 叁、 后台任务结束和主线程继续执行是两件事

看一个极小的例子。

```csharp
var settings = await Task.Run(ReadSettings);
BuildSnapshot(settings);
```

在带有同步上下文的线程进入这段代码，`await` 等到一个尚未完成的 Task，会安排后续代码在合适的上下文继续。文件读完，只说明生产结果的任务完成了。若恢复执行依赖的循环暂时不再推进，`BuildSnapshot` 就还没机会执行。

在 Unity 里，`EditorApplication.update` 和 Player 帧的推进条件有差别。结合现场记录，我把重点放在后台 PlayMode 下的异步恢复路径。这是有依据的排查方向。旧现场没有记录每一次 continuation 的入队和出队，不能声称已经锁定某个具体 await。

### 1. 让需要 Editor 的部分跟着 Editor 更新

这轮实验所用的 `EditorUpdateTask` 已能在公开仓库中查阅。它对配置读取、快照返回和 ACK 后进程校验等等待点做了加固。下面是其中的控制关系，省略泛型、异常传播和注销细节。[EditorUpdateTask 源码](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Core/EditorUpdateTask.cs)

```text
从 Editor 线程开始等待
  任务已经完成 → 直接读结果
  任务尚未完成 → 订阅 EditorApplication.update
      每次更新检查 IsCompleted
      完成后先解除订阅，再继续原来的方法
      域即将卸载时中断旧等待
```

内外两层都要看。如果外层在等编辑器更新，内层却卡在另一条没有被推进的恢复路径，外层依然拿不到最终结果。反过来，给所有 await 一律加 `ConfigureAwait(false)` 也有问题，后续访问 Unity API 时必须考虑线程归属。

### 2. 迟到的结果仍要检查身份

某次连接的配置读取很慢，下一次连接已经建立。旧结果现在回来了，还能把服务标成 Ready 吗？要重新核对操作、连接代次、会话、请求、快照及剩余时间。只有当前连接的确认才能提交状态。

这次调整保留原有期限，没有通过强制抢焦点、永久修改 `runInBackground` 或重放播放命令来掩盖等待。

## 肆、 新日志怎么读

开发工作树补了 `bootstrap.stage`。下面摘取写系列文章期间 Unity 6.3 的一次正常记录。耗时是各段相对自己的起点，单位为毫秒。

| 请求阶段 | 从收到请求起算 |
| --- | ---: |
| request_received | 0 ms |
| preferences_start | 9 ms |
| preferences_read | 11 ms |
| editor_resumed | 21 ms |
| snapshot_built | 23 ms |
| snapshot_sent | 27 ms |

| ACK 阶段 | 从收到 ACK 起算 |
| --- | ---: |
| ack_received | 0 ms |
| ack_verify_start | 9 ms |
| ack_verify_returned | 12 ms |
| ready_committed | 15 ms |

这个例子里，配置读取完成到编辑器恢复相隔约 10 毫秒。`snapshot_sent` 到 `ready_committed` 不能用 15 减 27，ACK 那一段重新开始计时了。对齐两个阶段要回到日志时间戳和相同的连接身份。

如果下次只看到 `preferences_read`，就优先查编辑器恢复、域卸载或连接过期。如果已经出现 `snapshot_sent`，则继续检查对端接收、ACK 和校验阶段。日志记录阶段、线程、帧号、焦点与暂停状态即可，无需写入凭据或通信正文。

这份成功记录来自另一版 Unity，当时窗口有焦点。它展示了新日志能区分哪些阶段，原 Unity 2022 后台卡住的条件还没有做修复验收。

## 伍、 客户端遇到超时怎么办

1. 先保存原命令和操作 ID。只读核对工程、进程、服务生命周期及当前模式，避免连到了刚开的另一个工程。
2. 若编辑器已经进入 play，先观察原操作和重连进度。一个启动请求丢失回包，不足以授权自动执行第二次启动。
3. 如果超时发生在改脚本后，回到[原写入批次](UPilot-ai-programming.md)查。`compiler_finished` 只是编译器回调完成，重载、恢复和错误核对可能仍在进行。看同一批次的终态和关联证据。
4. 如果测试已经取得 `runGuid`，按原 ID 查询结果。当前 Runner 空闲，不能说明上一轮测试通过了。

从 Bridge 握手和 Readiness 可以追到公开提交中的连接与准入逻辑。本文的阶段日志来自当时的实验环境，实际排查可按当前的编译、重载与就绪事件对照。[Bridge 握手](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Core/UPilotBridge.Handshake.cs) · [Readiness](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/Core/UPilotBridge.Readiness.cs)

## 当前开发版导读

排查新一轮重载时先核对公开端点的工程身份，再比较连接、Editor 状态与准入。记录原请求与原期限。重连可以依托同一 Server 的内存状态，新进程则需要依据仍可观察的持久证据诊断旧任务。当前版本的整体设计见 [可靠执行架构](UPilot-reliable-execution.md)。

> **Agent 规则模板**　连接恢复后回查原任务、编译批次或运行报告，不把新任务的结果归到旧请求。
