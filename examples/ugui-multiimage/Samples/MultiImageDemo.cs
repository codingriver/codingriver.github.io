using UnityEngine;
using OptimizedImage = MultiImageExample.Optimized.MultiImage;

namespace MultiImageExample.Samples
{
    public sealed class MultiImageDemo : ArrowScene
    {
        public bool autoTrack = true, preserve = true, visible = true, registered = true;
        public bool animate = true;
        public Color tint = Color.green;
        public Vector2 size = new Vector2(180, 180);
        public Vector2 pivot = Vector2.one * .5f;
        public float angle;
        OptimizedImage image;
        RectTransform left, right;
        bool added;

        void Start()
        {
            CreateRoot();
            image = Graphic<OptimizedImage>(root);
            left = Target(0, new Vector2(-200, 0), new Vector2(240, 120));
            right = Target(1, new Vector2(200, 0), size);
            image.SetTarget(left, Color.red);
        }

        void Update()
        {
            if (image.AutoTrack != autoTrack) image.AutoTrack = autoTrack;
            image.preserveAspect = preserve;
            if (added != registered)
            {
                if (registered) image.SetTarget(right, tint);
                else image.RemoveTarget(right);
                added = registered;
            }
            bool changed = visible != right.gameObject.activeSelf || right.sizeDelta != size ||
                right.pivot != pivot || right.localRotation != Quaternion.Euler(0, 0, angle);
            if (visible != right.gameObject.activeSelf) right.gameObject.SetActive(visible);
            if (added) image.SetTargetColor(right, tint);
            if (right.sizeDelta != size) right.sizeDelta = size;
            if (right.pivot != pivot) right.pivot = pivot;
            if (changed) right.localRotation = Quaternion.Euler(0, 0, angle);
            if (animate) left.anchoredPosition = new Vector2(-200, 100 * Mathf.Sin(Time.time));
            if (!autoTrack && (animate || changed)) image.Refresh();
        }
    }
}
