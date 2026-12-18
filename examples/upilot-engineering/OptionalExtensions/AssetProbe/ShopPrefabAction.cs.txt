using System;
using System.Collections;
using System.IO;
using System.Linq;
using Codingriver.AssetProbe.Editor;
using UnityEditor;
using UnityEngine;

namespace UPilotLessons.Shop
{
    public sealed class ShopPrefabParameters
    {
        public string path;
    }

    [InitializeOnLoad]
    public sealed class ShopPrefabAction : AssetProjectAction<ShopPrefabParameters>
    {
        static ShopPrefabAction() => AssetProjectActions.Register(new ShopPrefabAction());

        public override AssetProjectActionInfo Describe() => new AssetProjectActionInfo
        {
            id = "example.shop.verify-prefab", version = "1", label = "Verify a shop Prefab",
            parameterSchema = AssetExecutionJson.Schema<ShopPrefabParameters>(),
            inputScope = "One explicit project Assets Prefab path",
            outputScope = "Verification result for that path",
            cancellation = "Stop at the original operation boundary",
            effects = "Read the importer's asset type and GUID",
            knownIndirectEffects = "None",
            outputs = "Success confirms one readable Prefab asset",
            modes = new[] { "EditMode" },
            executionTimeoutSeconds = 20,
            supportsPreview = false
        };

        protected override void Validate(ShopPrefabParameters args)
        {
            if (string.IsNullOrEmpty(args.path) || !args.path.StartsWith("Assets/", StringComparison.Ordinal)
                || args.path.Contains("\\") || Array.Exists(args.path.Split('/'), part => part == ".." || part == ".")
                || Path.GetExtension(args.path) != ".prefab")
                throw new ArgumentException("Pass one project-relative Assets/*.prefab path.");
        }

        protected override IEnumerator Preview(AssetOperationContext context, ShopPrefabParameters args)
        {
            yield break;
        }

        protected override IEnumerator Execute(AssetOperationContext context, ShopPrefabParameters args)
        {
            context.Boundary();
            string guid = Check(args);
            context.AddItem(new AssetOperationItem
            {
                itemId = guid, assetPath = args.path, kind = "lesson-prefab", status = "verified", objectId = guid
            });
            yield break;
        }

        protected override IEnumerator Verify(AssetOperationContext context, ShopPrefabParameters args)
        {
            context.Boundary();
            string guid = Check(args);
            if (!context.Items.Any(row => row.assetPath == args.path && row.objectId == guid && row.status == "verified"))
                throw new InvalidOperationException("Execution did not record the current Prefab identity.");
            yield break;
        }

        private static string Check(ShopPrefabParameters args)
        {
            string guid = AssetDatabase.AssetPathToGUID(args.path);
            if (string.IsNullOrEmpty(guid) || AssetDatabase.GetMainAssetTypeAtPath(args.path) != typeof(GameObject))
                throw new InvalidOperationException("Prefab identity could not be verified.");
            return guid;
        }
    }
}
