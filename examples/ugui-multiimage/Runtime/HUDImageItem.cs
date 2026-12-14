using System;
using UnityEngine;

namespace MultiImageExample.Optimized
{
    [Serializable]
    public struct HUDImageItem
    {
        public Vector2 position, size, anchor, pivot;
        public float rotation;
        public Color32 color;
        public bool visible;

        public static HUDImageItem Create(Vector2 position, Vector2 size)
        {
            return new HUDImageItem
            {
                position = position, size = size, visible = true,
                anchor = Vector2.one * .5f, pivot = Vector2.one * .5f,
                color = Color.white
            };
        }

        internal bool Drawable => visible && size.x > 0 && size.y > 0;
    }
}
