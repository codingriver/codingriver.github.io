using NUnit.Framework;

namespace UPilotLessons.Shop
{
    public sealed class ShopLedgerTests
    {
        [Test]
        public void SalePreservesOneReceiptAcrossDuplicateOrder()
        {
            var shop = new ShopLedger();
            Assert.That(shop.TrySell("T7", 3), Is.True);
            Assert.That(shop.TrySell("T7", 3), Is.True);
            Assert.That(shop.Stock, Is.EqualTo(7));
            Assert.That(shop.Coins, Is.EqualTo(112));
            Assert.That(shop.Count, Is.EqualTo(1));
            Assert.That(shop.TryReadReceipt("T7", out var receipt), Is.True);
            Assert.That(receipt.Revenue, Is.EqualTo(12));
        }

        [Test]
        public void StockLimitLeavesAllBalancesUnchanged()
        {
            var shop = new ShopLedger(2);
            Assert.That(shop.TrySell("T7", 3), Is.False);
            Assert.That(shop.Stock, Is.EqualTo(2));
            Assert.That(shop.Coins, Is.EqualTo(100));
            Assert.That(shop.Count, Is.Zero);
        }

        [Test]
        public void MissingCreditCanBeDetectedIndependentlyOfReceipt()
        {
            var shop = new ShopLedger();
            Assert.That(shop.TrySell("T7", 3, skipCredit: true), Is.True);
            Assert.That(shop.TryReadReceipt("T7", out var receipt), Is.True);
            Assert.That(receipt.Revenue, Is.EqualTo(12));
            Assert.That(shop.Coins, Is.EqualTo(100));
        }
    }
}
