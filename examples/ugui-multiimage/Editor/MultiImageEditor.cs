using MultiImageExample.Optimized;
using UnityEditor;
using UnityEngine;
using CachedImage = MultiImageExample.Optimized.MultiImage;

namespace MultiImageExample.Tools
{
    [CustomEditor(typeof(CachedImage))]
    public sealed class MultiImageEditor : Editor
    {
        public override void OnInspectorGUI()
        {
            DrawDefaultInspector();
            var image = (CachedImage)target;
            if (GUILayout.Button("Refresh all")) image.RefreshAll();
            Show(image);
        }

        internal static void Show(MultiImageMesh image)
        {
            var s = image.Stats;
            EditorGUILayout.Space();
            EditorGUILayout.LabelField("Last geometry update", EditorStyles.boldLabel);
            EditorGUILayout.LabelField("Path", s.standardPath ? "Standard UGUI" : "Cached Mesh");
            EditorGUILayout.IntField("Active items", s.activeItems);
            EditorGUILayout.IntField("Vertices", s.activeItems * 4);
            EditorGUILayout.IntField("Indices", s.activeItems * 6);
            EditorGUILayout.IntField("Recalculated positions", s.calculatedVertices);
            EditorGUILayout.IntField("Position ranges", s.positionRanges);
            EditorGUILayout.IntField("Position vertices sent", s.positionVertices);
            EditorGUILayout.IntField("Color vertices sent", s.colorVertices);
            EditorGUILayout.IntField("UV vertices sent", s.uvVertices);
            EditorGUILayout.IntField("Full rebuilds", s.fullRebuilds);
            EditorGUILayout.IntField("Attribute updates", s.partialUpdates);
            if (image.type != UnityEngine.UI.Image.Type.Simple)
                EditorGUILayout.HelpBox("Only Simple sprites are supported.", MessageType.Warning);
        }
    }
}
