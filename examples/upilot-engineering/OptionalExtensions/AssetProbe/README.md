# AssetProbe 项目动作

在独立 Editor asmdef 引用 `Codingriver.AssetProbe.Editor`，加载字段 Provider 时同时引用 `Unity.ugui`。将选用的示例重命名为 .cs。编译后在 AssetProbe 目录确认 `example.shop.verify-prefab` 版本 1。先用现有商品 Prefab 路径执行预检和验证，再用不存在的路径验证失败。字段 Provider `example.shop.icon` 只选择名称以 ShopIcon 开头的 Image 组件的 Sprite 字段。可以创建一个带 ShopIcon 子节点和 Sprite 的教学 Prefab 核对其覆盖。
