using System;
using System.Collections.Generic;

namespace UPilotLessons.Shop
{
    public sealed class ShopLedger
    {
        public const int UnitPrice = 4;
        public int Stock { get; private set; }
        public int Coins { get; private set; }
        public int Count => receipts.Count;
        private readonly Dictionary<string, Receipt> receipts = new Dictionary<string, Receipt>(StringComparer.Ordinal);

        public ShopLedger(int stock = 10, int coins = 100)
        {
            if (stock < 0 || coins < 0) throw new ArgumentOutOfRangeException();
            Stock = stock;
            Coins = coins;
        }

        public bool TrySell(string order, int amount, bool skipCredit = false)
        {
            if (string.IsNullOrWhiteSpace(order) || amount < 1 || amount > 1000)
                throw new ArgumentException("Expected an order and 1–1000 items.");
            if (receipts.TryGetValue(order, out var previous))
            {
                if (previous.Quantity != amount)
                    throw new ArgumentException("The order already has a different quantity.");
                return true;
            }
            if (amount > Stock) return false;
            int revenue = checked(amount * UnitPrice);
            int newCoins = skipCredit ? Coins : checked(Coins + revenue);
            receipts.Add(order, new Receipt(amount, revenue));
            Stock -= amount;
            Coins = newCoins;
            return true;
        }

        public bool TryReadReceipt(string order, out Receipt receipt) => receipts.TryGetValue(order, out receipt);

        public readonly struct Receipt
        {
            public readonly int Quantity;
            public readonly int Revenue;

            internal Receipt(int quantity, int revenue)
            {
                Quantity = quantity;
                Revenue = revenue;
            }
        }
    }
}
