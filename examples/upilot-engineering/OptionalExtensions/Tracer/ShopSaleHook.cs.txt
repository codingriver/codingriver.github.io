using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using System.Runtime.CompilerServices;
using CodingRiver.UPilot;
using UnityEngine;

namespace UPilotLessons.Shop
{
    [UPilotMonoHookPoint("example.shop.sale", "Shop sale", "example.shop")]
    public sealed class ShopSaleHook : UPilotMethodHookPointBase, IUPilotMonoHookExecutionPolicyProvider
    {
        private static IUPilotMonoHookEventSink sink;
        public bool GuaranteesPassThrough => true;
        public bool SupportsInterception => false;
        public UPilotMonoHookExecutionMode ExecutionMode { get; set; } = UPilotMonoHookExecutionMode.PassThrough;

        protected override IEnumerable<UPilotMonoHookBinding> CreateBindings(UPilotMonoHookContext context)
        {
            sink = context.EventSink;
            var target = typeof(ShopLedger).GetMethod(nameof(ShopLedger.TrySell),
                new[] { typeof(string), typeof(int), typeof(bool) });
            const BindingFlags binding = BindingFlags.NonPublic | BindingFlags.Static;
            yield return new UPilotMonoHookBinding(target,
                typeof(ShopSaleHook).GetMethod(nameof(Replacement), binding),
                typeof(ShopSaleHook).GetMethod(nameof(Original), binding), "UPilotLessons.Shop.Sell");
        }

        protected override void UninstallCore(UPilotMonoHookContext context)
        {
            base.UninstallCore(context);
            sink = null;
        }

        [MethodImpl(MethodImplOptions.NoOptimization)]
        private static bool Replacement(ShopLedger owner, string order, int amount, bool skipCredit)
        {
            int before = owner.Coins;
            bool result = Original(owner, order, amount, skipCredit);
            try
            {
                sink?.Publish(new UPilotMonoHookEvent
                {
                    pointId = "example.shop.sale",
                    kind = "example.shop.sale",
                    phase = "after",
                    beforeValue = before.ToString(CultureInfo.InvariantCulture),
                    afterValue = owner.Coins.ToString(CultureInfo.InvariantCulture),
                    result = result ? "accepted" : "declined"
                });
            }
            catch (Exception error) { Debug.LogException(error); }
            return result;
        }

        [MethodImpl(MethodImplOptions.NoOptimization)]
        private static bool Original(ShopLedger owner, string order, int amount, bool skipCredit) =>
            throw new InvalidOperationException("The original proxy requires the installed hook.");
    }
}
