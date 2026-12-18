# 在项目中扩展 Tracer Provider

Package Manager 可以导入随包 Samples 中的 **UPilot Tracer Custom Provider**。将 `ShopSaleHook.cs.txt` 重命名为 .cs，放进独立 Editor asmdef，引用 `UPilot.MonoHook.Tracing.Contracts.Editor` 和 `UPilotLessons.Shop`。沿用 `!UPILOT_DISABLE_MONOHOOK_TRACING` 约束。此 Provider 精确匹配 `ShopLedger.TrySell`，保持 PassThrough。为避免目标内联后绕过探针，教学验证可给模型方法加 `[MethodImpl(MethodImplOptions.NoInlining)]` 后重新编译。也可以使用 Flow Case 内 Scoped Tracer 的精确方法目标定向计数。

正常回归前后分别验证相同输入下库存、余额、回执与异常保持一致。重复订单的业务方法进入两次，回执只保留一次。局部探针的报告要记录覆盖和释放。
