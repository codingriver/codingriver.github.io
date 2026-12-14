using System;

namespace MultiImageExample.Optimized
{
    // Indices are compact draw indices, never public slot IDs.
    internal sealed class DirtyRangeSet
    {
        internal const int RangeLimit = 8;
        readonly int[] starts = new int[RangeLimit];
        readonly int[] lengths = new int[RangeLimit];
        uint[] words = Array.Empty<uint>();
        int first = int.MaxValue, last = -1;
        public int Count { get; private set; }

        public void Reserve(int items)
        {
            int n = (items + 31) >> 5;
            if (words.Length < n) Array.Resize(ref words, n);
        }

        public void Add(int i)
        {
            uint bit = 1u << (i & 31);
            if ((words[i >> 5] & bit) != 0) return;
            words[i >> 5] |= bit;
            first = Math.Min(first, i);
            last = Math.Max(last, i);
            Count++;
        }

        public void Clear()
        {
            if (last >= 0) Array.Clear(words, first >> 5, (last >> 5) - (first >> 5) + 1);
            first = int.MaxValue;
            last = -1;
            Count = 0;
        }

        public int Next(int from)
        {
            int i = Math.Max(first, from);
            while (i <= last)
            {
                uint bits = words[i >> 5] >> (i & 31);
                if (bits == 0) { i = (i | 31) + 1; continue; }
                while ((bits & 1) == 0) { bits >>= 1; i++; }
                return i;
            }
            return -1;
        }

        // Dense changes affect the upload strategy, not which quads we calculate.
        public int Merge(int total, bool forceStream)
        {
            if (Count == 0) return 0;
            if (!forceStream && Count * 2 < total)
            {
                int ranges = 0;
                for (int i = Next(0); i >= 0; i = Next(i + 1))
                {
                    if (ranges > 0 && starts[ranges - 1] + lengths[ranges - 1] == i)
                        lengths[ranges - 1]++;
                    else
                    {
                        if (ranges == RangeLimit) { ranges++; break; }
                        starts[ranges] = i;
                        lengths[ranges++] = 1;
                    }
                }
                if (ranges <= RangeLimit) return ranges;
            }
            starts[0] = 0;
            lengths[0] = total;
            return 1;
        }

        public int StartVertex(int range) => 4 * starts[range];
        public int VertexCount(int range) => 4 * lengths[range];
    }
}
