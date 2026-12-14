using UnityEngine;
using UnityEngine.UI;
using Unity.Profiling;
using MultiImageExample.Optimized;
using OptimizedImage = MultiImageExample.Optimized.MultiImage;

namespace MultiImageExample.Samples
{
    public sealed class ArrowBenchmark : ArrowScene
    {
        public enum Drawing { Images, Tutorial, Cached, Whole, Adaptive, Auto }
        public enum Work { Still, One, Partial, All, Custom, Turn, Paint, Recycle }

        public Drawing drawing;
        public Work work = Work.All;
        [Range(1, 1000)] public int count = 200;
        public int changes = 20;
        public bool scattered;
        public int pose = -1;

        // Public readback for UPilot. Always verify the active run after a switch.
        public int revision, updates, observedFrame, builtRevision;
        public bool foreground;
        public string environment, workload;
        public int activeItems, calculated, written, ranges, colorWritten, rebuilds, submissions;
        public bool fallback;
        static readonly ProfilerMarker Move = new ProfilerMarker("Arrows.Move");
        OptimizedImage combined;
        TutorialImage tutorial;
        HUDMultiImage hud;
        RectTransform[] targets;
        Image[] images;
        HUDImageHandle[] handles;
        Vector2[] origin;
        Color32[] colors;
        int[] indices;
        Drawing current;
        Work motion;
        int n, changed, phase;
        bool random;
        int fixedPose;

        protected override void Awake()
        {
            base.Awake();
            environment = Screen.width + "x" + Screen.height + "|" +
                QualitySettings.names[QualitySettings.GetQualityLevel()] + "|" +
                QualitySettings.vSyncCount + "|" + Application.targetFrameRate + "|" +
                SystemInfo.processorType + "|" + SystemInfo.graphicsDeviceType + "|" + Application.unityVersion;
        }

        void Build()
        {
            CreateRoot();
            combined = null;
            tutorial = null;
            hud = null;
            n = Mathf.Clamp(count, 1, 1000);
            current = drawing;
            motion = work;
            changed = changes;
            random = scattered;
            fixedPose = pose;
            builtRevision = revision;
            workload = current + "/" + motion + "/" + n + "/" + changed + "/" + random;
            updates = phase = 0;
            if (current == Drawing.Tutorial) tutorial = Graphic<TutorialImage>(root);
            if (current == Drawing.Cached || current == Drawing.Auto)
            {
                combined = Graphic<OptimizedImage>(root);
                combined.AutoTrack = current == Drawing.Auto;
            }
            if (current == Drawing.Whole || current == Drawing.Adaptive)
            {
                hud = Graphic<HUDMultiImage>(root);
                hud.Reserve(n);
                hud.ForceWholeStream = current == Drawing.Whole;
            }
            targets = new RectTransform[n];
            handles = new HUDImageHandle[n];
            images = new Image[n];
            origin = new Vector2[n];
            colors = new Color32[n];
            indices = new int[n];
            int columns = n <= 200 ? 10 : Mathf.CeilToInt(Mathf.Sqrt(n / 2f));
            int rows = Mathf.CeilToInt(n / (float)columns);
            float scale = Mathf.Min(1, 10f / columns, 20f / rows);
            var size = new Vector2(72, 36) * scale;
            for (int i = 0; i < n; i++)
            {
                int row = i / columns, col = i % columns;
                indices[i] = i;
                origin[i] = new Vector2((col - (columns - 1) * .5f) * 104, ((rows - 1) * .5f - row) * 92) * scale;
                colors[i] = (row + col) % 2 == 0 ? new Color32(255,99,99,255) : new Color32(66,225,163,255);
                if (hud)
                {
                    var item = HUDImageItem.Create(origin[i], size);
                    item.color = colors[i];
                    handles[i] = hud.Add(item);
                }
                else
                {
                    var rt = targets[i] = Target(i, origin[i], size);
                    if (tutorial) tutorial.SetTarget(rt, colors[i]);
                    else if (combined) combined.SetTarget(rt, colors[i]);
                    else
                    {
                        images[i] = Graphic<Image>(rt);
                        images[i].color = colors[i];
                    }
                }
            }
            if (random)
            {
                var rng = new System.Random(1729);
                for (int i = n - 1; i > 0; i--)
                {
                    int j = rng.Next(i + 1);
                    int tmp = indices[j];
                    indices[j] = indices[i];
                    indices[i] = tmp;
                }
            }
        }

        void Update()
        {
            if (!root || drawing != current || work != motion || n != Mathf.Clamp(count, 1, 1000) ||
                changed != changes || scattered != random || fixedPose != pose || revision != builtRevision) Build();
            observedFrame = Time.frameCount;
            foreground = Application.isFocused;
            updates++;
            MeshUpdateStats stats = hud ? hud.Stats : combined ? combined.Stats : default;
            activeItems = stats.activeItems;
            calculated = stats.calculatedVertices;
            written = stats.positionVertices;
            colorWritten = stats.colorVertices;
            ranges = stats.positionRanges;
            fallback = stats.standardPath;
            rebuilds = stats.fullRebuilds;
            submissions = stats.partialUpdates;

            using (Move.Auto())
            {
                if (motion == Work.Still) return;
                int tick = fixedPose >= 0 ? fixedPose : phase++ % 120;
                float angle = tick * (Mathf.PI * 2 / 120);
                int total = motion == Work.One ? 1 : motion == Work.Partial ? Mathf.Min(n, 20) :
                    motion == Work.All || motion == Work.Turn ? n : Mathf.Clamp(changed, 0, n);
                for (int k = 0; k < total; k++)
                {
                    int i = indices[k];
                    if (motion == Work.Paint)
                    {
                        var c = colors[i];
                        c.b = (byte)(tick + 40);
                        if (hud) hud.SetColor(handles[i], c);
                        else if (combined) combined.SetTargetColor(targets[i], c);
                        else if (tutorial) tutorial.SetTarget(targets[i], c);
                        else images[i].color = c;
                    }
                    else if (motion == Work.Recycle)
                    {
                        if (hud)
                        {
                            hud.TryGet(handles[i], out var item);
                            hud.Remove(handles[i]);
                            handles[i] = hud.Add(item);
                        }
                        else if (combined)
                        {
                            combined.RemoveTarget(targets[i]);
                            combined.SetTarget(targets[i], colors[i]);
                        }
                        else if (tutorial)
                        {
                            tutorial.RemoveTarget(targets[i]);
                            tutorial.SetTarget(targets[i], colors[i]);
                        }
                        else targets[i].SetAsLastSibling();
                    }
                    else if (motion == Work.Turn)
                    {
                        float degrees = 3 * tick + i;
                        if (hud) hud.SetRotation(handles[i], degrees);
                        else targets[i].localRotation = Quaternion.Euler(0, 0, degrees);
                    }
                    else
                    {
                        var p = origin[i] + Vector2.up * (18 * Mathf.Sin(angle + i * .17f));
                        if (hud) hud.SetPosition(handles[i], p);
                        else targets[i].anchoredPosition = p;
                    }
                }
                if (motion == Work.Paint || motion == Work.Recycle || total == 0) return;
                if (combined && current != Drawing.Auto) combined.Refresh();
                if (tutorial) tutorial.Refresh();
            }
        }
    }
}
