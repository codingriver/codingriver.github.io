using System;
using System.Collections.Generic;
using Unity.Profiling;
using UnityEngine;
using UnityEngine.Rendering;

namespace MultiImageExample.Optimized
{
    [AddComponentMenu("UI/Optimized HUD Multi Image")]
    public sealed class HUDMultiImage : MultiImageMesh
    {
        struct Slot
        {
            public HUDImageItem item;
            public uint generation;
            public int draw;
            public bool live;
        }

        static readonly ProfilerMarker MergeRanges = new ProfilerMarker("MI.MergeDirtyRanges");
        static readonly ProfilerMarker BoundsMarker = new ProfilerMarker("MI.UpdateBounds");
        static readonly VertexAttributeDescriptor[] Layout =
        {
            new VertexAttributeDescriptor(VertexAttribute.Position, VertexAttributeFormat.Float32, 3, 0),
            new VertexAttributeDescriptor(VertexAttribute.Color, VertexAttributeFormat.UNorm8, 4, 1),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord0, VertexAttributeFormat.Float32, 2, 2)
        };

        readonly List<int> order = new List<int>();
        readonly Stack<int> free = new Stack<int>();
        readonly DirtyRangeSet moved = new DirtyRangeSet(), painted = new DirtyRangeSet();
        Slot[] slots = Array.Empty<Slot>();
        int[] drawSlots = Array.Empty<int>();
        ushort[] indices = Array.Empty<ushort>();
        Rect[] boxes = Array.Empty<Rect>();
        int highWater;
        Rect union, root;
        Vector2 overlayOrigin;
        Bounds bounds;
        bool incompatible;
        [SerializeField] bool forceWholeStream;

        public int Count => order.Count;
        public bool ForceWholeStream
        {
            get => forceWholeStream;
            set => forceWholeStream = value;
        }

        protected override bool StandardOnly => incompatible ||
            (canvas && canvas.additionalShaderChannels != AdditionalCanvasShaderChannels.None);

        protected override bool CanFallback(Exception error)
        {
            if (!(error is NotSupportedException || error is UnityException || error is ArgumentException))
                return false;
            incompatible = true;
            return true;
        }

        public void Reserve(int capacity)
        {
            ReserveVertices(capacity);
            if (capacity <= slots.Length) return;
            int n = vertices.Length / 4;
            Array.Resize(ref slots, n);
            Array.Resize(ref drawSlots, n);
            Array.Resize(ref boxes, n);
            Array.Resize(ref indices, n * 6);
            order.Capacity = n;
            moved.Reserve(n);
            painted.Reserve(n);
        }

        public HUDImageHandle Add(HUDImageItem item)
        {
            if (order.Count == MaxItems) throw new InvalidOperationException("HUD quad limit reached");
            Reserve(order.Count + 1);
            int i = free.Count > 0 ? free.Pop() : highWater++;
            ref Slot s = ref slots[i];
            s.live = true;
            s.item = item;
            s.draw = -1;
            order.Add(i);
            RefreshAll();
            return new HUDImageHandle(this, i, s.generation);
        }

        bool Valid(HUDImageHandle h) => ReferenceEquals(h.Owner, this) &&
            (uint)h.Index < (uint)highWater && slots[h.Index].live &&
            slots[h.Index].generation == h.Generation;

        public bool TryGet(HUDImageHandle h, out HUDImageItem item)
        {
            if (Valid(h)) { item = slots[h.Index].item; return true; }
            item = default;
            return false;
        }

        public bool Remove(HUDImageHandle h)
        {
            if (!Valid(h)) return false;
            ref Slot s = ref slots[h.Index];
            s.live = false;
            s.generation++;
            free.Push(h.Index);
            order.Remove(h.Index);
            RefreshAll();
            return true;
        }

        public void Clear()
        {
            foreach (int i in order)
            {
                slots[i].generation++;
                slots[i].live = false;
            }
            order.Clear();
            free.Clear();
            highWater = 0;
            RefreshAll();
        }

        public bool SetItem(HUDImageHandle h, HUDImageItem value)
        {
            if (!Valid(h)) return false;
            ref Slot s = ref slots[h.Index];
            HUDImageItem old = s.item;
            s.item = value;
            if (old.Drawable != value.Drawable) { RefreshAll(); return true; }
            if (!value.Drawable || s.draw < 0) return true;
            bool move = !old.position.Equals(value.position) || !old.size.Equals(value.size) ||
                !old.anchor.Equals(value.anchor) || !old.pivot.Equals(value.pivot) || old.rotation != value.rotation;
            bool paint = old.color.r != value.color.r || old.color.g != value.color.g ||
                old.color.b != value.color.b || old.color.a != value.color.a;
            if (move) moved.Add(s.draw);
            if (paint) painted.Add(s.draw);
            // The bitmaps select local changes. A flag from Image forces the entire attribute.
            if (move || paint) Mark(MeshDirtyFlags.None);
            return true;
        }

        public bool SetPosition(HUDImageHandle h, Vector2 value)
        {
            if (!Valid(h)) return false;
            ref Slot s = ref slots[h.Index];
            if (s.item.position.Equals(value)) return true;
            s.item.position = value;
            if (s.draw >= 0) { moved.Add(s.draw); Mark(MeshDirtyFlags.None); }
            return true;
        }

        public bool SetSize(HUDImageHandle h, Vector2 value)
        {
            if (!TryGet(h, out var item)) return false;
            item.size = value;
            return SetItem(h, item);
        }

        public bool SetAnchor(HUDImageHandle h, Vector2 value)
        {
            if (!TryGet(h, out var item)) return false;
            item.anchor = value;
            return SetItem(h, item);
        }

        public bool SetPivot(HUDImageHandle h, Vector2 value)
        {
            if (!TryGet(h, out var item)) return false;
            item.pivot = value;
            return SetItem(h, item);
        }

        public bool SetRotation(HUDImageHandle h, float value)
        {
            if (!TryGet(h, out var item)) return false;
            item.rotation = value;
            return SetItem(h, item);
        }

        public bool SetVisible(HUDImageHandle h, bool value)
        {
            if (!TryGet(h, out var item)) return false;
            item.visible = value;
            return SetItem(h, item);
        }

        public bool SetColor(HUDImageHandle h, Color32 value)
        {
            if (!TryGet(h, out var item)) return false;
            item.color = value;
            return SetItem(h, item);
        }

        void BuildOrder()
        {
            active = 0;
            foreach (int i in order)
            {
                ref Slot s = ref slots[i];
                if (!s.item.Drawable) { s.draw = -1; continue; }
                s.draw = active;
                drawSlots[active] = i;
                int k = 6 * active, v = 4 * active;
                indices[k] = indices[k + 5] = (ushort)v;
                indices[k + 1] = (ushort)(v + 1);
                indices[k + 2] = indices[k + 3] = (ushort)(v + 2);
                indices[k + 4] = (ushort)(v + 3);
                active++;
            }
        }

        void Quad(int i, Vector2 spriteSize, bool fit)
        {
            ref HUDImageItem item = ref slots[drawSlots[i]].item;
            Vector2 size = item.size;
            if (fit) size = spriteSize * Mathf.Min(size.x / spriteSize.x, size.y / spriteSize.y);
            float x = root.x + root.width * item.anchor.x + item.position.x;
            float y = root.y + root.height * item.anchor.y + item.position.y;
            // A translated 1:1 overlay rounds the child origin in world space
            // before applying the local corners. Preserve that subpixel behaviour.
            x = (float)(x + overlayOrigin.x) - overlayOrigin.x;
            y = (float)(y + overlayOrigin.y) - overlayOrigin.y;
            int k = 4 * i;
            if (item.rotation == 0)
            {
                // Match Image: derive both edges locally before adding the translation.
                // Adding the width to an already translated corner changes rounding.
                float dx = -item.pivot.x * size.x, dy = -item.pivot.y * size.y;
                float left = x + dx, right = x + (dx + size.x);
                float bottom = y + dy, top = y + (dy + size.y);
                vertices[k] = new Vector3(left, bottom);
                vertices[k + 1] = new Vector3(left, top);
                vertices[k + 2] = new Vector3(right, top);
                vertices[k + 3] = new Vector3(right, bottom);
                boxes[i] = Rect.MinMaxRect(left, bottom, right, top);
                return;
            }
            float angle = item.rotation * Mathf.Deg2Rad;
            float c = Mathf.Cos(angle), s = Mathf.Sin(angle);
            float ux = size.x * c, uy = size.x * s, vx = -size.y * s, vy = size.y * c;
            x -= ux * item.pivot.x + vx * item.pivot.y;
            y -= uy * item.pivot.x + vy * item.pivot.y;
            vertices[k] = new Vector3(x, y);
            vertices[k + 1] = new Vector3(x + vx, y + vy);
            vertices[k + 2] = new Vector3(x + ux + vx, y + uy + vy);
            vertices[k + 3] = new Vector3(x + ux, y + uy);
            boxes[i] = new Rect(x + Mathf.Min(0, ux) + Mathf.Min(0, vx),
                y + Mathf.Min(0, uy) + Mathf.Min(0, vy),
                Mathf.Abs(ux) + Mathf.Abs(vx), Mathf.Abs(uy) + Mathf.Abs(vy));
        }

        static Rect Union(Rect a, Rect b) => Rect.MinMaxRect(
            Mathf.Min(a.xMin, b.xMin), Mathf.Min(a.yMin, b.yMin),
            Mathf.Max(a.xMax, b.xMax), Mathf.Max(a.yMax, b.yMax));

        void Recalculate(bool all, Sprite source)
        {
            Vector2 size = source.rect.size;
            bool fit = preserveAspect;
            bool scan = all;
            if (all) moved.Clear();
            using (Positions.Auto())
            {
                if (all || moved.Count == active)
                {
                    for (int i = 0; i < active; i++) Quad(i, size, fit);
                    scan = true;
                    stats.calculatedVertices = active * 4;
                }
                else
                {
                    for (int i = moved.Next(0); i >= 0; i = moved.Next(i + 1))
                    {
                        var old = boxes[i];
                        if (old.xMin <= union.xMin || old.xMax >= union.xMax ||
                            old.yMin <= union.yMin || old.yMax >= union.yMax) scan = true;
                        Quad(i, size, fit);
                        if (!scan) union = Union(union, boxes[i]);
                    }
                    stats.calculatedVertices = moved.Count * 4;
                }
            }
            using (BoundsMarker.Auto())
            {
                if (scan)
                {
                    union = boxes[0];
                    for (int i = 1; i < active; i++) union = Union(union, boxes[i]);
                }
                bounds = new Bounds(union.center, union.size);
            }
        }

        protected override void Calculate(ref MeshDirtyFlags dirty, Sprite source, Vector4 uv)
        {
            if ((dirty & MeshDirtyFlags.Structure) != 0)
            {
                using (Build.Auto()) BuildOrder();
                dirty = MeshDirtyFlags.All;
            }
            if (active == 0) return;
            Rect current = rectTransform.rect;
            var matrix = rectTransform.localToWorldMatrix;
            Vector2 offset = default;
            if (canvas && canvas.renderMode == RenderMode.ScreenSpaceOverlay &&
                matrix.m00 == 1 && matrix.m11 == 1 && matrix.m01 == 0 && matrix.m10 == 0 &&
                matrix.m02 == 0 && matrix.m12 == 0 && matrix.m20 == 0 && matrix.m21 == 0)
                offset = new Vector2(matrix.m03, matrix.m13);
            if (!offset.Equals(overlayOrigin)) dirty |= MeshDirtyFlags.Position;
            overlayOrigin = offset;
            if (!current.Equals(root)) dirty |= MeshDirtyFlags.Position;
            root = current;
            bool all = (dirty & MeshDirtyFlags.Position) != 0;
            if (all || moved.Count > 0)
            {
                Recalculate(all, source);
                dirty |= MeshDirtyFlags.Position;
            }
            if ((dirty & MeshDirtyFlags.Color) != 0) painted.Clear();
            if ((dirty & MeshDirtyFlags.Color) != 0 || painted.Count > 0)
            using (Colors.Auto())
            {
                Color global = color;
                if (painted.Count == 0)
                {
                    for (int i = 0; i < active; i++) Tint(i, global * (Color)slots[drawSlots[i]].item.color);
                }
                else
                {
                    for (int i = painted.Next(0); i >= 0; i = painted.Next(i + 1))
                        Tint(i, global * (Color)slots[drawSlots[i]].item.color);
                }
                dirty |= MeshDirtyFlags.Color;
            }
            if ((dirty & MeshDirtyFlags.UV) != 0) UpdateUV(uv);
        }

        const MeshUpdateFlags Flags = MeshUpdateFlags.DontRecalculateBounds;

        int Write<T>(T[] data, int stream, DirtyRangeSet set, out int count) where T : struct
        {
            count = active * 4;
            if (set == null || set.Count == 0)
            {
                cached.SetVertexBufferData(data, 0, 0, count, stream, Flags);
                return 1;
            }
            int ranges;
            using (MergeRanges.Auto()) ranges = set.Merge(active, forceWholeStream);
            count = 0;
            for (int i = 0; i < ranges; i++)
            {
                int start = set.StartVertex(i), length = set.VertexCount(i);
                cached.SetVertexBufferData(data, start, start, length, stream, Flags);
                count += length;
            }
            return ranges;
        }

        protected override void Upload(MeshDirtyFlags dirty)
        {
            bool build = (dirty & MeshDirtyFlags.Structure) != 0;
            if (build)
            using (Build.Auto())
            {
                cached.Clear(false);
                cached.SetVertexBufferParams(active * 4, Layout);
                if (cached.vertexBufferCount != 3 || cached.GetVertexBufferStride(0) != 12 ||
                    cached.GetVertexBufferStride(1) != 4 || cached.GetVertexBufferStride(2) != 8)
                {
                    incompatible = true;
                    throw new NotSupportedException("Unexpected HUD vertex layout");
                }
                cached.SetIndexBufferParams(active * 6, IndexFormat.UInt16);
                cached.SetIndexBufferData(indices, 0, 0, active * 6, Flags);
            }
            if ((dirty & MeshDirtyFlags.Position) != 0)
            using (UploadPositions.Auto())
                stats.positionRanges = Write(vertices, 0, moved, out stats.positionVertices);
            if ((dirty & MeshDirtyFlags.Color) != 0)
            using (UploadColors.Auto())
                stats.colorRanges = Write(tints, 1, painted, out stats.colorVertices);
            if ((dirty & MeshDirtyFlags.UV) != 0)
                stats.uvRanges = Write(texcoords, 2, null, out stats.uvVertices);

            if ((dirty & MeshDirtyFlags.Position) != 0)
            {
                cached.subMeshCount = 1;
                cached.SetSubMesh(0, new SubMeshDescriptor(0, active * 6)
                {
                    bounds = bounds, vertexCount = active * 4
                }, Flags);
                cached.bounds = bounds;
            }
        }

        protected override void FinishUpdate()
        {
            moved.Clear();
            painted.Clear();
        }
    }
}
