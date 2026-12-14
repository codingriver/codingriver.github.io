using System;
using System.Collections.Generic;
using Unity.Profiling;
using UnityEngine;
using UnityEngine.Sprites;
using UnityEngine.UI;

namespace MultiImageExample.Optimized
{
    [Flags]
    public enum MeshDirtyFlags
    {
        None = 0, Structure = 1, Position = 2, Color = 4, UV = 8, All = 15
    }

    [Serializable]
    public struct MeshUpdateStats
    {
        public int activeItems, fullRebuilds, partialUpdates;
        public int calculatedVertices, positionRanges, colorRanges, uvRanges;
        public int positionVertices, colorVertices, uvVertices;
        public bool standardPath;
        public int AttributeBytes => positionVertices * 12 + colorVertices * 4 + uvVertices * 8;
    }

    // Common scheduling and fallback. The cached Mesh is never Graphic.workerMesh.
    public abstract class MultiImageMesh : Image
    {
        public const int MaxItems = 16383;
        // VertexHelper.FillMesh requires fewer than 65,000 vertices.
        protected const int HelperLimit = 16249;
        protected static readonly ProfilerMarker Build = new ProfilerMarker("MI.BuildStructure");
        protected static readonly ProfilerMarker Positions = new ProfilerMarker("MI.UpdatePositions");
        protected static readonly ProfilerMarker Colors = new ProfilerMarker("MI.UpdateColors");
        protected static readonly ProfilerMarker UVs = new ProfilerMarker("MI.UpdateUV");
        protected static readonly ProfilerMarker UploadPositions = new ProfilerMarker("MI.UploadPositions");
        protected static readonly ProfilerMarker UploadColors = new ProfilerMarker("MI.UploadColors");
        static readonly ProfilerMarker Geometry = new ProfilerMarker("MI.UpdateGeometry");
        static readonly ProfilerMarker Submit = new ProfilerMarker("MI.SetMesh");

        [SerializeField] bool forceStandardPath;
        readonly List<IMeshModifier> modifiers = new List<IMeshModifier>(4);
        MeshDirtyFlags pending = MeshDirtyFlags.All;
        bool queued, externalDirty;
        Sprite lastSprite;
        Color lastColor;
        Vector4 lastUV;
        bool lastAspect;
        protected Mesh cached;
        protected int active;
        protected Vector3[] vertices = Array.Empty<Vector3>();
        protected Vector2[] texcoords = Array.Empty<Vector2>();
        protected Color32[] tints = Array.Empty<Color32>();
        protected MeshUpdateStats stats;
        public MeshUpdateStats Stats => stats;
        public bool ForceStandardPath
        {
            get => forceStandardPath;
            set { if (value != forceStandardPath) { forceStandardPath = value; RefreshAll(); } }
        }

        public void RefreshAll() => Mark(MeshDirtyFlags.All);

        protected void Mark(MeshDirtyFlags flags)
        {
            pending |= flags;
            if (queued || !isActiveAndEnabled) return;
            queued = true;
            base.SetVerticesDirty();
        }

        public override void SetVerticesDirty()
        {
            externalDirty = true;
            base.SetVerticesDirty();
        }

        protected override void OnEnable()
        {
            pending = MeshDirtyFlags.All;
            queued = false;
            base.OnEnable();
        }

        protected override void OnDisable()
        {
            queued = false;
            pending = MeshDirtyFlags.All;
            base.OnDisable();
        }

        protected override void OnDestroy()
        {
            if (cached)
            {
                if (Application.isPlaying) Destroy(cached);
                else DestroyImmediate(cached);
            }
            base.OnDestroy();
        }

#if UNITY_EDITOR
        protected override void OnValidate()
        {
            pending = MeshDirtyFlags.All;
            base.OnValidate();
        }
#endif

        protected virtual bool StandardOnly => false;
        protected virtual bool CanFallback(Exception error) => false;
        protected abstract void Calculate(ref MeshDirtyFlags dirty, Sprite source, Vector4 uv);
        protected abstract void Upload(MeshDirtyFlags dirty);
        protected virtual void FinishUpdate() { }

        protected void ReserveVertices(int n)
        {
            if (n < 0 || n > MaxItems) throw new ArgumentOutOfRangeException(nameof(n));
            if (vertices.Length >= n * 4) return;
            int capacity = Math.Min(MaxItems, Mathf.NextPowerOfTwo(n)) * 4;
            Array.Resize(ref vertices, capacity);
            Array.Resize(ref texcoords, capacity);
            Array.Resize(ref tints, capacity);
        }

        protected static Rect Fit(Rect rect, Vector2 pivot, Vector2 spriteSize)
        {
            float scale = Mathf.Min(rect.width / spriteSize.x, rect.height / spriteSize.y);
            Vector2 size = spriteSize * scale;
            rect.position += Vector2.Scale(rect.size - size, pivot);
            rect.size = size;
            return rect;
        }

        protected void UpdateUV(Vector4 uv)
        {
            using (UVs.Auto())
            for (int i = 0; i < active * 4; i += 4)
            {
                texcoords[i] = new Vector2(uv.x, uv.y);
                texcoords[i + 1] = new Vector2(uv.x, uv.w);
                texcoords[i + 2] = new Vector2(uv.z, uv.w);
                texcoords[i + 3] = new Vector2(uv.z, uv.y);
            }
        }

        protected void Tint(int index, Color32 value)
        {
            int i = index * 4;
            tints[i] = tints[i + 1] = tints[i + 2] = tints[i + 3] = value;
        }

        void ClearGeometry()
        {
            if (cached)
            {
                cached.Clear(false);
                canvasRenderer.SetMesh(cached);
            }
            else
            {
                canvasRenderer.Clear();
                // Clear also drops the material. Restore it before the next submission.
                UpdateMaterial();
            }
            pending = MeshDirtyFlags.All;
        }

        protected override void UpdateGeometry()
        {
            using (Geometry.Auto())
            {
                var dirty = pending;
                pending = MeshDirtyFlags.None;
                queued = false;
                var source = overrideSprite;
                Color current = color;
                var uv = source ? DataUtility.GetOuterUV(source) : Vector4.zero;
                if (lastSprite != source || !uv.Equals(lastUV))
                    dirty |= MeshDirtyFlags.UV | MeshDirtyFlags.Position;
                if (lastColor != current) dirty |= MeshDirtyFlags.Color;
                if (lastAspect != preserveAspect) dirty |= MeshDirtyFlags.Position;
                if (externalDirty && current == lastColor && source == lastSprite &&
                    uv.Equals(lastUV) && lastAspect == preserveAspect)
                    dirty = MeshDirtyFlags.All;
                lastColor = current;
                lastSprite = source;
                lastAspect = preserveAspect;
                lastUV = uv;
                externalDirty = false;

                stats = new MeshUpdateStats
                {
                    fullRebuilds = stats.fullRebuilds,
                    partialUpdates = stats.partialUpdates
                };
                if (!source || rectTransform.rect.width < 0 || rectTransform.rect.height < 0)
                {
                    active = 0;
                    ClearGeometry();
                    FinishUpdate();
                    return;
                }

                GetComponents(modifiers);
                bool standard = forceStandardPath || StandardOnly || modifiers.Count != 0;
                modifiers.Clear();
                stats.standardPath = standard;
                if (!cached || active == 0 || standard) dirty = MeshDirtyFlags.All;
                Calculate(ref dirty, source, uv);
                stats.activeItems = active;

                if (standard && active > HelperLimit)
                {
                    ClearGeometry();
                    FinishUpdate();
                    throw new InvalidOperationException("Standard UGUI supports up to 16249 quads. Split this group.");
                }
                if (standard)
                {
                    base.UpdateGeometry();
                    pending = MeshDirtyFlags.All;
                    stats.fullRebuilds++;
                }
                else if (active == 0)
                {
                    ClearGeometry();
                }
                else if (dirty != MeshDirtyFlags.None)
                {
                    if (!cached)
                    {
                        cached = new Mesh { name = "MultiImage (owned)", hideFlags = HideFlags.HideAndDontSave };
                        cached.MarkDynamic();
                    }
                    try { Upload(dirty); }
                    catch (Exception error) when (active <= HelperLimit && CanFallback(error))
                    {
                        Debug.LogWarning(error.Message + ". Using standard UGUI geometry.", this);
                        base.UpdateGeometry();
                        pending = MeshDirtyFlags.All;
                        stats.standardPath = true;
                        stats.fullRebuilds++;
                        FinishUpdate();
                        return;
                    }
                    using (Submit.Auto()) canvasRenderer.SetMesh(cached);
                    if ((dirty & MeshDirtyFlags.Structure) != 0) stats.fullRebuilds++;
                    else stats.partialUpdates++;
                }
                FinishUpdate();
            }
        }

        protected override void OnPopulateMesh(VertexHelper vh)
        {
            vh.Clear();
            for (int i = 0; i < active * 4; i += 4)
            {
                for (int j = i; j < i + 4; j++) vh.AddVert(vertices[j], tints[j], texcoords[j]);
                vh.AddTriangle(i, i + 1, i + 2);
                vh.AddTriangle(i + 2, i + 3, i);
            }
        }
    }
}
