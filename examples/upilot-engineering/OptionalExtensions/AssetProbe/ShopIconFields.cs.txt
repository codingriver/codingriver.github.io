using System;
using System.Collections.Generic;
using Codingriver.AssetProbe.Editor;
using UnityEditor;
using UnityEngine;
using UnityEngine.UI;

namespace UPilotLessons.Shop
{
    [InitializeOnLoad]
    public sealed class ShopIconFields : IAssetReferenceFieldProvider
    {
        static ShopIconFields() => AssetReferenceFieldProviders.Register(new ShopIconFields());
        public string Id => "example.shop.icon";
        public bool Available => true;
        public string UnavailableReason => "";
        public bool Accepts(UnityEngine.Object asset) => asset is Sprite;

        public IEnumerable<string> Properties(Component component)
        {
            if (component is Image && component.gameObject.name.StartsWith("ShopIcon", StringComparison.Ordinal))
                yield return "m_Sprite";
        }
    }
}
