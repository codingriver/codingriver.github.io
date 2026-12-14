using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;
using UnityEngine.UI;
using MultiImageExample.Optimized;
using CachedImage = MultiImageExample.Optimized.MultiImage;

namespace MultiImageExample.Tests
{
    public sealed class MultiImageLifecycleTests
    {
        GameObject root;
        Texture2D tex;
        Sprite sprite;
        RectTransform Child()
        {
            var rt = (RectTransform)new GameObject("Item", typeof(RectTransform)).transform;
            rt.SetParent(root.transform, false);
            rt.sizeDelta = new Vector2(100, 50);
            return rt;
        }

        [SetUp]
        public void Create()
        {
            root = new GameObject("Test", typeof(Canvas));
            root.GetComponent<Canvas>().renderMode = RenderMode.ScreenSpaceOverlay;
            tex = new Texture2D(32, 16);
            sprite = Sprite.Create(tex, new Rect(0, 0, 32, 16), Vector2.one * .5f);
        }

        [UnityTearDown]
        public IEnumerator Cleanup()
        {
            Object.Destroy(root);
            Object.Destroy(sprite);
            Object.Destroy(tex);
            yield return null;
        }

        [UnityTest]
        public IEnumerator AutomaticTrackingStopsWhenIdleAndRecoversAfterDisable()
        {
            var g = Child().gameObject.AddComponent<CachedImage>();
            g.sprite = sprite;
            var target = Child();
            g.SetTarget(target, Color.white);
            g.AutoTrack = true;
            yield return null;
            yield return null;
            var stats = g.Stats;
            yield return null;
            Assert.AreEqual(stats.fullRebuilds, g.Stats.fullRebuilds);
            Assert.AreEqual(stats.partialUpdates, g.Stats.partialUpdates);
            target.anchoredPosition = new Vector2(40, 20);
            yield return null;
            Assert.AreEqual(-10, g.canvasRenderer.GetMesh().vertices[0].x, .001f);
            target.gameObject.SetActive(false);
            yield return null;
            Assert.AreEqual(0, g.Stats.activeItems);
            g.enabled = false;
            target.gameObject.SetActive(true);
            g.enabled = true;
            yield return null;
            Assert.AreEqual(1, g.Stats.activeItems);
        }

        [UnityTest]
        public IEnumerator PooledItemsAndEqualValuesDoNotCauseExtraUpdates()
        {
            var g = Child().gameObject.AddComponent<HUDMultiImage>();
            g.sprite = sprite;
            var item = HUDImageItem.Create(Vector2.zero, new Vector2(12, 6));
            var h = g.Add(item);
            yield return null;
            yield return null;
            var before = g.Stats;
            for (int i = 0; i < 3; i++)
            {
                g.SetItem(h, item);
                g.SetPosition(h, Vector2.zero);
                yield return null;
            }
            Assert.AreEqual(before.fullRebuilds, g.Stats.fullRebuilds);
            Assert.AreEqual(before.partialUpdates, g.Stats.partialUpdates);
            g.enabled = false;
            g.Clear();
            g.Add(item);
            g.enabled = true;
            yield return null;
            Assert.IsFalse(g.Remove(h));
            Assert.AreEqual(4, g.canvasRenderer.GetMesh().vertexCount);
        }

        [UnityTest]
        public IEnumerator ParentMaskAndCanvasGroupKeepChildGeometry()
        {
            var mask = Child();
            mask.gameObject.AddComponent<RectMask2D>();
            var group = mask.gameObject.AddComponent<CanvasGroup>();
            group.alpha = .5f;
            var child = Child();
            child.SetParent(mask, false);
            var g = child.gameObject.AddComponent<HUDMultiImage>();
            g.sprite = sprite;
            g.Add(HUDImageItem.Create(Vector2.zero, new Vector2(80, 40)));
            yield return null;
            yield return null;
            Assert.AreEqual(4, g.canvasRenderer.GetMesh().vertexCount);
            Assert.IsFalse(g.canvasRenderer.cull);
            Object.Destroy(mask.GetComponent<RectMask2D>());
            yield return null;
            mask.gameObject.AddComponent<Image>().sprite = sprite;
            mask.gameObject.AddComponent<Mask>();
            yield return null;
            Assert.AreEqual(4, g.canvasRenderer.GetMesh().vertexCount);
        }
    }
}
