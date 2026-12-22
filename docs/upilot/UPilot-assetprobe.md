---
title: "Unity 批量替换 Sprite：用 AssetProbe 找出嵌套 Prefab 里的引用"
date: "2026-12-14"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
  - Prefab
  - 编辑器扩展
---

# Unity 批量替换 Sprite：用 AssetProbe 找出嵌套 Prefab 里的引用

<!-- series-nav:start -->

> **UPilot 工程实践 · 第三卷**　**可观测性与工程诊断**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 沿对象、CPU、渲染、资源、内存和画面分别取证。
>
> - [11　UI 属性与调用追踪](UPilot-ui-tracer.md) · 找出属性变化来源
> - [12　Profiler 与性能采集](UPilot-profiler.md) · 对照工作量与采样
> - [13　Frame Debugger 与渲染诊断](UPilot-frame-debugger.md) · 解释绘制变化
> - **14　AssetProbe 资源审计 · 确认精确引用（当前篇）**
> - [15　Memory Explorer 内存分析](UPilot-memory-explorer.md) · 区分引用与持有
> - [16　视觉验证与基线管理](UPilot-visual-regression.md) · 比较截图并定位差异
>
> **阅读建议**　先确定需要哪种证据。调用看 **11**，性能看 **12 → 13**，资源与内存看 **14 → 15**，视觉比较看 **16**。
>
> [上一篇](UPilot-frame-debugger.md) · [下一篇](UPilot-memory-explorer.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

美术给了一张新的金币图标，要求把旧图标全部换掉。搜索引用后，找到四处 SpriteRenderer，最后 Git 里只改动了一个 Prefab。漏了三处吗？

这次我用 UPilot 的 [Sprite 替换测试](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Tests~/UPilot.Tests/Tests/Editor/AssetProbe/SpriteReplaceServiceTests.cs) 做了个对照。预览里确实有四行，保存计数是 1。重新加载三个 Prefab，四个位置又确实都换对了。

## 壹、 两种 ID 解决两个问题

### 1. 同一张图里要替换哪一块

假设 `icons.png` 的 Sprite Mode 是 Multiple，左边切出金币，右边切出钻石。Unity 的两条序列化引用可能长得像下面这样。数字仅用于说明。

```yaml
m_Sprite: {fileID: 11001, guid: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa, type: 3}
```

```yaml
m_Sprite: {fileID: 11002, guid: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa, type: 3}
```

GUID 指向资源文件，local file ID 区分子资源。只搜 GUID，金币和钻石都会被找出来。可以把下面的方法放进 Editor 脚本，给它传选中的 Sprite，核对两者。

```csharp
static string SpriteKey(UnityEngine.Sprite sprite)
{
    if (!UnityEditor.AssetDatabase.TryGetGUIDAndLocalFileIdentifier(
            sprite, out string guid, out long localId))
        throw new System.ArgumentException("请选择项目中的 Sprite 资源");
    return guid + "/" + localId.ToString(
        System.Globalization.CultureInfo.InvariantCulture);
}
```

调用 MCP 时 `source`、`target` 都是 `guid` 和 `localFileId` 组成的对象，后者用十进制字符串。不要把 64 位 ID 在 JavaScript 里先转成 Number，精度丢了以后再转回字符串也补不回来。

### 2. 哪个 Prefab 真正保存了这个属性

```mermaid
flowchart TD
    Base["base.prefab 直接保存 m_Sprite"]
    Left["outer.prefab 第一个实例"]
    Right["outer.prefab 第二个实例"]
    Variant["variant.prefab 继承属性"]
    Base --> Left
    Base --> Right
    Base --> Variant
```

在测试工程里，`outer.prefab` 嵌套两份 base，`variant.prefab` 是 base 的变体。三个位置都沿用源属性。它们看到同一张图，但用户在预览里要能区分左右两个实例，还要知道改哪一个文件会影响它们。

这就用到了第二种身份。预览的 `itemId` 标记一条具体结果，记录对象、实例和属性的上下文。可以从 [SpriteReplaceIdentity.cs](https://github.com/codingriver/upilot/blob/3a948379f404999c06981cc063f0ccda542adde2/Editor/AssetProbe/Features/Editing/SpriteReplace/SpriteReplaceIdentity.cs) 的 `FileIdentity` 读起。只拿子物体名字拼路径，遇到两个同名实例就很容易混淆。

## 贰、 先做一次只读预览

启用 AssetProbe，在 Project 中选中切好的 Sprite，右键 **AssetProbe → 替换此 Sprite**。也可以选中 Prefab，从 **在所选 Prefab 范围替换 Sprite** 进入。第一次用时我会把范围缩到一个目录，先看结果。

> 仅预览。按我选中的源和目标 Sprite 精确匹配，检查指定目录中的 Prefab，包含未激活节点。把直接写入、继承影响、已有覆盖和阻塞项分开列，告诉我最终会保存哪些文件。

客户端先用 `unity_assetprobe_operations_catalog` 核对能力，确认工程和稳定的 EditMode，再调用 `unity_assetprobe_sprite_replace_preview`。下面是范围相关的参数片段。

```json
{
  "paths": ["Assets/UI/Shop"],
  "recursive": true,
  "includeInactive": true,
  "includeSpriteRenderer": true,
  "includeImage": true,
  "selectedItemIds": null
}
```

完整请求还需新的 `requestId`、从 `unity_mcp_status` 的 `bootstrapReceipt.serverLifecycleId` 取到的 `expectedServerLifecycleId`、源和目标身份。用 `unity_assetprobe_operation_status` 查原任务，再用 `unity_assetprobe_operation_results` 读完分页。

`selectedItemIds=null` 代表全选，空数组表示一项都不选。改变勾选范围后要重新预览。`no_op` 表示没有选中的改动，这种结果没有可执行令牌。

## 叁、 同样是 Variant，有时能改，有时不能

我在 Unity 6000.3.30f1 里定向运行了 7 项 EditMode 测试。它们在独立测试资源上调用替换服务。以下是三种最容易混淆的情况。

| 预览范围和现状 | 预览结果 | 写入结果 |
| --- | --- | --- |
| base、outer、variant 都选中 | 直接 1，继承 3 | 保存 1 个文件，4 处回读正确 |
| 只选继承原值的 variant | 阻塞 1，无 token | 原文件字节不变 |
| variant 已有覆盖，base 已用新图 | 直接 1，已有覆盖 | 替换后仍保留覆盖 |

第二行容易让人着急。只改 variant 也可以达到今天的视觉效果，但要新建一条覆盖。下次美术改了 base，variant 就不再跟着变化。工具把这个选择留给使用者。如果业务确实需要分叉，先明确变体的设计，再处理覆盖。

第三行刚好相反。两个值今天相同，并不代表使用者想撤销以前明确设置的覆盖。

## 肆、 真正保存之后，再回答四个问题

确认范围完整、没有阻塞且已决定执行时，用新的请求 ID、原服务生命周期、预览返回的 `planId` 和 `token` 调 `unity_assetprobe_sprite_replace_apply` 一次。通过原任务核对保存和验证结果。预览后资源被别人改过，要重新检查差异。旧令牌不能拿来反复试。

另外四项测试覆盖了这些检查。

- 同张纹理的两个切片，只替换命中的一个，未激活节点也纳入检查。
- 对 Image 改图，核对 RectTransform、颜色、材质和 Image 类型。
- 预览不写盘，执行后原计划被消费。
- 预览与执行之间有外部修改，保存前拦住过期计划。

这轮结果 **7 通过，0 失败，0 跳过**，测试清理已完成。它们验证的是替换和回读规则。正式工程里还要看 Git 差异和实际界面，尤其留意新图的边距与九宫格设置。引用完全正确，按钮仍可能因为切片参数变化而变形。

## 当前开发版导读

引用编辑前补一轮覆盖核对。标出依赖查询属于文件级还是序列化字段级，错误或部分扫描保留原因。项目特有规则可以在 [项目动作与字段 Provider](UPilot-assetprobe-extension.md) 中按稳定 ID 扩展。

> **Agent 规则模板**　使用冻结预览确认目标和子资源身份。保存后重新加载并核对受影响字段，保留失败与部分结果。
