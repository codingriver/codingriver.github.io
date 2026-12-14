namespace MultiImageExample.Optimized
{
    // A handle is local to a component and to a single slot lifetime.
    public readonly struct HUDImageHandle
    {
        internal readonly HUDMultiImage Owner;
        public readonly int Index;
        public readonly uint Generation;

        internal HUDImageHandle(HUDMultiImage owner, int index, uint generation)
        {
            Owner = owner;
            Index = index;
            Generation = generation;
        }
    }
}
