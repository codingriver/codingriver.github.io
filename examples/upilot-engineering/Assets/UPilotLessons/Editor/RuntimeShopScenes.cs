using System;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;
using UnityEngine.UIElements;

namespace UPilotLessons.Shop
{
    internal static class RuntimeShopScenes
    {
        private const string Root = "Assets/UPilotLessons";
        private const string Scenes = Root + "/DemoScenes";

        [MenuItem("UPilot Lessons/Create uGUI runtime scene")]
        private static void CreateUgui() => Create(false);
        [MenuItem("UPilot Lessons/Create UI Toolkit runtime scene")]
        private static void CreateToolkit() => Create(true);

        private static void Create(bool toolkit)
        {
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            string path = Scenes + (toolkit ? "/ShopToolkit.unity" : "/ShopUgui.unity");
            if (AssetDatabase.LoadAssetAtPath<SceneAsset>(path) != null)
            {
                EditorSceneManager.OpenScene(path);
                return;
            }

            if (!AssetDatabase.IsValidFolder(Scenes)) AssetDatabase.CreateFolder(Root, "DemoScenes");
            var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);

            if (toolkit)
            {
                string panelPath = Scenes + "/ShopPanel.asset";
                var panel = AssetDatabase.LoadAssetAtPath<PanelSettings>(panelPath);
                if (panel == null)
                {
                    panel = ScriptableObject.CreateInstance<PanelSettings>();
                    panel.themeStyleSheet = AssetDatabase.LoadAssetAtPath<ThemeStyleSheet>(Root + "/ShopTheme.tss");
                    panel.scaleMode = PanelScaleMode.ScaleWithScreenSize;
                    panel.referenceResolution = new Vector2Int(1024, 576);
                    AssetDatabase.CreateAsset(panel, panelPath);
                }
                var host = new GameObject("ShopUIDocument", typeof(UIDocument), typeof(RuntimeShop));
                host.GetComponent<UIDocument>().panelSettings = panel;
            }
            else
            {
                var host = new GameObject("ShopCanvas", typeof(RectTransform), typeof(Canvas),
                    typeof(CanvasScaler), typeof(GraphicRaycaster), typeof(RuntimeShop));
                host.GetComponent<Canvas>().renderMode = RenderMode.ScreenSpaceOverlay;
                var scaler = host.GetComponent<CanvasScaler>();
                scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
                scaler.referenceResolution = new Vector2(1024, 576);
                var events = new GameObject("EventSystem", typeof(EventSystem));
#if ENABLE_INPUT_SYSTEM
                var input = Type.GetType("UnityEngine.InputSystem.UI.InputSystemUIInputModule, Unity.InputSystem");
                if (input != null) events.AddComponent(input);
#elif ENABLE_LEGACY_INPUT_MANAGER
                events.AddComponent<StandaloneInputModule>();
#endif
            }

            EditorSceneManager.SaveScene(scene, path);
        }
    }
}
