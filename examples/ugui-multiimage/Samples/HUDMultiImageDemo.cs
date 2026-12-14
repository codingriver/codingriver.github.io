using UnityEngine;
using MultiImageExample.Optimized;

namespace MultiImageExample.Samples
{
    public sealed class HUDMultiImageDemo : ArrowScene
    {
        public enum Motion { Still, One, All, PointAt }
        public Motion motion = Motion.PointAt;
        [Range(0, 200)] public int count = 200;
        public Vector2 focus;
        public Color tint = Color.cyan;
        public float rotation;
        public Vector2 pivot = Vector2.one * .5f;
        readonly HUDImageHandle[] handles = new HUDImageHandle[200];
        readonly Vector2[] origins = new Vector2[200];
        HUDMultiImage hud;
        int live;

        void Start()
        {
            CreateRoot();
            hud = Graphic<HUDMultiImage>(root);
            hud.Reserve(204);
            for (int i = 0; i < 4; i++)
            {
                var corner = HUDImageItem.Create(Vector2.zero, new Vector2(52, 26));
                corner.anchor = corner.pivot = new Vector2(i % 2, i / 2);
                corner.color = Color.yellow;
                hud.Add(corner);
            }
        }

        void Update()
        {
            int n = Mathf.Clamp(count, 0, handles.Length);
            while (live > n) hud.Remove(handles[--live]);
            while (live < n)
            {
                int i = live++;
                origins[i] = new Vector2((i % 10 - 4.5f) * 92, (9.5f - i / 10) * 86);
                handles[i] = hud.Add(HUDImageItem.Create(origins[i], new Vector2(56, 28)));
            }
            for (int i = 0; i < n; i++)
            {
                hud.TryGet(handles[i], out var item);
                item.position = origins[i];
                if (motion == Motion.All || (motion == Motion.One && i == 0))
                    item.position.y += 18 * Mathf.Sin(Time.time * 2 + i * .17f);
                Vector2 d = focus - item.position;
                item.rotation = motion == Motion.PointAt ? Mathf.Atan2(d.y, d.x) * Mathf.Rad2Deg : rotation;
                item.color = tint;
                item.pivot = pivot;
                hud.SetItem(handles[i], item);
            }
        }
    }
}
