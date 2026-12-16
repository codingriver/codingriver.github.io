using System.Text.Json;

var mode = args.Length == 0 ? "fixed" : args[0];
if (args.Length > 1 || mode is not ("fixed" or "bug" or "blind" or "mutant" or "upgrade" or "stale"))
{
    Console.Error.WriteLine("dotnet run -- [fixed|bug|blind|mutant|upgrade|stale]");
    return 2;
}

// 旧存档只保存数量。预览是控制台中的数值模型，供对照，并未启动游戏编辑器。
int capacity = mode is "upgrade" or "stale" ? 30 : 20;
int previewCapacity = mode == "stale" ? 20 : capacity;
var cases = capacity == 20
    ? new[] {
        new Case(0, 5, 5, 0, "+5"),
        new Case(18, 5, 20, 3, "+2"),
        new Case(20, 5, 20, 5, "无"),
        new Case(10, 1, 11, 0, "+1") }
    : new[] {
        new Case(18, 5, 23, 0, "+5"),
        new Case(20, 5, 25, 0, "+5"),
        new Case(28, 5, 30, 3, "+2"),
        new Case(30, 5, 30, 5, "无") };

int failed = 0;
foreach (var item in mode == "blind" ? cases.Take(3) : cases)
{
    var save = JsonSerializer.Serialize(new Save(item.Start));
    var loaded = JsonSerializer.Deserialize<Save>(save);
    var result = PickUp(loaded.Count, item.Available, capacity, mode);
    var preview = Math.Min(item.Start + item.Available, previewCapacity);
    bool ok = result == new Result(item.Stock, item.Left, item.Text)
        && result.Stock + result.Left == item.Start + item.Available
        && preview == result.Stock;
    if (!ok) failed++;
    Console.WriteLine($"{item.Start}+{item.Available}: {(ok ? "PASS" : "FAIL")} " +
        $"stock={result.Stock} left={result.Left} toast={result.Text} preview={preview}");
}
return failed == 0 ? 0 : 1;

static Result PickUp(int stock, int available, int capacity, string mode)
{
    // 两个故意保留的错误便于在相同输入下重放，真实代码无需这些开关。
    int requested = mode is "blind" or "mutant" ? 5 : available;
    int added = Math.Min(requested, capacity - stock);
    string toast = added > 0 ? "+" + (mode == "bug" ? requested : added) : "无";
    return new Result(stock + added, available - added, toast);
}

readonly record struct Save(int Count);
readonly record struct Result(int Stock, int Left, string Text);
readonly record struct Case(int Start, int Available, int Stock, int Left, string Text);
