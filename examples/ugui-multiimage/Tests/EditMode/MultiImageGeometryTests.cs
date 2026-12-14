using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;
using MultiImageExample.Optimized;
using CachedImage = MultiImageExample.Optimized.MultiImage;

namespace MultiImageExample.Tests
{
    public sealed class MultiImageGeometryTests
    {
        GameObject root;
        Texture2D texture;
        Sprite sprite;
        HUDMultiImage hud;

        [SetUp]
        public void SetUp()
        {
            root = new GameObject("MultiImage test", typeof(Canvas));
            var canvas = root.GetComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            canvas.additionalShaderChannels = AdditionalCanvasShaderChannels.None;
            texture = new Texture2D(64, 32);
            sprite = Sprite.Create(texture, new Rect(0, 0, 64, 32), Vector2.one * .5f);
            hud = Create<HUDMultiImage>();
        }

        [TearDown]
        public void TearDown()
        {
            Object.DestroyImmediate(root);
            Object.DestroyImmediate(sprite);
            Object.DestroyImmediate(texture);
        }

        RectTransform Child()
        {
            var rt = (RectTransform)new GameObject("Rect", typeof(RectTransform)).transform;
            rt.SetParent(root.transform, false);
            rt.sizeDelta = new Vector2(300, 150);
            return rt;
        }

        T Create<T>() where T : Image
        {
            var a = Child().gameObject.AddComponent<T>();
            a.sprite = sprite;
            return a;
        }

        static Mesh Read(Image image)
        {
            Canvas.ForceUpdateCanvases();
            return image.canvasRenderer.GetMesh();
        }

        static int VertexCount(Image image)
        {
            Mesh mesh = Read(image);
            return mesh ? mesh.vertexCount : 0;
        }

        static HUDImageItem Item(int i = 0) =>
            HUDImageItem.Create(new Vector2(i * 4, 0), new Vector2(8, 4));

        [Test]
        public void RemovedAndForeignHandlesCannotWrite()
        {
            var h = hud.Add(Item());
            Assert.IsFalse(Create<HUDMultiImage>().Remove(h));
            Assert.IsTrue(hud.Remove(h));
            var next = hud.Add(Item());
            Assert.AreEqual(h.Index, next.Index);
            Assert.IsFalse(hud.SetColor(h, Color.red));
            Assert.IsFalse(hud.Remove(default));
            hud.Clear();
            hud.Add(Item());
            Assert.IsFalse(hud.SetVisible(next, false));
            Assert.Throws<System.ArgumentOutOfRangeException>(() => hud.Reserve(16384));
        }

        [TestCase(0)]
        [TestCase(1)]
        [TestCase(2)]
        [TestCase(200)]
        public void InitialMeshHasCorrectTopology(int count)
        {
            for (int i = 0; i < count; i++) hud.Add(Item(i));
            Assert.AreEqual(4 * count, VertexCount(hud));
            if (count == 0) return;
            var mesh = Read(hud);
            Assert.AreEqual(6 * count, mesh.triangles.Length);
            Assert.AreEqual(count * 4, mesh.uv.Length);
            Assert.AreEqual(count * 4, mesh.colors32.Length);
            Assert.IsFalse(hud.Stats.standardPath);
        }

        [Test]
        public void TopRightAnchorWithOffsetPivotAndRotation()
        {
            var h = hud.Add(Item());
            hud.SetAnchor(h, Vector2.one);
            hud.SetPivot(h, Vector2.zero);
            hud.SetPosition(h, new Vector2(-20, -10));
            hud.SetRotation(h, 90);
            var v = Read(hud).vertices;
            Assert.Less(Vector3.Distance(v[0], new Vector3(130, 65)), .001f);
            Assert.Less(Vector3.Distance(v[2], new Vector3(126, 73)), .001f);
            hud.rectTransform.sizeDelta *= 2;
            Assert.Less(Vector3.Distance(Read(hud).vertices[0], new Vector3(280, 140)), .001f);
        }

        [Test]
        public void PartialUploadLeavesOtherVerticesAndColorsIntact()
        {
            var handles = new HUDImageHandle[200];
            for (int i = 0; i < 200; i++) handles[i] = hud.Add(Item(i));
            var original = Read(hud).vertices;
            foreach (int i in new[] { 10, 11, 12, 30 })
                hud.SetPosition(handles[i], Vector2.up * 30);
            hud.SetColor(handles[70], Color.red);
            var mesh = Read(hud);
            Assert.AreEqual(16, hud.Stats.calculatedVertices);
            Assert.AreEqual(16, hud.Stats.positionVertices);
            Assert.AreEqual(2, hud.Stats.positionRanges);
            Assert.AreEqual(4, hud.Stats.colorVertices);
            var v = mesh.vertices;
            var c = mesh.colors32;
            for (int i = 0; i < v.Length; i++)
            {
                int q = i / 4;
                if (q < 10 || (q > 12 && q != 30)) Assert.AreEqual(original[i], v[i]);
                else Assert.AreEqual(original[i].y + 30, v[i].y, .001f);
                Assert.AreEqual((Color32)(q == 70 ? Color.red : Color.white), c[i]);
            }
        }

        [Test]
        public void DenseAndScatteredChangesChooseWholeStream()
        {
            var handles = new HUDImageHandle[40];
            for (int i = 0; i < handles.Length; i++) handles[i] = hud.Add(Item(i));
            Read(hud);
            for (int i = 0; i < 9; i++) hud.SetRotation(handles[i * 2], 90);
            Read(hud);
            Assert.AreEqual(36, hud.Stats.calculatedVertices);
            Assert.AreEqual(160, hud.Stats.positionVertices);
            for (int i = 0; i < 20; i++) hud.SetRotation(handles[i], 33);
            Read(hud);
            Assert.AreEqual(80, hud.Stats.calculatedVertices);
            Assert.AreEqual(160, hud.Stats.positionVertices);
        }

        [Test]
        public void VisibilityAndReuseKeepDrawOrder()
        {
            var a = hud.Add(Item(1));
            var b = hud.Add(Item(2));
            var c = hud.Add(Item(3));
            Assert.AreEqual(12, VertexCount(hud));
            hud.SetVisible(b, false);
            Assert.AreEqual(8, VertexCount(hud));
            hud.SetVisible(b, true);
            hud.Remove(a);
            hud.Add(Item(4));
            var v = Read(hud).vertices;
            Assert.AreEqual(4, v[0].x);
            Assert.AreEqual(8, v[4].x);
            Assert.AreEqual(12, v[8].x);
            hud.SetSize(c, Vector2.zero);
            Assert.AreEqual(8, VertexCount(hud));
            hud.Clear();
            Assert.AreEqual(0, VertexCount(hud));
        }

        [Test]
        public void ColorSpriteAndBoundsAreInvalidated()
        {
            var h = hud.Add(Item());
            hud.Add(Item(1));
            Read(hud);
            hud.SetPosition(h, new Vector2(-500, 0));
            Assert.AreEqual(-504, Read(hud).bounds.min.x, .001);
            hud.SetPosition(h, Vector2.zero);
            hud.color = Color.red;
            var mesh = Read(hud);
            Assert.AreEqual(-4, mesh.bounds.min.x, .001);
            foreach (var c in mesh.colors32) Assert.AreEqual((Color32)Color.red, c);
            var smaller = Sprite.Create(texture, new Rect(0, 0, 32, 32), Vector2.zero);
            try
            {
                hud.sprite = smaller;
                Assert.AreEqual(.5f, Read(hud).uv[2].x, .001);
                hud.sprite = null;
                Assert.AreEqual(0, VertexCount(hud));
                hud.sprite = sprite;
                Assert.AreEqual(8, VertexCount(hud));
            }
            finally { Object.DestroyImmediate(smaller); }
        }

        [Test]
        public void CachedTargetsFitAndUseWorldCorners()
        {
            var g = Create<CachedImage>();
            var parent = Child();
            parent.localScale = new Vector3(2, .75f, 1);
            parent.localRotation = Quaternion.Euler(0, 0, 37);
            var a = Child();
            a.SetParent(parent, false);
            g.SetTarget(a, Color.red);
            g.SetTarget(a, Color.green);
            var mesh = Read(g);
            Assert.AreEqual(4, mesh.vertexCount);
            Assert.AreEqual((Color32)Color.green, mesh.colors32[0]);
            var corners = new Vector3[4];
            a.GetWorldCorners(corners);
            var v = mesh.vertices;
            for (int i = 0; i < 4; i++)
                Assert.Less(Vector3.Distance(corners[i], g.transform.TransformPoint(v[i])), .001f);
            a.SetParent(root.transform, false);
            a.sizeDelta = new Vector2(60, 60);
            a.pivot = new Vector2(.5f, 0);
            g.preserveAspect = true;
            g.Refresh();
            Assert.AreEqual(30, Read(g).vertices[2].y, .001);
            a.gameObject.SetActive(false);
            g.Refresh();
            Assert.AreEqual(0, VertexCount(g));
            a.gameObject.SetActive(true);
            g.Refresh();
            Assert.AreEqual(4, VertexCount(g));
            Object.DestroyImmediate(a.gameObject);
            g.Refresh();
            Assert.AreEqual(0, VertexCount(g));
        }

        [Test]
        public void MeshEffectUsesStandardPath()
        {
            hud.Add(Item());
            hud.gameObject.AddComponent<Shadow>();
            hud.RefreshAll();
            Assert.Greater(VertexCount(hud), 4);
            Assert.IsTrue(hud.Stats.standardPath);
        }
    }
}
