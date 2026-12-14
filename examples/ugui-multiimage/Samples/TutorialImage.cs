using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Sprites;
using UnityEngine.UI;

namespace MultiImageExample.Samples
{
    [RequireComponent(typeof(CanvasRenderer))]
    public sealed class TutorialImage : Image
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
