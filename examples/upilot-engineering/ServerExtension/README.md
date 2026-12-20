# UPilot 双端工具与插件示例

## 命名 MCP 工具

在独立目录克隆 UPilot，然后切换到本教学工程固定的公开提交。

```powershell
git clone https://github.com/codingriver/upilot.git upilot-source
git -C upilot-source checkout --detach 3a948379f404999c06981cc063f0ccda542adde2
python wire_extension.py --root upilot-source
```

以上命令在教学包的 `ServerExtension` 目录执行。最后一条只检查定位与 Python 语法，给同一条命令加上 `--apply` 才会写入教学改动。三个片段分别接入公开工具、Domain 服务与 Unity 路由。运行示例前用 Git 核对差异。[固定源码提交](https://github.com/codingriver/upilot/commit/3a948379f404999c06981cc063f0ccda542adde2)

将 Unity 项目和 Python Server 都指向该副本。连接实际端点，确认 `unity_shop_summary` 在 `tools/list` 与 `unity_tools_find` 中可见。在测试场景用 `prefix="Goods", maxNodes=500` 查询，再以 `maxNodes=1` 查看截断。对照 `unity_tool_call(toolName="unity_shop_summary", args={"prefix":"Goods","maxNodes":500})`。Python 参数与 C# 处理器单独检查边界。该示例以已加载场景的节点为查询范围。

## Editor 插件

将 `ShopWindowExtension.cs.txt` 复制成源码副本的 `Editor/Core/Plugins/ShopWindowExtension.cs`。在 `IUPilotEditorExtension.cs` 的已保存设置 switch 中增加这一分支：

```csharp
"lesson-shop-diagnostics" => EditorPrefs.GetBool(ShopWindowExtension.EnabledKey, false),
```

教学示例用独立 EditorPrefs 键。产品级接入可以沿用统一设置页、保存字段和验证回读。编译后用 **UPilot Lessons → Toggle Shop diagnostics** 启用并打开窗口，再次调用验证关闭与资源释放。临时窗口由插件实例持有。
