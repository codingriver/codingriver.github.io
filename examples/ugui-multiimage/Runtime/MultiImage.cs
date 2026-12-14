using System;
using System.Collections.Generic;
using Unity.Profiling;
using UnityEngine;
using UnityEngine.UI;

namespace MultiImageExample.Optimized
{
    [AddComponentMenu("UI/Optimized Multi Image")]
    public sealed class MultiImage : MultiImageMesh
    {
        [Serializable]
        sealed class Target
        {
            public RectTransform rect;
            public Color tint = Color.white;
            [NonSerialized] public Rect bounds;
            [NonSerialized] public Matrix4x4 transform;
            [NonSerialized] public Vector2 pivot;
        }

        [SerializeField] List<Target> targets = new List<Target>();
        [SerializeField] bool autoTrack;
        readonly Dictionary<RectTransform, Target> lookup = new Dictionary<RectTransform, Target>();
        readonly List<Target> visible = new List<Target>();
        static readonly ProfilerMarker Track = new ProfilerMarker("MI.TrackTargets");
        static readonly ProfilerMarker Validate = new ProfilerMarker("MI.ValidateTargets");
        Matrix4x4 rootMatrix;
        VertexHelper helper;
        int[] largeIndices = Array.Empty<int>();
        bool indexed;

        public int TargetCount => targets.Count;
        public bool AutoTrack
        {
            get => autoTrack;
            set { autoTrack = value; if (value) Refresh(); }
        }

        protected override void OnEnable()
        {
            indexed = false;
            base.OnEnable();
        }

#if UNITY_EDITOR
        protected override void OnValidate()
        {
            indexed = false;
            base.OnValidate();
        }
#endif

        void Index()
        {
            if (indexed) return;
            lookup.Clear();
            foreach (var t in targets)
                if (t.rect && !lookup.ContainsKey(t.rect)) lookup.Add(t.rect, t);
            indexed = true;
        }

        public void SetTarget(RectTransform target, Color tint)
        {
            if (!target) return;
            Index();
            if (lookup.ContainsKey(target))
            {
                SetTargetColor(target, tint);
                RefreshPositions();
                return;
            }
            if (targets.Count >= MaxItems) throw new InvalidOperationException("Too many targets");
            var entry = new Target { rect = target, tint = tint };
            targets.Add(entry);
            lookup.Add(target, entry);
            RefreshAll();
        }

        public void SetTargetColor(RectTransform target, Color tint)
        {
            Index();
            if (!target || !lookup.TryGetValue(target, out var t) || t.tint.Equals(tint)) return;
            t.tint = tint;
            Mark(MeshDirtyFlags.Color);
        }

        public void RemoveTarget(RectTransform target)
        {
            int old = targets.Count;
            for (int i = old - 1; i >= 0; i--)
                if (!targets[i].rect || targets[i].rect == target) targets.RemoveAt(i);
            if (old == targets.Count) return;
            indexed = false;
            RefreshAll();
        }

        public void ClearTargets()
        {
            targets.Clear();
            lookup.Clear();
            visible.Clear();
            RefreshAll();
        }

        public void Refresh() => RefreshPositions();
        public void RefreshPositions() => Mark(MeshDirtyFlags.Position);

        void LateUpdate()
        {
            if (!autoTrack || !overrideSprite) return;
            using (Track.Auto())
            {
                if (!rootMatrix.Equals(rectTransform.worldToLocalMatrix)) { Refresh(); return; }
                int n = 0;
                foreach (var t in targets)
                {
                    var rt = t.rect;
                    if (!rt || !rt.gameObject.activeInHierarchy) continue;
                    Rect r = rt.rect;
                    if (r.width <= 0 || r.height <= 0) continue;
                    if (n >= visible.Count || visible[n++] != t || !r.Equals(t.bounds) ||
                        !t.transform.Equals(rt.localToWorldMatrix) ||
                        (preserveAspect && !t.pivot.Equals(rt.pivot)))
                    {
                        Refresh();
                        return;
                    }
                }
                if (n != visible.Count) Refresh();
            }
        }

        protected override void Calculate(ref MeshDirtyFlags dirty, Sprite source, Vector4 uv)
        {
            Index();
            int n = 0;
            using (Validate.Auto())
            {
                foreach (var t in targets)
                {
                    var rt = t.rect;
                    if (!rt || !rt.gameObject.activeInHierarchy) continue;
                    Rect r = rt.rect;
                    if (r.width <= 0 || r.height <= 0) continue;
                    if (n >= MaxItems) throw new InvalidOperationException("Too many visible targets");
                    if (n == visible.Count) { visible.Add(t); dirty = MeshDirtyFlags.All; }
                    else if (visible[n] != t) { visible[n] = t; dirty = MeshDirtyFlags.All; }
                    if (!r.Equals(t.bounds)) dirty |= MeshDirtyFlags.Position;
                    t.bounds = r;
                    n++;
                }
                if (n != visible.Count)
                {
                    visible.RemoveRange(n, visible.Count - n);
                    dirty = MeshDirtyFlags.All;
                }
                active = n;
                ReserveVertices(n);
            }
            if ((dirty & MeshDirtyFlags.Position) != 0)
            using (Positions.Auto())
            {
                rootMatrix = rectTransform.worldToLocalMatrix;
                bool fit = preserveAspect;
                var size = source.rect.size;
                for (int i = 0; i < n; i++)
                {
                    var t = visible[i];
                    var r = t.bounds;
                    if (fit) r = Fit(r, t.pivot = t.rect.pivot, size);
                    t.transform = t.rect.localToWorldMatrix;
                    var m = rootMatrix * t.transform;
                    int k = 4 * i;
                    vertices[k] = m.MultiplyPoint3x4(new Vector3(r.xMin, r.yMin));
                    vertices[k + 1] = m.MultiplyPoint3x4(new Vector3(r.xMin, r.yMax));
                    vertices[k + 2] = m.MultiplyPoint3x4(new Vector3(r.xMax, r.yMax));
                    vertices[k + 3] = m.MultiplyPoint3x4(new Vector3(r.xMax, r.yMin));
                }
                stats.calculatedVertices = n * 4;
            }
            if ((dirty & MeshDirtyFlags.Color) != 0)
            using (Colors.Auto())
            {
                Color global = color;
                for (int i = 0; i < n; i++) Tint(i, global * visible[i].tint);
            }
            if ((dirty & MeshDirtyFlags.UV) != 0) UpdateUV(uv);
        }

        protected override void Upload(MeshDirtyFlags dirty)
        {
            int n = active * 4;
            if ((dirty & MeshDirtyFlags.Structure) != 0)
            {
                using (Build.Auto())
                {
                    if (active <= HelperLimit)
                    {
                        if (helper == null) helper = new VertexHelper();
                        OnPopulateMesh(helper);
                        helper.FillMesh(cached);
                    }
                    else
                    {
                        if (largeIndices.Length < active * 6) Array.Resize(ref largeIndices, MaxItems * 6);
                        for (int i = 0; i < active; i++)
                        {
                            int k = i * 6, j = i * 4;
                            largeIndices[k] = largeIndices[k + 5] = j;
                            largeIndices[k + 1] = j + 1;
                            largeIndices[k + 2] = largeIndices[k + 3] = j + 2;
                            largeIndices[k + 4] = j + 3;
                        }
                        cached.Clear(false);
                        cached.SetVertices(vertices, 0, n);
                        cached.SetColors(tints, 0, n);
                        cached.SetUVs(0, texcoords, 0, n);
                        cached.SetTriangles(largeIndices, 0, active * 6, 0);
                    }
                    stats.positionRanges = stats.colorRanges = stats.uvRanges = 1;
                    stats.positionVertices = stats.colorVertices = stats.uvVertices = n;
                }
                return;
            }
            if ((dirty & MeshDirtyFlags.Position) != 0)
            {
                using (UploadPositions.Auto()) cached.SetVertices(vertices, 0, n);
                stats.positionRanges = 1;
                stats.positionVertices = n;
            }
            if ((dirty & MeshDirtyFlags.Color) != 0)
            {
                using (UploadColors.Auto()) cached.SetColors(tints, 0, n);
                stats.colorRanges = 1;
                stats.colorVertices = n;
            }
            if ((dirty & MeshDirtyFlags.UV) != 0)
            {
                cached.SetUVs(0, texcoords, 0, n);
                stats.uvRanges = 1;
                stats.uvVertices = n;
            }
        }

        protected override void OnDestroy()
        {
            helper?.Dispose();
            base.OnDestroy();
        }
    }
}
