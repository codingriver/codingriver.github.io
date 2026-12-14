using UnityEngine;
using UnityEngine.UI;

namespace MultiImageExample.Samples
{
    public abstract class ArrowScene : MonoBehaviour
    {
        public Sprite arrow;
        protected RectTransform root;
        Sprite owned;
        Texture2D texture;

        protected virtual void Awake()
        {
            if (arrow) return;
            texture = new Texture2D(64, 32, TextureFormat.RGBA32, false);
            for (int y = 0; y < 32; y++)
            for (int x = 0; x < 64; x++)
            {
                float dy = Mathf.Abs(y - 15.5f);
                texture.SetPixel(x, y, (x < 38 ? dy < 5 : dy < (64 - x) * .6f) ? Color.white : Color.clear);
            }
            texture.Apply();
            arrow = owned = Sprite.Create(texture, new Rect(0, 0, 64, 32), Vector2.one * .5f, 100, 0, SpriteMeshType.FullRect);
        }

        protected void CreateRoot()
        {
            if (root) { root.gameObject.SetActive(false); Destroy(root.gameObject); }
            var go = new GameObject("Arrows", typeof(Canvas), typeof(CanvasScaler));
            root = (RectTransform)go.transform;
            root.SetParent(transform, false);
            go.GetComponent<Canvas>().renderMode = RenderMode.ScreenSpaceOverlay;
            var scaler = go.GetComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1080, 1920);
            scaler.screenMatchMode = CanvasScaler.ScreenMatchMode.Expand;
        }

        protected T Graphic<T>(RectTransform target) where T : Image
        {
            var image = target.gameObject.AddComponent<T>();
            image.sprite = arrow;
            image.raycastTarget = false;
            return image;
        }

        protected RectTransform Target(int index, Vector2 pos, Vector2 size)
        {
            var r = (RectTransform)new GameObject("Arrow " + index, typeof(RectTransform)).transform;
            r.SetParent(root, false);
            r.sizeDelta = size;
            r.anchoredPosition = pos;
            return r;
        }

        protected virtual void OnDestroy()
        {
            if (root) Destroy(root.gameObject);
            if (owned) Destroy(owned);
            if (texture) Destroy(texture);
        }
    }
}
