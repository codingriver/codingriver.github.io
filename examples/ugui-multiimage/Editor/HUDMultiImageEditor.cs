using MultiImageExample.Optimized;
using UnityEditor;

namespace MultiImageExample.Tools
{
    [CustomEditor(typeof(HUDMultiImage))]
    public sealed class HUDMultiImageEditor : Editor
    {
        public override void OnInspectorGUI()
        {
            DrawDefaultInspector();
            var hud = (HUDMultiImage)target;
            EditorGUILayout.IntField("Registered items", hud.Count);
            MultiImageEditor.Show(hud);
        }
    }
}
