---
title: "从零实现 UGUI MultiImage，用一个 Image 绘制多个目标"
date: "2026-12-13"
categories:
  - u3d
tags:
  - Unity
  - UGUI
  - 性能优化
draft: true
---

# 从零实现 UGUI MultiImage，用一个 Image 绘制多个目标

战斗头像下面有一条指向线。拖动头像，线要跟着移动。换个阵营，线还要变色。如果有几十个头像，怎样让每个头像管自己的位置，又让所有指向线都画在头像后面？

先把问题缩小到两支箭头。左边的红箭头占满一个长方形，右边的绿箭头装进一个正方形，上下各留一点空白。它们共用一张白色箭头图，场景中只有一个组件负责画箭头。

![红箭头铺满 A，绿箭头按原比例放进 B，顶部和底部各空出 15 个单位](image/UGUI-MultiImage/layout.png)

*布局示意图。蓝框标出目标范围，箭头共用同一组纹理坐标。*

我们从 UGUI 的 `Image` 派生出 `MultiImage`。每个目标提供一个矩形和一种颜色，组件把这些矩形的四个角换算到自己的局部空间，按顺序写进同一张网格。后面再回到头像指向线，看看原来负责画线的节点还可以做什么。

示例使用 Unity `2022.3.62f3c1`、UGUI `1.0.0`。想先跑起来，可以直接复制[完整的两个脚本](#scripts)，再按第一章的参数搭场景。关心性能的读者可以直接看 [200 支箭头的绘制事件](#frame-debugger)和 [Profiler 实测](#profiler)。后半篇继续拆解[几何重建的成本](#rebuild-cost)，再给出[缓存版](#cached-multiimage)和[数据驱动的 HUD 版](#hud-data)。想知道什么时候应该保留普通 Image，可以直接看[完整组件复测](#optimized-results)。

## 壹、 先画出一支箭头

### 1. 准备一张图和三个节点

下载[白色箭头 PNG](image/UGUI-MultiImage/arrow.png)，放进 Unity 工程的 `Assets`。原图为 128 × 64，背景透明。把 **Texture Type** 设为 **Sprite (2D and UI)**，**Sprite Mode** 选 **Single**，**Mesh Type** 选 **Full Rect**，点 **Apply**。

新建一个 Screen Space - Overlay 的 Canvas，在它下面建三个空的 UI 节点。A 和 B 只需 `RectTransform`。第三个节点稍后挂上自己写的 `MultiImage`。如果用 Unity 菜单创建了 UI Image，先移除原来的 Image 组件，同一节点只能挂一个 Graphic。

```text
Canvas
├── A
├── B
└── MultiImage
```

| 节点 | 锚点 | 位置或边距 | 宽 × 高 |
| --- | --- | --- | --- |
| A | 居中 | X = −60，Y = 0 | 80 × 40 |
| B | 居中 | X = 60，Y = 0 | 60 × 60 |
| MultiImage | 横纵拉伸 | 四边距都为 0 | 跟随 Canvas |

三个节点的 Pivot 都设为 `(0.5, 0.5)`。为了让横竖屏都能摆下两支箭头，可以把 Canvas Scaler 设为 **Scale With Screen Size**，参考分辨率填 `300 × 150`，**Screen Match Mode** 选 **Expand**。下文的尺寸都用 Canvas 的布局单位。

### 2. 从 Image 接过网格生成

新建 `MultiImage.cs`。先用下面这段最小实现看清一支箭头怎么画。它把 A 的尺寸和位置直接写在代码里，稍后再改成从目标读取。

```csharp
using UnityEngine;
using UnityEngine.Sprites;
using UnityEngine.UI;

namespace MultiImageExample
{
    [RequireComponent(typeof(CanvasRenderer))]
    public sealed class MultiImage : Image
    {
        protected override void OnPopulateMesh(VertexHelper vh)
        {
            vh.Clear();
            var source = overrideSprite;
            if (!source) return;

            Vector4 uv = DataUtility.GetOuterUV(source);
            Color32 red = Color.red;
            vh.AddVert(new Vector3(-100, -20), red, new Vector2(uv.x, uv.y));
            vh.AddVert(new Vector3(-100,  20), red, new Vector2(uv.x, uv.w));
            vh.AddVert(new Vector3( -20,  20), red, new Vector2(uv.z, uv.w));
            vh.AddVert(new Vector3( -20, -20), red, new Vector2(uv.z, uv.y));
            vh.AddTriangle(0, 1, 2);
            vh.AddTriangle(2, 3, 0);
        }
    }
}
```

把脚本挂到同名节点，拖入 **Source Image**，取消 **Raycast Target**，避免铺满屏幕的组件挡住按钮。现在应该能在中心偏左的位置看到一支红箭头。

这里的 `-100` 和 `-20` 很容易算出来。A 的中心在 `x = -60`，宽度是 80，左右各伸出 40。高度是 40，上下各伸出 20。所以从左下角出发，沿左上、右上、右下的顺序就能写出这四个点。

每个顶点还需要一个纹理坐标。UGUI 1.0.0 中，读取 `overrideSprite` 会优先得到覆盖图，没设置覆盖图时会返回 `sprite`。`GetOuterUV` 给出这张 Sprite 在纹理上的 `(uMin, vMin, uMax, vMax)`。左下角取最小的 U、V，右上角取最大的 U、V。白色像素与红色顶点色相乘，透明部分依旧透明。

## 贰、 把第二支箭头追加到网格里

### 1. 第二个矩形的索引从哪里开始

第一次写到这里，很容易把上面的代码复制一遍，换掉位置和颜色，结果屏幕上还是只有第一支箭头。检查两处就能找到原因。

- `vh.Clear()` 放在整个 `OnPopulateMesh` 的开头。每次追加矩形都清空一次，最后只会剩下一个矩形。
- 每次添加顶点**之前**记下 `vh.currentVertCount`。如果第二组仍用 `0, 1, 2`，这三个索引就会再次指向第一支箭头。

![两个四边形的顶点编号，红箭头使用 0 到 3，绿箭头使用 4 到 7，虚线为两个三角形的公共边](image/UGUI-MultiImage/quad-indices.png)

*图中标的是网格顶点。箭头的尖角来自贴图，几何体只有外面那个矩形。B 外层的方框是布局区域，实际写入网格的是中间的 60 × 30。*

```csharp
int start = vh.currentVertCount;
// 依次追加左下、左上、右上、右下四个顶点
vh.AddTriangle(start, start + 1, start + 2);
vh.AddTriangle(start + 2, start + 3, start);
```

写 A 时，`start` 是 0。轮到 B 时再读一次顶点数，`start` 就是 4。B 的三角形就会引用 `(4, 5, 6)` 和 `(6, 7, 4)`。哪怕 A 临时隐藏，B 也会从当前的 0 开始。用列表下标乘 4 在这种情况下就会出错。

### 2. 目标的四角在哪个坐标系里

把写死的坐标换成 `target.rect` 试试看。A 的左下角变成了 `(-40, -20)`。这和上面算出来的 `(-100, -20)` 差了 60。原因是 `rect` 以 A 自己的 Pivot 为原点，而传给 `VertexHelper` 的点要以 MultiImage 的 Pivot 为原点。

可以先写成两步，拿 A 的左下角算一次。

```csharp
Vector3 corner = target.rect.min;
Vector3 world = target.TransformPoint(corner);
Vector3 local = rectTransform.InverseTransformPoint(world);
```

这两步对四个角都一样，把矩阵乘好，再分别变换四个点即可。

```csharp
Matrix4x4 matrix = rectTransform.worldToLocalMatrix * target.localToWorldMatrix;
Vector3 local = matrix.MultiplyPoint3x4(corner);
```

从右往左读，目标局部坐标先进入世界空间，再回到 MultiImage 的局部空间。现在可以把 A 挪到一个旋转过的父节点下面，或者让 MultiImage 自己产生偏移。父级的旋转、缩放和两边原点的位置都已经包含在矩阵里。

### 3. 让绿箭头在正方形里保持比例

把 128 × 64 的图片直接铺满 B 的 60 × 60 区域，箭头就会变高。勾选 **Preserve Aspect** 后，取宽、高两个缩放比例中较小的那个。在这个例子里，宽度先达到 60，高度随之变成 30。

剩下 30 个单位的空白怎么分？这取决于 Pivot。B 的 Pivot 在正中时，矩形的局部 Y 范围原本是 `[-30, 30]`。把下边往上挪 `30 × 0.5 = 15`，高度改为 30，范围就变成了 `[-15, 15]`。如果 Pivot 在底边，Y 方向的偏移量就是 0，空白全部留在上面。

```csharp
float scale = Mathf.Min(bounds.width / size.x, bounds.height / size.y);
Vector2 fitted = size * scale;
bounds.position += Vector2.Scale(bounds.size - fitted, pivot);
bounds.size = fitted;
```

先在目标局部空间把矩形放好，再变换四角。这样即使箭头斜着放，留白也会跟着目标一起转。

<a id="scripts"></a>

## 叁、 把两个脚本放进工程

### 1. MultiImage.cs

用下面的完整版本替换第一章的脚本。每条记录把 `RectTransform` 和 `tint` 放在一起。调用 `SetTarget` 时，已有目标会更新颜色，新目标才会追加到列表。顶点色取组件的 `color` 与目标的 `tint` 逐通道相乘，所以可以通过组件的 Alpha 让两支箭头一起淡出。

```csharp
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Sprites;
using UnityEngine.UI;

namespace MultiImageExample
{
    [RequireComponent(typeof(CanvasRenderer))]
    public sealed class MultiImage : Image
    {
        [Serializable]
        private class Target
        {
            public RectTransform rect;
            public Color tint = Color.white;
        }

        [SerializeField] private List<Target> targets = new List<Target>();

        public void SetTarget(RectTransform rect, Color tint)
        {
            if (!rect) return;

            foreach (var target in targets)
            {
                if (target.rect != rect) continue;
                target.tint = tint;
                Refresh();
                return;
            }

            targets.Add(new Target { rect = rect, tint = tint });
            Refresh();
        }

        public void RemoveTarget(RectTransform rect)
        {
            if (targets.RemoveAll(target => !target.rect || target.rect == rect) > 0)
                Refresh();
        }

        public void Refresh()
        {
            SetVerticesDirty();
        }

        protected override void OnPopulateMesh(VertexHelper vh)
        {
            vh.Clear();
            var source = overrideSprite;
            if (!source) return;

            Vector4 uv = DataUtility.GetOuterUV(source);
            Vector2 size = source.rect.size;
            Matrix4x4 toLocal = rectTransform.worldToLocalMatrix;

            foreach (var target in targets)
            {
                RectTransform rect = target.rect;
                if (!rect || !rect.gameObject.activeInHierarchy) continue;

                Rect bounds = rect.rect;
                if (bounds.width <= 0 || bounds.height <= 0) continue;
                if (preserveAspect)
                    bounds = Fit(bounds, rect.pivot, size);

                Matrix4x4 matrix = toLocal * rect.localToWorldMatrix;
                AddQuad(vh, bounds, matrix, uv, color * target.tint);
            }
        }

        private static Rect Fit(Rect bounds, Vector2 pivot, Vector2 size)
        {
            float scale = Mathf.Min(bounds.width / size.x, bounds.height / size.y);
            Vector2 fitted = size * scale;
            bounds.position += Vector2.Scale(bounds.size - fitted, pivot);
            bounds.size = fitted;
            return bounds;
        }

        private static void AddQuad(VertexHelper vh, Rect r, Matrix4x4 matrix,
            Vector4 uv, Color32 tint)
        {
            int start = vh.currentVertCount;
            vh.AddVert(matrix.MultiplyPoint3x4(new Vector3(r.xMin, r.yMin)), tint, new Vector2(uv.x, uv.y));
            vh.AddVert(matrix.MultiplyPoint3x4(new Vector3(r.xMin, r.yMax)), tint, new Vector2(uv.x, uv.w));
            vh.AddVert(matrix.MultiplyPoint3x4(new Vector3(r.xMax, r.yMax)), tint, new Vector2(uv.z, uv.w));
            vh.AddVert(matrix.MultiplyPoint3x4(new Vector3(r.xMax, r.yMin)), tint, new Vector2(uv.z, uv.y));
            vh.AddTriangle(start, start + 1, start + 2);
            vh.AddTriangle(start + 2, start + 3, start);
        }
    }
}
```

### 2. Editor/MultiImageEditor.cs

UGUI 的 `ImageEditor` 会接管 Image 子类的 Inspector。要让刚加的列表出现在面板上，在 `Editor` 目录里建一个 `MultiImageEditor.cs`，复用原来的 Sprite、外观和射线设置，再画出 **Preserve Aspect** 和 **Targets**。这里用到的序列化字段名 `m_PreserveAspect` 对应 UGUI 1.0.0。

```csharp
using UnityEditor;
using UnityEditor.UI;
using UnityEngine;

namespace MultiImageExample
{
    [CustomEditor(typeof(MultiImage))]
    public sealed class MultiImageEditor : ImageEditor
    {
        public override void OnInspectorGUI()
        {
            serializedObject.Update();
            SpriteGUI();
            AppearanceControlsGUI();
            RaycastControlsGUI();
            MaskableControlsGUI();
            EditorGUILayout.PropertyField(serializedObject.FindProperty("m_PreserveAspect"));
            EditorGUILayout.PropertyField(serializedObject.FindProperty("targets"), true);
            serializedObject.ApplyModifiedProperties();

            if (GUILayout.Button("Refresh"))
                ((MultiImage)target).Refresh();
        }
    }
}
```

回到 Inspector，把 **Color** 设成白色，勾选 **Preserve Aspect**。展开 **Targets**，添加两项，把 A、B 分别拖到 **Rect**，再把 **Tint** 设成红色和绿色，Alpha 都拉满。每个目标填一次。现在移动 B，选回 MultiImage 点 **Refresh**，就能看到箭头跟到新位置。

### 3. 游戏运行时怎么刷新

假设 `arrows` 是上面的组件，`a` 和 `b` 是两个目标。在初始化时可以用代码代替手动填表。

```csharp
arrows.SetTarget(a, Color.red);
arrows.SetTarget(b, Color.green);
```

把下面几行放进控制目标的脚本里，试一下旋转和改色。

```csharp
b.localRotation = Quaternion.Euler(0, 0, 30);
arrows.SetTarget(b, Color.cyan);
```

`SetTarget` 里已经调用了 `Refresh()`。如果这一帧只改了目标的位置、角度、尺寸或显隐，记得在这些修改结束后主动调一次。MultiImage 和目标可以是兄弟节点，目标的变化未必会触发 MultiImage 自己的尺寸变化回调。

```csharp
a.anchoredPosition += Vector2.up * 10;
b.gameObject.SetActive(false);
arrows.Refresh();
```

`Refresh()` 调用的是 `SetVerticesDirty()`。UGUI 把这个 Graphic 加入待重建队列，同一轮里重复登记会去重。到 `PreRender` 阶段，UGUI 才调用 `OnPopulateMesh` 更新几何数据，最后把网格交给 `CanvasRenderer`。做动画时可以在控制脚本的 `LateUpdate` 里统一刷新。静止时就不用反复生成相同的顶点。

临时隐藏 B 后，重新启用 B 并刷新即可恢复。以后都用不到 B 时，在回收节点前调用 `arrows.RemoveTarget(b)`，把它从列表移除。

## 肆、 用网格数据检查结果

### 1. 为什么竖屏里只看到半支箭头

我第一次在 1080 × 1920 的 Game 视图中跑这个例子时，红箭头的尾巴和绿箭头的尖都跑到了屏幕外面。

![Unity 竖屏实拍，左侧红箭头的尾部和右侧绿箭头的尖端分别被屏幕边缘截断](image/UGUI-MultiImage/portrait-crop.png)

*首次运行的 Game 视图截图，保留了画面的完整宽度。两个带边框的底色块用来标出目标范围。*

当时参考分辨率是 300 × 150，Canvas Scaler 的 **Match Width Or Height** 设成了 0.5。宽度方向的比例是 `1080 / 300 = 3.6`，高度方向是 `1920 / 150 = 12.8`。UGUI 在对数空间里插值，取中间值时相当于算几何平均数，缩放系数约为 `6.79`。

这样屏幕宽度只能容纳 `1080 / 6.79 ≈ 159` 个布局单位，左右各约 79.5。A 的左边在 −100，B 的右边在 90，两边都超出了可见范围。第一章选 **Expand** 就是为了解决这个问题。它取两个比例中较小的 3.6，可见宽度变成 300，足够容纳这两个目标。

### 2. 从 CanvasRenderer 读回网格

在 Game 视图里看到两支箭头之后，还可以直接读回组件的网格。下面的检查放在场景初始化完毕后执行一次。调用 `ForceUpdateCanvases` 是为了立刻读到这次修改的结果，正常刷新走上面的队列就可以。

```csharp
Canvas.ForceUpdateCanvases();
Mesh mesh = arrows.canvasRenderer.GetMesh();
Debug.Log($"顶点 {mesh.vertexCount}，三角形 {mesh.triangles.Length / 3}");
```

我在 Unity 编辑模式测试中读回了示例组件的网格。两个目标都显示时，它有 **8 个顶点、4 个三角形、1 个子网格**。两组顶点的 UV 一一相同，前四个顶点是红色，后四个是绿色。

| 操作 | 检查结果 |
| --- | --- |
| 两个目标居中，保持宽高比 | A 的左下角为 `(-100, -20)`，B 的右上角为 `(90, 15)` |
| 把 B 的 Pivot 移到底边中点 | B 的右上角 Y 为 30，关闭保持比例后为 60 |
| 把 A 放到有旋转和非等比缩放的父节点下，同时移动、旋转 MultiImage | 把 A 的四个网格顶点转回世界空间，与 `GetWorldCorners` 的结果逐点重合 |
| 重复调用 `SetTarget` 给 A 改色 | 顶点仍为 8 个，A 的颜色随之更新 |
| 隐藏 A 后刷新 | 只剩 B 的 4 个顶点 |
| 清空 Sprite 或移除全部目标 | 顶点数回到 0 |

上面的坐标检查以第一章的布局为准。旋转测试选择 A，是因为 A 的比例刚好和 Sprite 相同。对 B 做同样的检查时，得先扣掉上下留白。

## 伍、 把画法用到战斗头像的指向线

回到开头的需求。头像会动，线要跟着动，而且所有线都得压在头像下面。可以在每个头像下保留一个表示指向线的矩形，把共享的 MultiImage 放在头像层之前绘制。这样，移动头像时只要更新它自己的层级，绘制连线时再读各个矩形的四个角。

项目里已经有一批做好的头像 Prefab。每条线原来都挂着 Image，还会改变颜色。接入时先把线的 `RectTransform` 登记到共享组件，组件缺少 Sprite 时从目标 Image 取图，然后关闭原线条节点。绘制时读取原 Image 的 `color`，根据**父节点**的激活状态决定是否画线。世界地图和城内战斗各用一个共享组件，头像回收时移除对应的目标。

这也解释了为什么照搬项目的 `SetActive(false)`，教程里的线会消失。这里用的是空矩形，绘制时检查目标自己的 `activeInHierarchy`。如果你也有现成的 Image，可以让节点保持激活，关掉 Image 组件，再把它的颜色传给 MultiImage。

```csharp
line.enabled = false;
arrows.SetTarget(line.rectTransform, line.color);
```

这里传入的颜色是调用当时的值。后续改色仍要调用 `SetTarget`。如果原来的动画每帧都在改 Image 的颜色，像项目那样在重建时直接读取它，跟起来会更方便。

我在以前的性能笔记里保留了两张 Game 视图截图。同一组头像隐藏指向线时，Stats 显示 **9 Batches**。用 MultiImage 加回指向线后是 **10 Batches**。两张图的顶点数从 476 变为 516，三角形从 238 变为 258。多出的 40 个顶点、20 个三角形，正好对应画面里的 10 条线。[原始截图和当时的测试记录](../ANote/IGG性能分析笔记.md)

上面这组数字回答了“把线加回来，多了几个批次”。如果让每条线继续用普通 Image，把它们放在同一个 Canvas 下，会怎么样？我把头像、名字、血条都拿掉，只留下箭头，单独测了一次。

<a id="frame-debugger"></a>

## 陆、 用 Frame Debugger 数一数，200 支箭头画了几次

### 1. 先把三组画面配成一样

我把前面的白色箭头排成 10 列、20 行，每支 72 × 36，红绿交错。所有箭头共用一张 Sprite 和默认 UI 材质，彼此不重叠，关闭 Raycast Target。根 Canvas 用 Screen Space - Overlay，参考分辨率和 Game 视图都是 1080 × 1920。

![Unity Game 视图上方四行，每行十支红绿交错的箭头](image/UGUI-MultiImage/arrows-200.png)

*测试场景的前四行。三种画法在静止时各截了一张完整的 Game 视图，三张 PNG 的 SHA-256 相同。*

先做两组。**A 组**在每个目标上挂 Image，共享一个 Canvas。**B 组**保留同样的 200 个目标，用一个 MultiImage 绘制。再加一组 **C**，在 A 组每个目标上各挂一个子 Canvas，打开 `overrideSorting`。有些 HUD 为了独立控制排序会这样组织节点，C 组用来观察这些 Canvas 对合批的影响。

### 2. 找到真正画箭头的事件

按[文末的步骤](#benchmark-code)搭好测试场景，进入 PlayMode，把 **Motion** 设为 **Still**。从 **Window → Analysis → Frame Debugger** 打开窗口，点 **Enable**。展开 `UGUI.Rendering.RenderOverlays` 下的 `Canvas.RenderOverlays`，定位使用 `UI/Default` 着色器的网格绘制事件。切换组别前先点 **Disable**，恢复播放，等下一组画面稳定后再抓帧。

我通过 UPilot 读取了 Unity Frame Debugger 的事件列表。每组各取一帧，表中只数上面这条路径下的 Mesh 事件，最后两列是选中该组最后一条 Mesh 事件时读到的数据。

| 画法 | UI 绘制事件 | 末条顶点数 | 末条索引数 |
| --- | ---: | ---: | ---: |
| A · 同一 Canvas 的 Image | 1 | 800 | 1,200 |
| B · MultiImage | 1 | 800 | 1,200 |
| C · 独立子 Canvas | 200 | 4 | 6 |

A、B 两组的数字都能用第二章的四边形验算。每支箭头 4 个顶点、6 个索引，200 支刚好是 800 个顶点、1,200 个索引。**在这套布局里，200 个 Image 已经被 UGUI 合在了一次绘制里。** 改成 MultiImage，绘制次数仍是 1。

C 组的事件列表里有 200 条 Mesh 记录，其中最后一条只有 4 个顶点，刚好是一支箭头。把这些线收回统一的绘制层，才会看到从 200 次到 1 次的差距。A 组也能达到 1 次，所以碰到类似的 HUD，值得先试试把负责画线的 Image 集中到同一个 Canvas。

<a id="profiler"></a>

## 柒、 用 Profiler 看只动一支箭头的代价

### 1. 固定运动，关掉帧调试再采样

接下来让箭头沿 Y 轴往复运动，振幅 18，每 120 帧一个周期。**One** 只移动左上角第一支，**All** 移动全部 200 支。每支箭头的相位由序号决定，两种画法写入相同的 `anchoredPosition`。B 组写完所有位置后，每帧调一次 `Refresh()`。

```csharp
float phase = (frame++ % 120) * (2 * Mathf.PI / 120);
int moving = motion == Motion.One ? 1 : Count;
for (int i = 0; i < moving; i++)
{
    float offset = 18 * Mathf.Sin(phase + i * 0.17f);
    targets[i].anchoredPosition = origins[i] + Vector2.up * offset;
}

if (combined != null)
    combined.Refresh();
```

只给这几行计时，会漏掉一段很重要的工作。`Refresh()` 在这里把 MultiImage 标成待重建，真正写入 800 个顶点发生在后面的 Canvas 更新阶段。可以打开 **Window → Analysis → Profiler**，在 **CPU Usage → Timeline** 里顺着一帧找到 `PostLateUpdate.PlayerUpdateCanvases`，再看里面的 `UIEvents.WillRenderCanvases`。这两个采样点有包含关系，直接相加会重复计算。

本次使用 Windows 编辑器 PlayMode，Unity `2022.3.62f3c1`，UGUI `1.0.0`，URP High Fidelity，Direct3D 11，CPU 为 i7-6700K，`vSyncCount = 1`，`targetFrameRate = -1`。

关闭 Frame Debugger 后，每组先运行至少 3 秒，再用 UPilot 的低开销 Profiler 采集 5 秒，每帧采一次。五组各测一轮，共 4,360 个样本，丢样为 0。下表的时间单位是 **ms/样本**。计算 P95 时，将 N 个样本从小到大排序，取第 ⌈0.95 × N⌉ 个值。采集器的额外开销没有单独校准。

### 2. 同一个 Canvas，移动一个和移动全部

先看 `PostLateUpdate.PlayerUpdateCanvases`。这个采样点包含 Canvas 更新阶段的工作，能看到合并后整组刷新的影响。

![Canvas 更新阶段的五组 CPU 时间，条形和数字为均值，圆点标出 P95](image/UGUI-MultiImage/canvas-profile.png)

| 画法与移动数量 | 样本数 | 均值 | P95 | 最大值 |
| --- | ---: | ---: | ---: | ---: |
| A · Image，1 支 | 981 | 0.0284 | 0.0340 | 0.0810 |
| B · MultiImage，1 支 | 890 | 0.3987 | 0.5139 | 1.1408 |
| A · Image，200 支 | 909 | 0.2176 | 0.2512 | 6.8366 |
| B · MultiImage，200 支 | 903 | 0.3371 | 0.3813 | 0.7149 |
| C · 子 Canvas，200 支 | 677 | 1.0054 | 1.0932 | 2.1184 |

**只动一支时，B 组在 Canvas 更新阶段平均多花了约 0.370 ms。** 回到 `OnPopulateMesh` 看就能理解这笔开销。即使只改了第一个目标的位置，`vh.Clear()` 也会清掉整张网格，循环仍要走完 200 个目标，重新计算每个矩形的四个角。A 组只动了一个 Transform，其余 199 个 Image 可以继续使用自己的几何数据。

全部移动时，A、B 的均值差缩小到约 0.119 ms。这里还有一个容易误读的数字。A 组有一次采样达到 6.8366 ms，但 95% 的样本在 0.2512 ms 以内。这次采集没有保留那一帧的完整调用栈，单凭最大值无法把尖峰归因到 Image。B 组两种运动规模的更新开销都在零点几毫秒，单轮采样也不足以说明多动一些箭头反而更快。

### 3. 把 200 个子 Canvas 合到一起，省在哪里

换到 `UGUI.Rendering.RenderOverlays`，看同一批样本里 CPU 处理 Overlay 绘制的时间。这里只比较全部移动的三组。

| 画法 | 样本数 | 均值 | P95 | 最大值 |
| --- | ---: | ---: | ---: | ---: |
| A · Image | 909 | 0.0299 | 0.0399 | 0.0901 |
| B · MultiImage | 903 | 0.0298 | 0.0389 | 0.0640 |
| C · 独立子 Canvas | 677 | 1.1393 | 1.5669 | 2.2245 |

Frame Debugger 里，A、B 都只有一次 UI 绘制，这里两组的均值也都在 0.030 ms 左右。C 组要处理 200 个绘制事件，均值到了 1.1393 ms。把线统一到一层后，这个采样点平均少了约 1.11 ms。这个差值只描述本次编辑器里的 Overlay CPU 开销，整帧耗时和 GPU 时间要另行测量。

### 4. 回到头像指向线的选择

如果已经能把指向线集中放在同一层，先用普通 Image 做一版。抓一帧，看看线有没有合在一起。像 A 组这样已经只画一次，而且大部分线停着时，保留各自的 Image 就很合适。

如果位置和动画必须留在各自的头像层级里，而所有线又要统一画在头像背后，就可以像 B 组那样让头像继续管理各自的目标矩形，把画线的工作交给共享组件。

教程版只处理 Simple 矩形绘制，要求 Sprite 在图集里保持原方向且没有裁边。需要独立遮罩、点击判定或穿插在不同头像之间的线，保留各自的 Graphic 更容易表达这些关系。

遇到少量线频繁变化的情况，还可以把活动线和静止线分成两组，用上面的办法再比较多一次绘制和少重建一批顶点的成本。

<a id="benchmark-code"></a>

## 捌、 在自己的工程里复现

沿用第三章的 `MultiImage.cs` 和白色箭头。新建一个带 Main Camera 的空场景，创建空物体 `Benchmark`，挂上下面的 `ArrowBenchmark.cs`，把白色箭头拖进 **Arrow**。把 Game 视图设为 1080 × 1920，进入播放模式。脚本会创建 Canvas 和 200 个目标。

**Drawing** 选 `Images`、`Combined` 或 `SeparateCanvases`，分别对应 A、B、C。**Motion** 先用 `Still` 抓帧，然后切到 `One` 或 `All` 采样。切换任一选项都会重建测试对象，所以要跳过切换时的几帧。脚本里的 `Arrows.Move` 标记只包住位置写入和刷新请求，可以在 Profiler 里用它找到这一帧的起点。

```csharp
using Unity.Profiling;
using UnityEngine;
using UnityEngine.UI;

namespace MultiImageExample
{
    public sealed class ArrowBenchmark : MonoBehaviour
    {
        public enum Drawing { Images, Combined, SeparateCanvases }
        public enum Motion { Still, One, All }

        public Sprite arrow;
        public Drawing drawing;
        public Motion motion;

        private const int Columns = 10;
        private const int Count = 200;
        private static readonly ProfilerMarker MoveMarker = new ProfilerMarker("Arrows.Move");
        private readonly RectTransform[] targets = new RectTransform[Count];
        private readonly Vector2[] origins = new Vector2[Count];
        private RectTransform root;
        private MultiImage combined;
        private Drawing currentDrawing;
        private Motion currentMotion;
        private int frame;

#if UNITY_EDITOR
        private void Reset()
        {
            arrow = UnityEditor.AssetDatabase.LoadAssetAtPath<Sprite>("Assets/MultiImageArticle/Arrow.png");
        }
#endif

        private void Start()
        {
            if (arrow == null)
            {
                Debug.LogError("Assign the arrow sprite before starting the benchmark.", this);
                enabled = false;
                return;
            }

            Camera camera = Camera.main;
            if (camera != null)
            {
                camera.clearFlags = CameraClearFlags.SolidColor;
                camera.backgroundColor = new Color32(18, 26, 43, 255);
            }
            Build();
        }

        private void Build()
        {
            if (root != null)
            {
                root.gameObject.SetActive(false);
                Destroy(root.gameObject);
            }

            currentDrawing = drawing;
            currentMotion = motion;
            frame = 0;
            var canvas = new GameObject("Arrows", typeof(Canvas), typeof(CanvasScaler));
            root = (RectTransform)canvas.transform;
            root.SetParent(transform, false);
            canvas.GetComponent<Canvas>().renderMode = RenderMode.ScreenSpaceOverlay;
            var scaler = canvas.GetComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1080, 1920);
            scaler.screenMatchMode = CanvasScaler.ScreenMatchMode.Expand;

            combined = null;
            if (drawing == Drawing.Combined)
            {
                combined = canvas.AddComponent<MultiImage>();
                combined.sprite = arrow;
                combined.raycastTarget = false;
            }

            for (int i = 0; i < Count; i++)
            {
                var item = new GameObject("Arrow " + i, typeof(RectTransform));
                var rect = (RectTransform)item.transform;
                rect.SetParent(root, false);
                rect.sizeDelta = new Vector2(72, 36);
                int row = i / Columns;
                int column = i % Columns;
                origins[i] = new Vector2((column - 4.5f) * 104, (9.5f - row) * 92);
                rect.anchoredPosition = origins[i];
                targets[i] = rect;
                Color32 tint = (row + column) % 2 == 0
                    ? new Color32(255, 99, 99, 255)
                    : new Color32(66, 225, 163, 255);

                if (combined != null)
                {
                    combined.SetTarget(rect, tint);
                    continue;
                }

                if (drawing == Drawing.SeparateCanvases)
                    item.AddComponent<Canvas>().overrideSorting = true;
                var image = item.AddComponent<Image>();
                image.raycastTarget = false;
                image.sprite = arrow;
                image.color = tint;
            }

            Debug.Log($"ArrowBenchmark {drawing}/{motion} frame={Time.frameCount} " +
                      $"{Screen.width}x{Screen.height} quality={QualitySettings.names[QualitySettings.GetQualityLevel()]} " +
                      $"vSync={QualitySettings.vSyncCount} targetFPS={Application.targetFrameRate} " +
                      $"api={SystemInfo.graphicsDeviceType} cpu={SystemInfo.processorType}");
        }

        private void Update()
        {
            if (currentDrawing != drawing || currentMotion != motion)
                Build();
            if (motion == Motion.Still) return;

            using (MoveMarker.Auto())
            {
                float phase = (frame++ % 120) * (2 * Mathf.PI / 120);
                int moving = motion == Motion.One ? 1 : Count;
                for (int i = 0; i < moving; i++)
                {
                    float offset = 18 * Mathf.Sin(phase + i * 0.17f);
                    targets[i].anchoredPosition = origins[i] + Vector2.up * offset;
                }

                if (combined != null)
                    combined.Refresh();
            }
        }

        private void OnDestroy()
        {
            if (root != null) Destroy(root.gameObject);
        }
    }
}
```

<a id="rebuild-cost"></a>

## 玖、 都只画一次，时间花在哪儿了

第七章留下了一个问题。200 支箭头一起移动时，普通 Image 的 Canvas 更新均值是 0.2176 ms，MultiImage 是 0.3371 ms。两边最后都只画一次，差出来的 0.1195 ms 花在了哪里？

### 1. 先数一数，谁在重新画四边形

给普通 Image 派生一个只加计数器的类。每次它生成局部网格时，记一笔。

```csharp
protected override void OnPopulateMesh(VertexHelper vh)
{
    calls++;
    base.OnPopulateMesh(vh);
}
```

再在 MultiImage 的 `UpdateGeometry` 入口加一个计数器。等初始化结束，读取采样前后的差值。

| 绘制组件 | 两次读数间的 Update 次数 | 新增几何生成次数 |
| --- | ---: | ---: |
| 200 个普通 Image | 10,659 | 0 次 OnPopulateMesh |
| 1 个 MultiImage | 10,617 | 10,617 次 UpdateGeometry |

这两列计数比实际采样帧数多一点，读数还包括采集器启动和查询前后的几帧。普通 Image 在初始化时已经生成了自己的矩形。箭头向上平移 10 个单位，左下角在图片自己的局部空间里仍然是 `(-36, -18)`。Canvas 还要处理变换和批次，但这次平移没有让 Image 重画矩形。

换到 MultiImage，每个箭头的四个角都记录在**同一个根节点的局部空间**里。第一支箭头向上平移 10 个单位，它对应的前四个顶点的 Y 都要加 10。第三章的代码一进 `OnPopulateMesh` 就清空列表，接着把所有 200 支箭头都写一遍。

### 2. 把位置固定，只改变是否刷新

这次用同版本 Unity 2022.3.62f3c1 的 Built-in 测试工程，分辨率 1080 × 1920，Direct3D 11，CPU 为 i7-6700K。第七章使用 URP，两次实验分别在各自工程内比较。第二轮保留了教程的几何生成逻辑，用定长数组管理 200 个目标，关闭保持比例，固定每支箭头的尺寸、颜色和可见性。

每组预热约 3 秒，后台逐帧采样 10 秒，交替顺序跑 5 轮。9 个版本合计 45 个窗口、97,767 帧。表中时间为 Canvas 更新的合并样本均值和 P95，单位为毫秒。

| 试验 | 变化条件 | 均值 | P95 |
| --- | --- | ---: | ---: |
| A | 普通 Image，全部移动 | 0.2028 | 0.2683 |
| B0 | 全量重建，全部移动 | 0.3385 | 0.4180 |
| B1 | 全部静止，跳过刷新 | 0.0149 | 0.0202 |
| B2 | 全部静止，每帧强制刷新 | 0.3836 | 0.5101 |
| B3 | 直接子节点，仅计算平移 | 0.3068 | 0.4028 |
| B4 | 坐标数组，仍用 VertexHelper | 0.2209 | 0.2801 |
| B5 | 坐标数组，复用 Mesh | 0.0613 | 0.0825 |
| CacheRT | 保留节点和矩阵，复用 Mesh | 0.1459 | 0.2031 |
| P | 全量路径分段计时 | 0.3384 | 0.4470 |

B1 和 B2 的画面完全相同。只多做一次刷新请求，Canvas 更新均值就增加了 0.3687 ms。包住刷新请求的 `Arrows.Move` 只有 0.0054 ms。只给 `Refresh()` 本身打点，很容易漏掉后面的重建。

### 3. 把一次重建拆开计时

为了让每个阶段只进入一次计时区间，我把读取目标、变换顶点和写入顶点拆成三次遍历，中间结果放进预分配数组。P 组的 `UpdateGeometry` 均值为 0.3113 ms，B0 为 0.3120 ms，两条路径总时间接近。下表只描述 P 组。

| 计时区间 | 均值（ms） | 占几何更新均值 |
| --- | ---: | ---: |
| 读取有效状态、矩形和世界矩阵 | 0.0924 | 29.7% |
| 矩阵相乘并变换四角 | 0.0471 | 15.1% |
| 计算颜色、写顶点和索引 | 0.1079 | 34.7% |
| VertexHelper.FillMesh | 0.0559 | 18.0% |
| CanvasRenderer.SetMesh | 0.0033 | 1.1% |

**写入 VertexHelper 和 FillMesh 两项合计占几何阶段的 52.6%。** 只把矩阵换成位置加法，B3 仍然需要 0.3068 ms。更值得先试的办法，是把不变的 UV、颜色和索引留下来。

`SetMesh` 的 0.0033 ms 只包括提交调用本身。Canvas 后续的合批和 GPU 执行不在这个数字里。

<a id="cached-multiimage"></a>

## 拾、 让 MultiImage 只更新变化的属性

### 1. 先把网格留到下一帧

两支箭头共用 8 个顶点。把红箭头从左边移到右边，组成它的两个三角形仍然可以使用 `0, 1, 2` 和 `2, 3, 0`。纹理坐标、顶点颜色同样可以沿用。

在第三章的实现上继续改，先给组件准备一个归自己管理的 Mesh。这里保留最小代码，完整版本还要处理禁用、销毁、空列表和回退。

```csharp
cached = new Mesh { name = "MultiImage (owned)" };
cached.MarkDynamic();

// 初始化，或有效目标的数量、顺序发生变化
OnPopulateMesh(helper);
helper.FillMesh(cached);
canvasRenderer.SetMesh(cached);
```

下一帧仅仅移动目标时，复用之前分配的位置数组。

```csharp
// vertices 已按绘制顺序写好四角
cached.SetVertices(vertices, 0, active * 4);
canvasRenderer.SetMesh(cached);
```

这里传入的 `active * 4` 是有效顶点数。数组可能预留了 256 个目标的空间，当前只有 200 个目标，提交时就应该传 800 个顶点。

### 2. 什么时候必须整张重建

假设 A、B、C 占用第 0、1、2 个四边形。隐藏 B 后，C 要移到第 1 个位置。只刷新坐标会让 C 用上 B 的颜色，这时要重建有效目标表。

| 发生的变化 | 优化版的处理 |
| --- | --- |
| 增删、显隐、顺序改变、尺寸变为零 | 重建有效目标表、顶点与索引 |
| 位置、旋转、缩放、非零尺寸变化 | 重新计算四角，更新位置 |
| 只改颜色 | 更新颜色流 |
| 更换 Sprite | 重读 UV，并重新检查保持比例后的四角 |
| 没有变化 | 跳过几何提交 |

`MultiImageMesh` 在 `UpdateGeometry` 里分派这些工作。若同一个物体上还有 Shadow、Outline 等 `IMeshModifier`，则交给标准 UGUI 路径，让它继续修改网格。标准路径会付出完整重建的成本。

### 3. 从第三章切换到缓存版

[配套源码](https://github.com/codingriver/codingriver.github.io/tree/master/examples/ugui-multiimage) 中的优化版使用单独的命名空间，便于和教程版放在同一工程。新建组件时选择 **Optimized Multi Image**，保留原来表示箭头的两个 RectTransform。

```csharp
using CachedImage = MultiImageExample.Optimized.MultiImage;

// 在控制脚本里注册一次
arrows.SetTarget(a, Color.red);
arrows.SetTarget(b, Color.green);

// 一帧内把变换全部写完，再通知组件
a.anchoredPosition += Vector2.up * 10;
b.localRotation = Quaternion.Euler(0, 0, 30);
arrows.Refresh();

// 只改颜色时单独通知
arrows.SetTargetColor(b, Color.cyan);
```

手动刷新适合所有变换都由同一段代码驱动的场景。多个动画脚本分别控制头像时，也可以开启 `AutoTrack`。它会在 `LateUpdate` 检查各目标，即使画面静止也有检查成本。若布局在它之后才变化，就在布局结束后显式刷新。

<a id="hud-data"></a>

## 拾壹、 让 HUD 直接提供图片数据

### 1. 去掉中间的目标节点

地图系统通常已经知道标记要画在哪里。如果把坐标写进 200 个 RectTransform，绘制时再逐个读回来，等于让同一组位置绕了一圈。可以直接把坐标、尺寸、颜色和旋转角传给 `HUDMultiImage`。

```csharp
using MultiImageExample.Optimized;

// hud 是挂在绘制根节点上的 HUDMultiImage
hud.Reserve(200);
var item = HUDImageItem.Create(
    new Vector2(-80, -60), new Vector2(72, 36));
item.anchor = Vector2.one;
item.pivot = new Vector2(0, 0.5f);
var handle = hud.Add(item);

hud.SetRotation(handle, 45);
hud.SetColor(handle, Color.green);
```

`Add` 返回一个句柄。绘制顺序和句柄分别管理，移除前面的目标后，原句柄依然能找到自己的图片。回收调用 `hud.Remove(handle)`，该槽位的版本号随之增加。即便下一张图片复用了这个位置，旧句柄也不能改动新图片。

### 2. Anchor 决定从哪里量，Pivot 决定绕哪里转

还是拿 300 × 150、中心为原点的矩形举例。右上角在 `(150, 75)`。Anchor 取 `(1, 1)`，偏移为 `(-80, -60)`，于是图片轴心落在 `(70, 15)`。

```csharp
Vector2 point = rootRect.min
    + Vector2.Scale(rootRect.size, item.anchor)
    + item.position;
```

把 Pivot 放在箭尾中点 `(0, 0.5)`。一支宽 72、高 36 的箭头，相对轴心的左下角为 `(0, -18)`，右上角为 `(72, 18)`。绕 Z 轴逆时针转 90 度，左下角变成 `(18, 0)`，右上角变成 `(-18, 72)`。加上轴心位置后，两点分别落在 `(88, 15)` 和 `(52, 87)`。

每支箭头只需计算一对正弦和余弦。把旋转后的宽向量记为 `u`，高向量记为 `v`，四个角就能通过加法得到。

```csharp
Vector2 u = new Vector2(cos, sin) * width;
Vector2 v = new Vector2(-sin, cos) * height;
Vector2 bottomLeft = point - u * pivot.x - v * pivot.y;
Vector2 topLeft = bottomLeft + v;
Vector2 topRight = topLeft + u;
Vector2 bottomRight = bottomLeft + u;
```

零度旋转直接用 `cos = 1`、`sin = 0`。在 `HUDMultiImageDemo` 里选 **Point At**，拖动 Focus 参数，观察箭头朝向。四角的黄色标记使用不同的 Anchor，改变画布尺寸后仍贴着相应的角。

![HUD 中 200 支青色箭头分别指向中心，四个黄色标记紧贴画布四角](image/UGUI-MultiImage/hud-focus.png)

*UPilot 在 Game View 采集的原图。Focus 设为 (0, 0)。每支青色箭头用目标点减去自己的位置，再用 `Mathf.Atan2` 求朝向。黄色标记保持原来的角度。*

<a id="partial-buffer"></a>

## 拾贰、 只移动一支箭头，要写回多少个顶点

### 1. 分清重算和提交

上一章把目标改成了数组，但如果最后仍然调用 `SetVertices(positions, 0, 800)`，只动一支箭头也会把 800 个位置传给 Mesh。

新版 HUD 把位置、颜色、UV 分成三个顶点流。每个位置占 12 字节，颜色占 4 字节，UV 占 8 字节。移动一个目标时，只改它对应的四个位置。

```csharp
int start = drawIndex * 4;
mesh.SetVertexBufferData(
    positions, start, start, 4, 0,
    MeshUpdateFlags.DontRecalculateBounds);
```

前一个 `start` 是源数组的起始位置，后一个是目标顶点缓冲的起始位置。末尾的 `0` 指位置流。关闭自动 Bounds 计算后，组件需要维护自己的包围盒。特别是最左边的箭头向内移动时，旧边界可能要收缩。示例保存了每个四边形的包围矩形，原边界发生变动时重新聚合。

### 2. 合并连续区间

假设发生移动的是绘制序号 10、11、12、30，序号从零开始。前三个四边形在内存里相邻。

| 绘制序号 | 顶点区间，右端不包含 | 写入位置数 |
| --- | --- | ---: |
| 10、11、12 | [40, 52) | 12 |
| 30 | [120, 124) | 4 |

于是需要重算 16 个顶点，发起两次区间写入。对应的位置数据为 192 字节。提交整个位置流则要传 800 个位置，共 9,600 字节。这里计算的是 C# 调用 Mesh API 时指定的数据量，不能直接推断 CanvasRenderer 内部的复制量或 GPU 总线流量。

### 3. 什么时候值得提交整个属性流

如果移动的是 0、2、4、6 等间隔分布的元素，合并以后仍有许多小区间。每次提交都有调用成本。示例先采用两个便于验证的条件，某一属性变化的元素达到一半，或者合并后超过 8 段，就提交整个属性流。此时仍然只重算变化元素。

这两个阈值只是初值。运行 `ArrowBenchmark`，分别选择 **Whole** 和 **Adaptive**，将 Work 设为 **Custom**。先保持 Changes 不变，切换 Scattered 看分布的影响，再改变 Changes 找到耗时交叉点。

<a id="optimized-results"></a>

## 拾叁、 分开看原型实测和完整组件复测

### 1. 缓存网格带来了多少收益

回到第二轮，先比较同一批 200 支箭头全部移动时的四个版本。单位为毫秒。

| 方案 | 移动逻辑均值 | Canvas 更新均值 | 两段合计 |
| --- | ---: | ---: | ---: |
| 普通 Image | 0.1112 | 0.2028 | 0.3140 |
| 全量重建 | 0.1034 | 0.3385 | 0.4419 |
| CacheRT 原型 | 0.1042 | 0.1459 | 0.2502 |
| B5 原型 | 0.0171 | 0.0613 | 0.0784 |

相对 B0，CacheRT 的 Canvas 均值降低 56.9%，B5 降低 81.9%。前者保留完整矩阵，同时省略了固定集合内的部分有效性检查。后者使用固定尺寸、固定颜色和纯平移，**每帧仍提交全部 800 个位置**。所以这组结果能说明缓存静态属性的价值，无法用来估算局部写入的收益。

用 Frame Debugger 分别选中四组的 Overlay Mesh 事件，事件详情均为 1 次绘制、800 个顶点和 1,200 个索引。把动画锁在 120 帧周期的第 30 个相位，比较 1080 × 1920 的 Game View 截图，四组画面逐像素一致。

![第二轮 B5 缓存网格原型在第 30 个相位的 200 支红绿箭头](image/UGUI-MultiImage/cached-arrows.png)

*第二轮 UPilot Game View 原图。红绿两色交替，便于发现删除或重排目标后出现的颜色错位。*

### 2. 怎样检查完整组件

完整源码增加了动态目标、旋转、可见性、局部更新和 Bounds 维护。复测时，把场景清空，只挂配套示例的 `MultiImageExample.Samples.ArrowBenchmark`，分别选择五种 Drawing。

| 选项 | 测试对象 |
| --- | --- |
| Images | 同一 Canvas 下的普通 Image |
| Tutorial | 第三章全量重建逻辑 |
| Cached | 通用缓存版，手动刷新 |
| Whole | HUD 计算变化元素，提交完整属性流 |
| Adaptive | HUD 计算变化元素，自动选择提交区间 |

Work 依次选 Still、One、Partial 和 All，对应移动 0、1、20 和 200 支。打开 **One** 时，先观察 Adaptive 的 Recalculated Positions 和 Position Vertices Sent。两项都应为 4，再比较 Whole 的写入量。如果 Inspector 显示 Standard UGUI，需要先核实附加顶点通道或网格效果是否触发回退。

### 3. 先按每帧移动的数量选方案

第三轮在第二轮的 Built-in 工程里重新跑了五种画法。Tutorial 直接使用第三章的列表版代码，只调整了类名和命名空间。每种画法分别测试静止、移动 1 支、20 支、200 支。每次切换后预热约 3 秒，再采 10 秒。各轮轮换起点，交替正反顺序。5 轮合计 100 个窗口、229,330 帧。

下面是 `PostLateUpdate.PlayerUpdateCanvases` 的合并帧均值，单位为毫秒。最后一列单列全部移动时的 P95。

| 画法 | 静止 | 动 1 支 | 动 20 支 | 动 200 支 | 全动 P95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Images | 0.0147 | **0.0281** | **0.0444** | 0.1981 | 0.2733 |
| Tutorial | 0.0149 | 0.3849 | 0.3760 | 0.3544 | 0.5023 |
| Cached | 0.0147 | 0.2509 | 0.2481 | 0.2295 | 0.3372 |
| Whole | 0.0134 | 0.0851 | 0.0889 | 0.1007 | 0.1349 |
| Adaptive | 0.0136 | 0.0827 | 0.0861 | **0.0998** | 0.1289 |

**只动 1 支或 20 支，普通 Image 最省。全部移动时，两个 HUD 版本的 Canvas 更新都在 0.10 ms 左右。** 中间还有很大的区间，这张表无法告诉我们从第几支箭头开始就该切换方案。

全部移动时，Cached 相对 Tutorial 节省 35.2%，Adaptive 节省 71.8%。逐轮比较，前者节省 33.2% 到 40.5%，后者节省 70.8% 到 73.6%。如果把 Update 中的 `Arrows.Move` 也计入，普通 Image、Tutorial、Cached、Adaptive 这两段分别合计 0.3112、0.4624、0.3364、0.1243 ms。这里没有把全帧 CPU 或 GPU 的其他工作算进去。

通用版保留了目标的层级、尺寸和显隐判断，移动时仍要逐个验证。200 支一起移动，`MI.ValidateTargets` 用了 0.0850 ms，`MI.UpdatePositions` 用了 0.0807 ms。即使省下了每帧重写颜色、UV 和索引的时间，通用版仍比已经合批的普通 Image 慢。选择它的理由是头像能各自管理位置，所有线又能集中绘制。

### 4. 写入量降了 200 倍，为什么耗时只差一点

只移动第 1 支箭头时，Whole 和 Adaptive 都只算了 4 个顶点。Whole 把 800 个位置写给 Mesh，Adaptive 只写 4 个。按每个位置 12 字节算，调用时的数据量从 9,600 字节降到 48 字节。

再看 Canvas 更新均值，0.0851 ms 和 0.0827 ms 只差约 0.0024 ms。五轮配对里有三轮 Adaptive 较快，两轮 Whole 较快。区间合并、调用 Mesh API、维护包围盒和提交网格都要花时间，减少写入的字节数不会让这些成本等比例下降。这个规模下，单箭头场景中两种提交策略的胜负还不稳定。

还有个容易忽略的细节。One 移动的是左上角那一支。它的左边缘和整组的左边缘重合。代码发现旧矩形碰到包围盒边界，就重新合并所有矩形。哪怕箭头只沿 Y 轴移动，也会触发这个检查。

为了验证这一点，固定使用 Adaptive，每次只动一支，对比最左列的第 0 项和内部的第 97 项（从零开始计数）。两组都只算 4 个位置、只写 4 个位置。另采 5 轮、10 个窗口、23,336 帧。下表对五个窗口的均值取算术平均，单位为毫秒。

| 采样点 | 移动边缘箭头 | 移动内部箭头 |
| --- | ---: | ---: |
| Canvas 更新 | 0.08642 | 0.06710 |
| 更新包围盒 MI.UpdateBounds | 0.02012 | 0.00026 |
| 提交位置 MI.UploadPositions | 0.01729 | 0.01724 |

边缘组的 Canvas 在五轮中都更慢。两组位置写入耗时几乎相同，包围盒开销的差距却足以解释这次 Canvas 均值的变化。**局部更新了顶点，仍可能遍历全部矩形。** 如果屏幕边缘的指示器经常移动，下一步可以按轴判断旧极值是否真的向内收缩，再决定是否重新扫描。

### 5. 连续移动和分散移动有什么区别

把 Work 改成 Custom。在 200 支中选 10 支，第一次选连续的前 10 支，第二次打开 Scattered，按固定种子打乱顺序再取 10 支。下面的写入量取每个窗口结束时最近一次提交的计数，Canvas 时间仍是合并帧均值。

| 变化方式 | 重算位置数 | Adaptive 写入位置数 | Whole 耗时 | Adaptive 耗时 |
| --- | ---: | ---: | ---: | ---: |
| 连续 10 支 | 40 | 40 | 0.0890 ms | 0.0892 ms |
| 分散 10 支 | 40 | 800 | 0.0877 ms | 0.0896 ms |
| 连续 50 支 | 200 | 200 | 0.0966 ms | 0.0932 ms |
| 分散 50 支 | 200 | 800 | 0.0907 ms | 0.0929 ms |
| 连续 100 支 | 400 | 800 | 0.1040 ms | 0.1081 ms |

在这次乱序中，10 支箭头已经超过 8 个连续区间。Adaptive 放弃分段，仍只计算 40 个位置，最后写入 800 个。连续 100 支则触发了另一条规则，变化比例达到一半。两种情况都能省计算，但都没有省写入量。

注意最后一行。两种策略做了相同数量的计算和写入，均值仍有差距。前几行的微小差异也可能受到运行波动影响。这里保留 50% 和 8 段作为示例初值。想确定目标机上的最佳阈值，还要在相同输入下改变阈值，逐个比较。

### 6. 开了自动跟踪，静止时还有哪些开销

把 Drawing 改成 Auto，Work 设为 Still。200 支箭头全部静止，Canvas 更新均值只有 0.0149 ms，和手动刷新的 0.0147 ms 很接近。再打开 Profiler 里的 `LateUpdate`，看 `MI.TrackTargets`，这一段单独就花了 **0.1677 ms**。

自动跟踪检查矩形、激活状态和变换矩阵，遇到第一个变化就请求刷新并退出。One 让第一个目标移动，检查均值只有 0.0114 ms。静止时必须查完 200 项才能确定没有变化。如果改位置的代码就在手边，批量改完调一次 `Refresh()` 最直接。由布局组件或外部动画控制的目标才需要权衡自动检查的成本。

### 7. 数量增加、改色和回收时会怎样

把移动数量扩大到 500 和 1,000。为了让箭头都在屏幕内，示例会调整大小和行列数。只在同一行内比较 Canvas 均值，单位为毫秒。

| 全部移动 | Images | Tutorial | Cached | Adaptive |
| --- | ---: | ---: | ---: | ---: |
| 200 支 | 0.1981 | 0.3544 | 0.2295 | 0.0998 |
| 500 支 | 0.4775 | 0.8077 | 0.4774 | 0.1559 |
| 1,000 支 | 0.9255 | 1.4910 | 0.9078 | 0.2511 |

再回到 200 支，给每支箭头不同的旋转角。Cached 和 Adaptive 的均值分别为 0.2525 和 0.1255 ms。只改变前 20 支的颜色时，这两项降到 0.2060 和 0.0654 ms，HUD 可以只写颜色流。

如果每帧移除一支再注册回来，Cached 和 Adaptive 分别用 0.3978 和 0.1655 ms。单独回收一支比移动全部 200 支还贵。原因是删除改变了绘制顺序，组件需要重建索引和各属性流。比如箭头从左边飞到右边，只需调用 `SetPosition`，没有必要重新注册。

分配也值得检查。另开 Profiler，逐帧检查主线程的 `GC.Alloc`。在每组 30 个有效帧里，通用版每帧移除再注册一个目标，`Arrows.Move` 每帧都出现一次分配。对照源码，重新注册会执行 `new Target`。HUD 在已有容量内复用槽位，这个测试没观察到分配。两版在 200 支全部移动时，移动和几何更新标记内都没有观察到分配。这个结果只覆盖采到的作用域和帧。

核心和补充测试共 350 个窗口、783,611 帧。下载包里的 `Results.md` 保留了每种负载的分位数和同轮对照。以上数字来自 Unity Editor 主线程，实际项目还要在目标设备上确认。

### 8. 一张相同的截图还不够

如果只看第三轮首次测试的第 30 个相位，五种画法的结果完全一致。接着检查第 0、60、90 个相位，两个 HUD 版本分别有 115、280、163 个像素和普通 Image 不同。每个颜色通道的最大差值只有 2，肉眼很难发现。

![相位 0 的普通 Image 与修正前的 HUD 箭头局部放大，黄色标出轮廓附近 115 个不同的像素](image/UGUI-MultiImage/subpixel-diff.png)

*从两张 UPilot 原图裁出同一个 88 × 50 的区域，用最近邻放大。右图中只要一个通道的值不同，就给这个像素涂上黄色。*

其中一支箭头的局部 Y 坐标约为 677.4902，根节点的世界 Y 坐标为 960。普通 Image 经过父节点变换，世界 Y 坐标约为 1637.49023。把根节点的偏移减回去，得到 677.490234375。直接在局部坐标里计算四角，浮点舍入的顺序略有不同。在纹理采样边缘，这一点差异就可能改变颜色。

示例只在 **1∶1 且仅平移的 Overlay 根节点**上让轴心经过同样的加减运算。调整后重新跑完 15 个测试，再分别抓取五种画法在四个相位的 1080 × 1920 原图。20 张截图与各自相位的普通 Image 对照，差异均为 0 像素。五次 Frame Debugger 事件详情也都保持 1 次 UI 绘制、800 个顶点和 1,200 个索引。这个结论适用于本次画布和输入条件。

把 Work 换成 One、Partial、Paint，在相位 30 再比较 Images、Cached、Adaptive，三组画面仍然一致。换成 Turn，200 支箭头各自旋转，Cached 与 Images 一致，Adaptive 有 176 个像素不同，占全图约 0.0085%，单通道最大差值为 3。HUD 使用正弦、余弦计算四角，普通 Image 使用 RectTransform 的变换。这里保留实测差异，纯平移的结论不能直接套用到旋转。

最后检查实际 HUD 常见的裁剪问题。把四个箭头放在四角，中间的红箭头用 (0.25, 0.75) 作轴心旋转 38°。先看完整图，再让父节点只显示中间 540 × 270 的区域，同时把 CanvasGroup 的 Alpha 降到 0.5。

![左侧是四角锚点与偏心旋转箭头，右侧是父节点裁剪并降低透明度后的效果](image/UGUI-MultiImage/hud-mask.png)

*两张 UPilot 原图的同一区域。右侧使用 RectMask2D。裁剪影响整组图标，四角的绿色箭头只剩下一部分。*

分别测试无遮罩、RectMask2D、模板 Mask，再将绘制根节点从 600 × 300 改成 480 × 240。每种条件下，两版输出与普通 Image 的截图都逐像素一致。这里验证的是整组共用父节点效果，单支箭头仍然不能拥有独立的遮罩。

<a id="choose-multiimage"></a>

## 拾肆、 回到头像指向线，应该选哪个版本

先拿一条线想一想，谁负责它的位置，谁负责它的绘制顺序？

- 如果线能和其他线一起放进同一个 Canvas，已经合成一次绘制，大部分时间又停在原地，可以先保留普通 Image。
- 如果头像各自带着一条线，所有线又必须排在头像后面，通用 MultiImage 可以让目标留在原来的层级里，继续跟随父节点动画。
- 如果地图系统已经计算出位置和朝向，HUDMultiImage 可以直接使用这些值。需要动态显隐或复用时，保留好每个图标的句柄。
- 如果每张图都需要独立遮罩、点击判定或穿插绘制，独立 Graphic 更容易实现。若只有少数图片频繁移动，记得先比较 One 和 Partial 两组。

[下载配套示例源码 ZIP](https://codingriver.github.io/downloads/ugui-multiimage.zip) · [查看源码和测试说明](https://github.com/codingriver/codingriver.github.io/tree/master/examples/ugui-multiimage)

源码里的三个示例都可以从空物体开始。将 Runtime、Editor 和 Samples 一起复制进 Assets，留空 Arrow 字段会自动生成白色箭头。需要跑自动化测试时再加入 Tests 和 Unity Test Framework。
