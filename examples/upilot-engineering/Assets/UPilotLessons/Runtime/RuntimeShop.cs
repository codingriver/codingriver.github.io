using UnityEngine;
using UnityEngine.UI;
using UITK = UnityEngine.UIElements;

namespace UPilotLessons.Shop
{
    public sealed class RuntimeShop : MonoBehaviour
    {
        private readonly ShopLedger ledger = new ShopLedger();
        private static readonly Color Background = new Color32(21, 29, 42, 255);
        private static readonly Color Accent = new Color32(51, 77, 117, 255);

        private void Start()
        {
            if (TryGetComponent<UITK.UIDocument>(out var doc)) BuildToolkit(doc.rootVisualElement);
            else BuildUgui((RectTransform)transform);
        }

        private string Balance => $"Stock {ledger.Stock} · Coins {ledger.Coins} · Receipts {ledger.Count}";

        private void BuildToolkit(UITK.VisualElement root)
        {
            root.style.paddingTop = 24;
            root.style.paddingLeft = 30;
            root.style.paddingRight = 30;
            root.style.paddingBottom = 20;
            root.style.backgroundColor = Background;
            root.style.color = Color.white;
            var title = new UITK.Label("Merchant Desk · runtime");
            title.style.fontSize = 28;
            root.Add(title);
            var balance = new UITK.Label(Balance) { name = "receipt" };
            balance.style.fontSize = 20;
            balance.style.marginBottom = 12;
            root.Add(balance);
            var list = new UITK.ScrollView { name = "ShopList" };
            list.style.flexGrow = 1;
            root.Add(list);
            for (int i = 1; i <= 30; i++)
            {
                string order = "Goods" + i;
                var button = new UITK.Button(() => { ledger.TrySell(order, 3); balance.text = Balance; })
                    { name = order, text = $"Sell 3  /  {order}" };
                button.style.height = 42;
                button.style.flexShrink = 0;
                list.Add(button);
            }
        }

        private void BuildUgui(RectTransform root)
        {
            var font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            Fill(root, "Background", Vector2.zero, Vector2.one).gameObject.AddComponent<Image>().color = Background;
            var title = Label(Fill(root, "Title", new Vector2(.08f, .85f), new Vector2(.92f, .98f)),
                font, "Merchant Desk · runtime", 32);
            title.alignment = TextAnchor.MiddleLeft;
            var balance = Label(Fill(root, "receipt", new Vector2(.08f, .74f), new Vector2(.92f, .85f)),
                font, Balance, 22);
            balance.alignment = TextAnchor.MiddleLeft;
            var list = Fill(root, "ShopList", new Vector2(.08f, .08f), new Vector2(.92f, .72f));
            var listBackground = list.gameObject.AddComponent<Image>();
            listBackground.color = new Color32(17, 22, 32, 255);
            listBackground.raycastTarget = false;
            var scroll = list.gameObject.AddComponent<ScrollRect>();
            scroll.horizontal = false;
            var viewport = Fill(list, "Viewport", Vector2.zero, Vector2.one);
            viewport.gameObject.AddComponent<Image>().color = new Color32(17, 22, 32, 255);
            viewport.gameObject.AddComponent<RectMask2D>();
            var content = Fill(viewport, "Content", new Vector2(0, 1), new Vector2(1, 1));
            content.pivot = new Vector2(.5f, 1);
            content.sizeDelta = new Vector2(0, 30 * 48);
            scroll.viewport = viewport;
            scroll.content = content;

            for (int i = 1; i <= 30; i++)
            {
                string order = "Goods" + i;
                var row = Fill(content, order, new Vector2(0, 1), new Vector2(1, 1));
                row.pivot = new Vector2(.5f, 1);
                row.anchoredPosition = new Vector2(0, -(i - 1) * 48);
                row.sizeDelta = new Vector2(-16, 42);
                var image = row.gameObject.AddComponent<Image>();
                image.color = Accent;
                var button = row.gameObject.AddComponent<Button>();
                button.targetGraphic = image;
                button.onClick.AddListener(() => { ledger.TrySell(order, 3); balance.text = Balance; });
                Label(Fill(row, "Label", Vector2.zero, Vector2.one), font, $"Sell 3  /  {order}", 20);
            }
        }

        private static RectTransform Fill(Transform parent, string name, Vector2 min, Vector2 max)
        {
            var rect = (RectTransform)new GameObject(name, typeof(RectTransform)).transform;
            rect.SetParent(parent, false);
            rect.anchorMin = min;
            rect.anchorMax = max;
            rect.offsetMin = Vector2.zero;
            rect.offsetMax = Vector2.zero;
            return rect;
        }

        private static Text Label(RectTransform rect, Font font, string value, int size)
        {
            var label = rect.gameObject.AddComponent<Text>();
            label.font = font;
            label.fontSize = size;
            label.alignment = TextAnchor.MiddleCenter;
            label.color = Color.white;
            label.raycastTarget = false;
            label.text = value;
            return label;
        }
    }
}
