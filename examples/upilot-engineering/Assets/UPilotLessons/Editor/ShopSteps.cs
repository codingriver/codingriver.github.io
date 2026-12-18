using CodingRiver.UPilot.Flow;

namespace UPilotLessons.Shop
{
    [FlowStep("example.shop.sell", Subtitle = "出售商品并记录结果")]
    public sealed class SellStep : FlowObjectStepBase
    {
        protected override FlowArgumentSchema Arguments => new FlowArgumentSchema()
            .String("order", minLength: 1, maxLength: 64, required: true)
            .Integer("quantity", min: 1, max: 1000, required: true)
            .Integer("stock", min: 0, max: 10000, required: true)
            .Boolean("skipCredit", false).Boolean("repeat", false);
        protected override FlowArgumentSchema Outputs => new FlowArgumentSchema().Boolean("accepted");

        protected override void ValidateArguments(FlowArgumentReader arguments) =>
            RequireNotBlank(arguments.String("order"), "order");

        protected override void Begin(FlowCommittedPhase phase, FlowStepContext context)
        {
            var args = context.Arguments;
            string order = args.String("order");
            int quantity = checked((int)args.Integer("quantity"));
            var ledger = new ShopLedger(checked((int)args.Integer("stock")));
            bool accepted = ledger.TrySell(order, quantity, args.Boolean("skipCredit"));
            if (args.Boolean("repeat"))
                ledger.TrySell(order, quantity, args.Boolean("skipCredit"));
            context.Case.State.Set("ledger", FlowJsonValue.EmptyObject
                .With("stock", FlowJsonValue.From((long)ledger.Stock))
                .With("coins", FlowJsonValue.From((long)ledger.Coins))
                .With("count", FlowJsonValue.From((long)ledger.Count))
                .With("order", FlowJsonValue.From(order))
                .With("revenue", FlowJsonValue.From((long)(ledger.TryReadReceipt(order, out var receipt) ? receipt.Revenue : 0))));
            context.PublishOutput("accepted", accepted);
            Succeed();
        }
    }

    [FlowStep("example.shop.read_receipt", Subtitle = "读取本测试项的交易回执")]
    public sealed class ReadReceiptStep : FlowObjectStepBase
    {
        protected override FlowArgumentSchema Outputs => new FlowArgumentSchema()
            .Integer("stock").Integer("coins").Integer("count").Integer("revenue");

        protected override void Begin(FlowCommittedPhase phase, FlowStepContext context)
        {
            var ledger = context.Case.State.Get("ledger");
            if (ledger == null)
                throw new FlowStepException("LESSON_RECEIPT_MISSING", "Run the shop sale step in this Case first.");
            foreach (string key in new[] { "stock", "coins", "count", "revenue" })
                context.PublishOutput(key, ledger.Property(key).Integer());
            Succeed();
        }
    }
}
