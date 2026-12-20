# UPilot 工程实践教学工程

本工程使用 Unity 6000.3.30f1，模型、场景示例和表单使用原创教学数据。可以用 Unity Hub 直接打开本目录，也可以将 `Assets/UPilotLessons` 导入已有的实验工程。`Packages/manifest.json` 固定到公开提交 `3a948379`，包内版本字段为 `0.3.78`。首次打开时让 Unity 通过 Git 解析包，随后按仓库说明配置 Server 和 Agent。[UPilot 开源仓库](https://github.com/codingriver/upilot) · [公开提交](https://github.com/codingriver/upilot/commit/3a948379f404999c06981cc063f0ccda542adde2) · [配置说明](https://github.com/codingriver/upilot#首次配置教程)

## 商店业务和 Flow

1. Unity 编译完成后，在 Test Runner 的 EditMode 选择 `UPilotLessons.Shop.ShopLedgerTests`。
2. 打开 **UPilot Lessons → Open Shop** 与 **Open IMGUI Shop**。用默认订单 `T7` 出售 3 件，再按一次。预期库存 7、金币 112、订单回执 1 条。
3. 打开 **UPilot → Flow Runner**，将扫描根设为 `Assets/UPilotLessons/Flow`。扫描来源，选择商店回归的常规项。正常、库存不足和重复订单均应通过。
4. 在全量视图单独选故障注入行。检查 `shop/assert-coins`、实际金币和原报告。重新验证时选择自己的测试项。

## PlayMode 场景

在实验工程使用 **UPilot Lessons → Create uGUI runtime scene** 和 **Create UI Toolkit runtime scene** 生成两份场景。uGUI 的 EventSystem 使用工程实际启用的输入后端，新 Input System 模式须安装对应包。启用可见 Game View，并确认项目的已编译 Step 目录提供 `upilot.runtime_ui_scroll_to`。Runner 扫描同一个 Flow 源目录，选择 **商店界面** 套件下的单项。教学计划会打开指定场景、进行选择和出售、回读文字、尝试保存 Game View 截图并返回 EditMode。退出时保留最后打开的教学场景。

## CI

运行 `python make_jobs.py out` 生成正常组与故障组。用当前项目的 Python 环境运行 `python -m upilot_mcp.flow_ci --help` 查看接口，按第 30 篇提交一次并保留原回执。当前项目的端点和完整路径作为输入。正常组期望退出码 0，故障组期望退出码 1，参数、环境或证据问题按工具实际报告处理。

## 扩展源码

源码目录 `ServerExtension` 的补充改动应用于独立的 UPilot 源码副本。项目级 Step、Tracer 和 AssetProbe 示例分别说明相应的程序集与包依赖。仓库内置的 4 个 UI 套件使用 UPilot 的共享验收包，教程逐步讲解它们的来源与实际能力。
