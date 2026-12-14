---
title: "从零理解 Unity MCP：AI 是如何控制 Unity Editor 的"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - MCP
  - 编辑器扩展
---

# 从零理解 Unity MCP：AI 是如何控制 Unity Editor 的

场景里明明有一盏 Directional Light，AI 却告诉我灯光数量是 0。

这个现象用 Unity 的默认场景就能复现。给 [UPilot](UPilot-introduction.md) 的 `unity_scene_summary` 传一个参数 `maxNodes=1`。我在 Unity 6.3 里试了一次，工具调用成功，`lights` 果然返回了 0。去掉这个参数，结果又变成了 1。

这一篇顺着这次调用读源码。读完可以回答三个问题。谁决定只看一个节点？谁能读到还没保存的场景？AI 怎么知道这份结果够不够回答问题？

## 壹、 客户端先知道能调用什么

安装和连接步骤见[第一篇](UPilot-introduction.md)。连接建立后，MCP 客户端通过 `tools/list` 获取工具名、描述和参数结构。模型决定要看场景时，客户端可以发出下面这条 JSON-RPC 请求。这里省去了初始化和 HTTP 会话信息。

```json
{
  "jsonrpc": "2.0",
  "id": 17,
  "method": "tools/call",
  "params": {
    "name": "unity_scene_summary",
    "arguments": { "maxNodes": 1 }
  }
}
```

这条消息里没有 Unity 工程路径。我们本机同时开着 Unity 2022.3 和 Unity 6.3，两个服务都能列出这个工具。所以我会先用 `unity_mcp_status` 核对 `paths.unityProjectAbsolute`、`connected` 和 `serverReady`。想知道当前能否执行某类操作，再让 `unity_ensure_ready` 检查所需的编辑器模式。

## 贰、 从 Python 找到 C# 的入口

```mermaid
flowchart TD
    A["MCP 客户端"] -->|"unity_scene_summary"| P["Python Server"]
    P -->|"WebSocket 请求"| B["Unity Bridge 分发命令"]
    B -->|"EnqueueTracked"| E["Editor 主线程读取场景"]
    E -->|"完成 Task"| F["Bridge 带上请求 ID 回传"]
    F --> G["Server 返回 JSON-RPC 响应"]
```

### 1. Python 负责把问题送过去

先打开 [resource_tools.py](https://github.com/codingriver/upilot/blob/v0.3.78/upilotserver~/src/upilot_mcp/mcp_tools/resource_tools.py)，搜 `unity_scene_summary`。它把 `maxNodes` 转成 Python 参数 `max_nodes`，交给门面层。接着在 [resource_service.py](https://github.com/codingriver/upilot/blob/v0.3.78/upilotserver~/src/upilot_mcp/domain/resource_service.py) 里搜 `scene_summary`。

这里有两个值得记住的字符串。`new_id("req")` 给内部请求分配 ID，`resource.sceneSummary` 是发给 Unity 的命令名。上面 JSON-RPC 的 `17` 由客户端选定。查 Bridge 日志时，应该找内部请求或命令的关联记录。

### 2. Unity 注册同名命令

拿 `resource.sceneSummary` 在 Editor 目录搜索，会找到 [UPilotResourceService.cs](https://github.com/codingriver/upilot/blob/v0.3.78/Editor/Core/UPilotResourceService.cs) 里的注册语句。

```csharp
_bridge.Router.Register("resource.sceneSummary", HandleSceneSummaryAsync);
```

跟进处理函数。下面保留了读场景和任务完成的关键部分，省略请求反序列化及发送失败的处理。

```csharp
var completion = new TaskCompletionSource<SceneSummaryResult>();
_bridge.EnqueueTracked(id, () =>
{
    try
    {
        var scenes = new List<Scene>();
        for (int i = 0; i < SceneManager.sceneCount; ++i)
            scenes.Add(SceneManager.GetSceneAt(i));
        completion.SetResult(UPilotSceneSummaryService.Summarize(scenes, request));
    }
    catch (Exception ex) { completion.SetException(ex); }
});
await _bridge.SendResultAsync(id, "resource.sceneSummary",
                              await completion.Task, token);
```

把 `EnqueueTracked` 当成分界线看。收到网络消息时可以先解析参数。到了 [Bridge](https://github.com/codingriver/upilot/blob/v0.3.78/Editor/Core/UPilotBridge.cs) 在编辑器更新中处理队列的时机，才访问 Unity 对象。等待中的处理函数通过 `completion.Task` 收到结果或异常。

这里如果在主线程上用 `.Result` 卡住，队列又需要下一次编辑器更新才能执行，就会形成互相等待。把函数声明成 `async` 也不会自动解决主线程调度问题。

## 叁、 灯光在哪一步消失了

[UPilotSceneSummaryService.cs](https://github.com/codingriver/upilot/blob/v0.3.78/Editor/Core/UPilotSceneSummaryService.cs) 拿到加载中的场景，按照节点和时间预算遍历。场景可以还没存盘，返回的相机示例里 `scenePath` 就是空字符串。

我在同一场景连续做了两次查询，默认预算为 2000 个节点、100 毫秒、最多 12 个示例。

| 回包字段 | 默认参数 | maxNodes 为 1 |
| --- | --- | --- |
| knownRootCount | 2 | 2 |
| nodesVisited | 2 | 1 |
| componentsVisited | 6 | 3 |
| cameras | 1 | 1 |
| lights | 1 | 0 |
| coverageComplete | true | false |
| truncationReason | 空 | node_budget |

这次先访问到了 Main Camera。遍历预算用完，灯光还没轮到。第二次的 `countScope` 是 `visited_nodes_only`，准确的说法是“已访问的一个节点里没发现灯光”。换个场景，先访问到的对象也可能换掉。

写客户端时可以把这个判断放在生成自然语言之前。

```python
def describe_lights(data):
    n = data["lights"]
    if data["coverageComplete"]:
        return f"已加载场景中有 {n} 盏灯"
    return f"已检查 {data['nodesVisited']} 个节点，发现 {n} 盏灯，范围不完整"
```

## 肆、 给自己的工具也留一个范围字段

假设要加一个“查找缺失脚本”的工具，我会先设计它查什么。只看当前加载的场景，还是连项目里的 Prefab 一起查？停在第 100 个对象时，已检查数量、命中数量、停止原因和示例列表要分开返回。否则“没有示例”很容易被误读成“工程干净”。

调试时可以沿着上面的图逐段缩小范围。工具列表里没有名字，先核对客户端连接和工具注册。能发请求却收不到结果，查内部 ID 对应的分发与主线程执行记录。结果回来但结论奇怪，先看覆盖范围。本文这盏灯，在第三步就找到了。

---

[上一篇 · 追踪 UI 属性](UPilot-ui-tracer.md) · [UPilot 系列 4/12](UPilot-introduction.md#upilot-series) · [下一篇 · YAML 登录测试](UPilot-flow-automation.md)
