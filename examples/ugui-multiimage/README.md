# UGUI MultiImage 教程配套源码

目标环境为 Unity 2022.3.62f3c1、UGUI 1.0.0、Built-in、Screen Space Overlay。已在上述环境通过 12 项 EditMode 和 3 项 PlayMode 测试。完整组件的计时见[第三轮实测数据](Results.md)。文章第二轮的数字对应固定 200 项的原型。

## 从空场景开始

1. 将 `Runtime`、`Editor`、`Samples` 三个目录一起复制到工程的 `Assets/MultiImageExample`。保留目录结构。使用已有程序集时请引用 `Unity.ugui`。测试目录依赖 Unity Test Framework，按需复制。
2. 在空场景建一个空物体，只挂下表中的一个脚本。Game View 选择 1080 × 1920，播放后脚本会新建 Canvas。可在播放前指定白色箭头 Sprite，留空会生成一张 64 × 32 的白色箭头。
3. 运行时调整控制脚本的 Inspector 参数。选中自动创建的 Arrows，查看最近一次更新的统计。Inspector 会自行分配内存，做性能测试时避免持续选中它。

| 挂载脚本 | 操作 |
| --- | --- |
| MultiImageDemo | 调整右箭头角度、Pivot、尺寸、颜色和显示状态。关闭 Animate 后可拖动左箭头，启用 Auto Track 观察跟随效果 |
| HUDMultiImageDemo | 调整 Count、Motion、Focus、Rotation 和 Pivot。四角黄色箭头使用不同的 Anchor，Count 只统计中间的箭头 |
| ArrowBenchmark | 切换 Drawing 和 Work。Pose 为 −1 时运动，0 到 119 表示固定相位。Revision 加一可强制重建场景 |

脚本的完整命名空间分别为 `MultiImageExample.Optimized` 和 `MultiImageExample.Samples`。教程基础版的完整代码以 `TutorialImage` 作为对照。若工程已有同名脚本，请按命名空间选择组件。

## 通用版

给一个覆盖绘制区域的 RectTransform 添加 MultiImage，设置 Simple Sprite，关闭 Raycast Target。所有目标共用该组件的 Sprite、材质和绘制层级。目标可在不同父节点下。已有 Image 只需禁用 Image 组件，目标 GameObject 保持激活。

```csharp
using CachedImage = MultiImageExample.Optimized.MultiImage;

// arrows 是 CachedImage，target 是目标 RectTransform
arrows.SetTarget(target, Color.white);
target.anchoredPosition = new Vector2(40, 20);
target.localRotation = Quaternion.Euler(0, 0, 30);
arrows.Refresh();
arrows.SetTargetColor(target, Color.cyan);
```

- 默认由业务在位置、布局、显隐等变化结束后调用一次 `Refresh()`。`RefreshPositions()` 是同一路径。没有变化的帧跳过。任意外部未分类修改可调用 `RefreshAll()`。
- `AutoTrack` 开启后逐帧检查根矩阵、目标矩形、变换、可见性及保持比例时的 Pivot。发生在 LateUpdate 之后的布局变化可能需要显式刷新。手动和自动模式都不接管目标节点。
- `SetTarget` 对已有目标会更新颜色并请求刷新。只修改颜色时用 `SetTargetColor`。回收前调用 `RemoveTarget` 或 `ClearTargets`，避免累积已销毁对象。
- 支持旋转、非均匀缩放、Pivot 和 preserveAspect。目标激活且宽高为正才会进入有效绘制表。目标颜色是注册时的值，业务动画改色后要重新提交。

## HUD 版

```csharp
using MultiImageExample.Optimized;

// hud 是 HUDMultiImage。Reserve 只分配容量，不添加元素。
hud.Reserve(200);
var item = HUDImageItem.Create(new Vector2(-80, -60), new Vector2(72, 36));
item.anchor = Vector2.one;
item.pivot = new Vector2(0, .5f);
var h = hud.Add(item);
hud.SetPosition(h, new Vector2(-100, -70));
hud.SetRotation(h, 45);
hud.SetColor(h, Color.cyan);
// 回收时调用 hud.Remove(h)
```

- position 是相对根矩形单点 Anchor 的局部偏移，正 X 向右，正 Y 向上。Pivot 和 Anchor 通常取 0 到 1。rotation 使用角度，正值绕局部 Z 轴逆时针旋转。没有拉伸锚点。
- `HUDImageItem.Create` 提供居中锚点和轴心、白色、可见的初值。直接使用 default 会得到透明、隐藏、尺寸为零的元素。
- `TryGet` 返回副本，批量修改字段后调用 `SetItem`。也可单独调用 SetSize、SetAnchor、SetPivot、SetVisible 等。所有操作在主线程执行。相同值不会登记新变化。
- 句柄只在所属组件和本次注册期间有效。Remove、Clear 后旧句柄失效。删除不改变其他项的相对顺序，新注册项追加到末尾。隐藏及宽高非正的项保留注册，恢复后按原顺序绘制。
- 结构变化会完整重建。局部移动、改色以紧凑绘制序号合并连续区间。单属性脏元素达到一半或超过 8 段时提交整个属性流。Force Whole Stream 强制写入整个变化的属性流，仍只计算改变的元素。50% 和 8 段是示例的经验值。请按目标设备和变化分布重新测量。
- 位置、颜色和 UV 分别按 12、4、8 字节记录 API 写入量，`Stats.AttributeBytes` 不计索引、引擎内部复制、VertexHelper 的额外通道或 GPU 传输。Standard Path 下不做属性流计量。Stats 只记录最近一次 UpdateGeometry，静止时保留上次值。

## 使用边界

仅面向同一张未旋转、未裁边的矩形 Sprite。建议根节点铺满绘制区域，尤其在使用 RectMask2D 时。单个元素没有独立点击、材质、遮罩或混排能力。遮罩和 CanvasGroup 作用在整组图标上。常规缓存路径最多注册 16,383 项。使用标准 VertexHelper 路径时可见项上限为 16,249，超出请分组。大量元素还需要验证 Canvas 的整体顶点限制。

开启 Force Standard Path 或存在 IMeshModifier 时使用标准 UGUI 重建。HUD 检测到 Canvas 的额外顶点通道、布局不匹配或可捕获的缓冲错误时也会回退。标准路径会重建完整网格。若特定设备或材质显示异常，先启用 Force Standard Path 做对照，核对 Stats.standardPath 和控制台。

## 测试和计时

复制 Tests 后，EditMode 测试程序集为 `MultiImageExample.EditMode`，PlayMode 为 `MultiImageExample.PlayMode`。覆盖列表、运行步骤、采集工具及验收目标见 [第三轮验证记录](Validation.md)。`Tools~` 内的 Python 工具供仓库侧使用，无须放进 Unity 项目。
