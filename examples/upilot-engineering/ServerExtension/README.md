# UPilot 双端工具与插件示例

## 命名 MCP 工具

以 `v0.3.78` 或本地提交 `5b0b68ce` 的独立源码副本为起点。先运行 `python wire_extension.py --root D:/Lessons/upilot-source` 检查定位与 Python 语法，再给同一副本加上 `--apply` 应用。脚本用三个小片段修改当前的公开工具、Domain 服务与 Unity 路由。它在一次进程内先准备并检查全部文本，再保存各文件。运行示例前用 Git 核对差异。

将 Unity 项目和 Python Server 都指向该副本。连接实际端点，确认 `unity_shop_summary` 在 `tools/list` 与 `unity_tools_find` 中可见。在测试场景用 `prefix="Goods", maxNodes=500` 查询，再以 `maxNodes=1` 查看截断。对照 `unity_tool_call(toolName="unity_shop_summary", args={"prefix":"Goods","maxNodes":500})`。Python 参数与 C# 处理器单独检查边界。该示例以已加载场景的节点为查询范围。

## Editor 插件

将 `ShopWindowExtension.cs.txt` 复制成源码副本的 `Editor/Core/Plugins/ShopWindowExtension.cs`。在 `IUPilotEditorExtension.cs` 的已保存设置 switch 中增加这一分支：

```csharp
"lesson-shop-diagnostics" => EditorPrefs.GetBool(ShopWindowExtension.EnabledKey, false),
```

教学示例用独立 EditorPrefs 键。产品级接入可以沿用统一设置页、保存字段和验证回读。编译后用 **UPilot Lessons → Toggle Shop diagnostics** 启用并打开窗口，再次调用验证关闭与资源释放。临时窗口由插件实例持有。
