---
title: "Unity 网络消息反序列化优化：缓冲区复用与对象池"
date: "2023-04-27"
categories:
  - ANote
tags:
  - Unity
  - CSharp
  - 网络
  - 性能优化
  - 异步编程
comments: true
---
# Unity 网络消息反序列化优化：缓冲区复用与对象池

进入地图时，Unity 客户端需要解析一条包含 60 个地图对象的 Sproto 消息。原实现从接收、拆包到业务派发，多次复制字节数组并创建临时对象。改用可回收的流、复用解码缓冲区并池化常用协议对象后，在 Windows 10 的 Unity Editor 里对这条消息每帧解析 50 次，`NetData` 的 **GC Alloc 从 15.9 MB 降到 4.8 MB，约减少 70%**。同一组截图里，这个采样项的耗时从 484.02 ms 降到 478.46 ms。[完整测试对比](#performance)

<a id="_2"></a>
<a name="网络通信优化"></a>

## 壹、 Sproto 接收链路与分配来源

<a id="_3"></a>
<a name="通信反序列化分析"></a>

### 1. 从 Socket 回调到业务派发

1. **接收与拆包。** `SocketAsyncEventArgs` 异步收包，数据进入 `mReceiveBuffer`，再复制到 `mReadQueueBuffer` 拆包。拆包时新建 `packetData` 字节数组，再用 `MemoryStream` 包装。Socket 回调线程将它放入 `LockFreeQueue<MemoryStream>`，Unity 主线程取出后执行 `Decode`。
2. **处理数据。** `Decode` 先通过 `MemoryStream.ToArray()` 复制整段数据。解压前的拷贝、解压输出、解密输出和 Sproto 的 `unpack` 又分别创建新的缓冲区。
3. **解析协议。** 第一次 `unpack` 后解析 `Package` 和 `GateMessage`。一个 `GateMessage` 可以带多个 `MessageContent`，每项的 `_networkMessage` 都用新的 `byte[]` 存业务协议原始数据。随后再次 `unpack` 并反序列化具体业务对象，经 `RpcInfo` 封装后派发给业务层。

<details>
<summary>查看收发、拆包和反序列化的原始截图</summary>

![异步 Socket 的接收缓冲区 mReceiveBuffer](image/Unity-Sproto-buffer-pooling/2023-04-23-15-44-13.png)

![将接收数据复制到拆包缓冲区 mReadQueueBuffer](image/Unity-Sproto-buffer-pooling/2023-04-23-15-46-39.png)

![拆包后准备派发 packetData 的代码](image/Unity-Sproto-buffer-pooling/2023-04-23-16-15-48.png)

![HTTP 拆包路径中新建 packetData 数组](image/Unity-Sproto-buffer-pooling/2023-04-23-15-52-57.png)

![Socket 回调产生的消息进入接收队列](image/Unity-Sproto-buffer-pooling/2023-04-23-16-18-00.png)

![调用 MemoryStream.ToArray 读取消息](image/Unity-Sproto-buffer-pooling/2023-04-23-15-55-03.png)

![读取消息时的数组拷贝](image/Unity-Sproto-buffer-pooling/2023-04-23-15-56-41.png)

![发送时将负载复制到发送数组并包装为流](image/Unity-Sproto-buffer-pooling/2023-04-13-11-07-09.png)

![Sproto 拆包时新建字节数组并包装为流](image/Unity-Sproto-buffer-pooling/2023-04-13-11-11-06.png)

![解压前将输入复制到新缓冲区](image/Unity-Sproto-buffer-pooling/2023-04-23-15-58-56.png)

![解压阶段的缓冲区处理](image/Unity-Sproto-buffer-pooling/2023-04-23-16-00-10.png)

![解压结果写入新分配的缓冲区](image/Unity-Sproto-buffer-pooling/2023-04-23-16-00-42.png)

![解密输出缓冲区 outBuffer](image/Unity-Sproto-buffer-pooling/2023-04-23-16-03-28.png)

![Sproto 解包缓冲区 unpack_data](image/Unity-Sproto-buffer-pooling/2023-04-23-16-04-44.png)

![GateMessage 中的 MessageContent 列表](image/Unity-Sproto-buffer-pooling/2023-04-23-16-05-56.png)

![MessageContent 中存放原始协议数据的字节数组](image/Unity-Sproto-buffer-pooling/2023-04-23-16-10-48.png)

</details>

<a id="_4"></a>
<a name="通信反序列化优化"></a>

## 贰、 Buffer 复用与协议对象池

### 1. 跨线程传递的数据包用可回收的流

将承载 `packetData` 的 `MemoryStream` 换成 `RecyclableMemoryStream`，从池中取得底层缓冲区。Socket 回调写完数据后通过队列把流交给主线程。解码直接读取流中的有效数据，去掉 `ToArray()` 产生的整包拷贝。改造 Sproto 的反序列化接口，将 `MessageContent` 的原始数据字段从 `byte[]` 改成可复用的 `BufferStream`。原类型由工具生成，自定义版本命名为 `MessageContentEx`，避免与生成代码冲突。

跨线程交接时，入队后由消费者持有这个流。解码和所有引用其中数据的操作结束后，才能释放流并归还底层缓冲区。解析时按消息的有效长度读取，池里借到的缓冲区容量可能大于实际数据长度。

![Decode 优化前调用 ToArray，优化后读取缓冲区并使用流的有效长度](image/Unity-Sproto-buffer-pooling/2023-04-13-10-50-05.png)

### 2. 解码阶段用独立的工作缓冲区

解压前的拷贝、解压输出和解密输出各自使用一块常驻缓冲区。第一次 `unpack` 展开外层 `GateMessage`，第二次展开业务协议，两步分别使用一块缓冲区，避免解析内层消息时覆盖仍在读取的外层数据。

这些缓冲区按解码流程复用，适用于当时在 Unity 主线程串行执行的 `Decode`。若将解码改为并行，每个并发任务都需要独立的工作缓冲区。常驻容量也会占用内存，应和分配量一起观察。

### 3. 按生命周期选择入池对象

先将 `RpcInfo`、`GateMessage.request`、`GateMessage.response` 和 `MessageContentEx` 这类反序列化辅助对象纳入缓存池，再选取高频业务协议。归还前应清理字段、集合和缓冲区引用，等业务层用完再回收。

中期试过把 `MapObjectInfo` 所引用的内部协议也入池。这些嵌套类型会被多个协议共用，最终版本保留了它们原有的分配方式。另外一次尝试把 `MapObjectInfo` 的字典直接交给 `MapObjectInfoEntity`，造成业务异常。两个对象共享同一个字典时，一方修改内容，另一方也会读到变化。最终版本仍为 `MapObjectInfoEntity.heros` 创建独立字典。

![Sproto 缓存类型清单，包含 BufferStream、MessageContentEx 和部分高频业务类型](image/Unity-Sproto-buffer-pooling/2023-04-23-16-39-24.png)

<a id="performance"></a>

## 叁、 Unity Profiler 性能对比

### 1. 每帧解析 50 次地图初始化协议

测试环境为 Windows 10 的 Unity Editor。使用编号 1 的样本，每帧解析 50 次协议 ID 为 `30001` 的 `Map_ObjectInfo.request`，每条消息含 60 个 `MapObjectInfo`。下表摘录各阶段截图中 `NetData` 一行的读数。`GC Alloc` 表示采样范围内分配的托管内存，`Time ms` 是该行的总耗时。

| 方案 | GC Alloc | Time ms |
| --- | ---: | ---: |
| 优化前 | 15.9 MB | 484.02 ms |
| 中期，嵌套协议也入池 | 1.8 MB | 422.06 ms |
| 中期，进一步共享业务字典 | 1.5 MB | 415.43 ms |
| 最终版，选择性入池，业务字典独立 | 4.8 MB | 478.46 ms |

最终版比优化前少分配约 **11.1 MB**。中期的两组数字对应试验方案，其中共享字典的方案有业务异常。每个阶段各取截图中的一帧，原记录没有多轮耗时统计。对比能说明这次优化降低了托管分配，耗时的稳定变化和各项措施单独带来的收益需要另测。

<details>
<summary>查看四个阶段的 Unity Profiler 截图</summary>

![优化前 NetData 的 GC Alloc 为 15.9 MB，总耗时为 484.02 ms](image/Unity-Sproto-buffer-pooling/2023-04-11-16-51-18.png)

![中期将嵌套协议入池后，NetData 的 GC Alloc 为 1.8 MB，总耗时为 422.06 ms](image/Unity-Sproto-buffer-pooling/2023-04-12-21-57-40.png)

![中期共享业务字典后，NetData 的 GC Alloc 为 1.5 MB，总耗时为 415.43 ms](image/Unity-Sproto-buffer-pooling/2023-04-13-14-55-45.png)

![最终版 NetData 的 GC Alloc 为 4.8 MB，总耗时为 478.46 ms](image/Unity-Sproto-buffer-pooling/2023-04-23-15-37-32.png)

</details>

### 2. 游戏内采样

原记录把截图中 `Parse`、`GateMessage` 和 `Decode` 三项的 `GC Alloc` 相加，比较游戏内优化前和优化后的两次采样。

| Profiler 采样项 | 优化前 | 优化后第一次 | 优化后第二次 |
| --- | ---: | ---: | ---: |
| `Parse` | 212.2 KB | 95.7 KB | 85.4 KB |
| `GateMessage` | 29.2 KB | 18.4 KB | 1.2 KB |
| `Decode` | 13.6 KB | 0 B | 0 B |
| **三项合计** | **255.0 KB** | **114.1 KB** | **86.6 KB** |

图中的 `Calls` 列也有变化。例如 `GateMessage` 的次数依次是 1、17、1。表中数值是各次采样的分配量，计算单条协议的平均分配量需要控制消息内容和调用次数。

![游戏内优化前后截图，包含 Parse、GateMessage 和 Decode 的 Calls 与 GC Alloc](image/Unity-Sproto-buffer-pooling/2023-04-23-17-23-13.png)

### 3. PoolMgr 的键类型测试

另一次测试比较了 `PoolMgr.GetPool` 使用 `int` 和 `string` 作键的开销。截图中内层 `GetPool` 均调用了 120,000 次，采样总耗时分别是 **172.41 ms** 和 **633.12 ms**，两组均为 **0 B GC Alloc**。这组数字记录的是当时的池查找测试，与上面的协议解析采样各有自己的调用范围。

![PoolMgr 内层 GetPool 测试，int 和 string 键均调用 120000 次](image/Unity-Sproto-buffer-pooling/2023-04-25-16-40-28.png)

## 肆、 PureMVC

> 如果在 Mediator 里有很多对 View Component 的操作，可以在 View Component 里提供方法，再由 Mediator 调用。
>
> 如果一个 Mediator 对 Proxy 及其数据做了很多操作，可以将这些逻辑移到 Command。业务逻辑集中后，其他 Mediator 也可以复用这条命令。

参考资料见 [官方中文文档](http://puremvc.org/docs/PureMVC_IIBP_Chinese.pdf)、[C# 实现](https://github.com/PureMVC/puremvc-csharp-standard-framework)、[PureMVC 组织](https://github.com/PureMVC)、[PureMVC 用法笔记](https://blog.csdn.net/wangjiangrong/article/details/107686954)。

<a name="待分析"></a>

## 伍、 待分析

- [ ] C# 字符串暂存池与内存分配。[字符串暂存池](https://www.cnblogs.com/qjns/p/13125170.html) · [字符串的内存分配与暂存池](https://blog.csdn.net/xiaouncle/article/details/87832198)
- [ ] `CircularBuffer` 与 `LockFreeQueue<T>`。通信队列的两个示例是 `LockFreeQueue<MemoryStream>` 和 `LockFreeQueue<Const<TCPCommon.NETWORK_STATE>>`。
- [ ] [GCHandle](https://learn.microsoft.com/zh-cn/dotnet/api/system.runtime.interopservices.gchandle) 的用法。
- [ ] Sproto 的数据编码与 RPC。[Sproto](https://github.com/cloudwu/sproto) · [Skynet 中的 Sproto](https://zhuanlan.zhihu.com/p/345878937) · [Sproto RPC 用法](https://blog.codingnow.com/2015/04/sproto_rpc.html)
- [ ] 对比配置表的文件大小、反序列化耗时和内存峰值。候选方案包括自定义二进制、Unity Asset、Protobuf、其他协议和 SQLite。
- [ ] 分别记录协议序列化与反序列化、压缩与解压、现有 3DES 加解密流程的耗时和内存峰值。
