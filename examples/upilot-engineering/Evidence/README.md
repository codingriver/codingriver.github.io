# 教学工程运行记录

2026-12-18，Windows，Unity 6000.3.30f1，UPilot 版本字段 0.3.78。使用本地开发源码及该测试工程实际部署的服务。编写期间 UPilot 源码基线由 `5b0b68ce` 更新为 `ca2618d1`。以下数据来自原任务的终态和报告。报告附件只提供教学数据。

| 范围 | 结果 | 说明 |
| --- | --- | --- |
| 教学程序集 | 编译已核验 | 脚本与 asmdef 的 WriteBatch 验证为 verified |
| 商店 EditMode | 3/3 | 原生 Runner 释放已核验 |
| Shop CI 常规 | 3/3，退出码 0 | 3.548 秒，业务、清理、证据和报告通过 |
| Shop CI 反例 | 0/1，退出码 1 | 1.275 秒，`FLOW_ASSERT_OUTPUT_MISMATCH`，清理与报告齐全 |
| 教学 uGUI 与 UITK 运行时 | 2/2 | 24.523 秒，操作和回执通过，截图保存，最终回到 EditMode |
| UPilot 共享测试包的 Runtime 主用例 | 2/2 | uGUI 116.558 秒、UI Toolkit 105.689 秒 |
| UPilot 共享测试包的 Editor 表单 | 2/2 | UI Toolkit 15.122 秒、IMGUI 22.014 秒 |
| 共享 NativeSmoke 定向三项 | 3/3 | 5.476 秒，选中输入绑定、工作区和日志三条 |
| 可选 Tracer 与 AssetProbe | 编译、目录发现 | 动作预检返回 AssetProbe 未启用。Provider 目录包含 `example.shop.sale` |

教学故障行为是已接受订单而未计入金币。常规出售初始库存 10、金币 100，出售 3 件，回读库存 7、金币 112，一条回执。两种运行时后端都选取了 Goods30。

Python 与 C# 双端工具示例的插入锚点和 Python 语法完成静态检查。独立 Server 部署、插件生命周期实验以及 Unity 2022.3 兼容矩阵仍需在对应环境下运行。上表记录的是列出的定向测试。
