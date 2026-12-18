using UnityEditor;
using UnityEngine;
using UnityEngine.UIElements;

namespace UPilotLessons.Shop
{
    public sealed class ShopWindow : EditorWindow
    {
        private ShopLedger ledger;
        private Label result;
        private TextField order;
        private IntegerField quantity;

        [MenuItem("UPilot Lessons/Open Shop")]
        public static void Open()
        {
            var window = GetWindow<ShopWindow>(true, "UPilot Lessons · Shop");
            window.minSize = new Vector2(500, 280);
            window.Show();
        }

        public void CreateGUI()
        {
            ledger = new ShopLedger();
            var root = rootVisualElement;
            root.style.paddingLeft = 24;
            root.style.paddingRight = 24;
            root.style.paddingTop = 18;
            var heading = new Label("Merchant Desk");
            heading.style.fontSize = 24;
            heading.style.marginBottom = 12;
            root.Add(heading);
            root.Add(new Label("Unit price   4 coins"));
            order = new TextField("Order") { name = "order", value = "T7" };
            quantity = new IntegerField("Quantity") { name = "quantity", value = 3 };
            root.Add(order);
            root.Add(quantity);
            var button = new Button(Sell) { name = "sell", text = "Sell item" };
            button.style.marginTop = 10;
            root.Add(button);
            var reset = new Button(() => { ledger = new ShopLedger(); Render("Ready"); })
                { name = "reset", text = "Reset fixture" };
            root.Add(reset);
            result = new Label { name = "receipt" };
            result.style.marginTop = 16;
            result.style.fontSize = 16;
            root.Add(result);
            Render("Ready");
        }

        private void Sell()
        {
            if (string.IsNullOrWhiteSpace(order.value) || quantity.value < 1 || quantity.value > 1000)
            {
                Render("Invalid order");
                return;
            }
            if (ledger.TryReadReceipt(order.value, out var receipt) && receipt.Quantity != quantity.value)
            {
                Render("Order quantity conflict");
                return;
            }
            Render(ledger.TrySell(order.value, quantity.value) ? "Order accepted" : "Insufficient stock");
        }

        private void Render(string message)
        {
            result.text = $"{message}\nStock   {ledger.Stock}     Coins   {ledger.Coins}     Receipts   {ledger.Count}";
        }
    }

    public sealed class LegacyShopWindow : EditorWindow
    {
        private ShopLedger ledger = new ShopLedger();
        private int quantity = 3;
        private string order = "T7";
        private string status = "Ready";

        [MenuItem("UPilot Lessons/Open IMGUI Shop")]
        public static void Open() => GetWindow<LegacyShopWindow>(true, "UPilot Lessons · IMGUI").Show();

        private void OnGUI()
        {
            GUILayout.Space(12);
            EditorGUILayout.LabelField("Merchant Desk · IMGUI", EditorStyles.boldLabel);
            GUI.SetNextControlName("shop-order");
            order = EditorGUILayout.TextField("Order", order);
            GUI.SetNextControlName("shop-quantity");
            quantity = EditorGUILayout.IntField("Quantity", quantity);
            if (GUILayout.Button("Sell item") && !string.IsNullOrWhiteSpace(order) && quantity >= 1 && quantity <= 1000)
            {
                if (ledger.TryReadReceipt(order, out var earlier) && earlier.Quantity != quantity)
                    status = "Order quantity conflict";
                else status = ledger.TrySell(order, quantity) ? "Order accepted" : "Insufficient stock";
            }
            if (GUILayout.Button("Reset fixture"))
            {
                ledger = new ShopLedger();
                status = "Ready";
            }
            EditorGUILayout.HelpBox($"{status}\nStock {ledger.Stock} · Coins {ledger.Coins} · Receipts {ledger.Count}", MessageType.Info);
        }
    }
}
