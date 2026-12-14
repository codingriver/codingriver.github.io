# 第三轮验证记录

本轮仅使用第二轮的 UPilotTest2022，Unity 2022.3.62f3c1，Built-in。第三轮的数字对应下载包内的完整组件。结果、分位数、分组和五轮配对差见[第三轮实测数据](Results.md)。

## 验证记录

| 检查 | 结果 |
| --- | --- |
| 导入及编译 | 18 个文件。运行时组件通过 UPilot 编译批次校验，批次为 `wb-81bd51c2-9939-4a5f-9b42-2332916c435c` |
| EditMode | 12/12 通过，运行 ID 为 `242db71a-d154-4c5f-8d2c-5fb7b1573f02` |
| PlayMode | 3/3 通过，运行 ID 为 `1f387f07-e637-4c15-81a2-544739be8e51` |
| 平移截图 | 5 组 × 4 相位。按相位与普通 Image 比对，20 张均为 0 像素差 |
| Frame Debugger | 5 组各 1 次 UI 绘制、800 顶点和 1,200 索引，均已确认会话清理 |
| 第二轮历史对照 | 用同一统计方法复算 45 个窗口、97,767 帧，Canvas 均值与 P95 和第二轮归档一致 |
| 第三轮计时 | 100 个核心窗口、250 个补充窗口、10 个边界对照窗口。共 806,947 帧，丢样 0 |
| 扩展截图 | 另取 26 张。独立旋转 200 支时，HUD 有 176 个不同像素，单通道最大差 3。详细条件见 Results.md |
| 两个演示脚本 | 修正通用 Demo 反复设置 AutoTrack 后，另行编译验证，批次为 `wb-cd0e5c8b-b8f2-4e19-8010-2892b4e08eaa`。演示脚本不参与性能基准 |
| 工程恢复 | 退出播放，恢复后台运行设置，清理临时文件。批次 `wb-e9d5951f-bbd2-4bf6-987c-86bf3ec674c9` 编译验证通过。原场景 2 个根节点、无未保存更改 |

在演示中关闭动画，分别检查默认、隐藏右箭头和手动刷新后恢复显示。有效目标依次为 2、1、2。HUD 的 Count 取 200、0、20，包含角标后的有效数为 204、4、24。各状态稳定后，连续两次回读相隔至少 100 次更新，完整与局部提交计数均未增加。

## UPilot 验收顺序

1. 在 MCP 校验工程路径、版本、连接与 serverReady。对写入前的工程、活动场景、后台运行设置及临时文件路径留证。使用 `unity_ensure_ready` 确认权威 EditMode，禁止覆盖已有同名脚本、改动未保存场景或借用其他工程。
2. 通过 UPilot 在独立临时目录导入 Runtime、Samples、Editor、Tests 及程序集定义。登记写入批次，等待对应批次编译验证。若现有工具不支持必要文件的导入，记录实际缺口并停止相关验收。
3. 用 `unity_test_list` 分别检查两个程序集，复用相同选择及快照执行 `unity_test_run`，保存原 runGuid、明细及清理回执。EditMode 覆盖四种数量、坐标、颜色、UV、Bounds、失效句柄、区间提交和标准回退。PlayMode 覆盖静止帧、池化、禁用恢复、遮罩和 CanvasGroup。几何测试不证明遮罩像素正确，需另做截图。
4. 使用 UPilot 进入 PlayMode，在运行时空物体上挂 `MultiImageExample.Samples.ArrowBenchmark`。如需后台执行，记录并通过 UPilot 临时启用 Application.runInBackground。检查整次运行环境、画面、没有活跃 Profiler 和 Frame Debugger、没有业务异常。采集期间保持编辑器在后台，关闭锁定的 Inspector。
5. 在计时窗口外固定 Pose 为 0、30、60、90，使用 UPilot Snapshot 显式传入 Game View 宽高 1080 和 1920，仅接受严格模式验证通过的像素。逐相位将 B 至 E 与 A 比较。旋转和局部更新额外检查四角、UV、Bounds、未修改元素、颜色以及裁剪边缘。另测四角锚点、非中心轴心、绘制根节点尺寸变化、200 个旋转目标和遮罩父节点。
6. 对 A 至 E 分别启动独立的 Frame Debugger 会话，每次使用新的 requestId 和当前 Server 身份。分页查询 Overlay Mesh 事件，选中后核对 snapshotId 和 eventIndex。读取详情并在 finally 中停止原会话，确认恢复暂停状态。每组同材质、无遮罩预期 1 次 UI 绘制、800 顶点和 1200 索引。
7. 恢复运行前的后台设置读数，退出临时 PlayMode。只清理本轮创建且内容匹配的资源，按删除批次验证编译、场景状态和控制台。保留原始证据、采样窗口清单和失败原因。

## 采样工具

`Tools~/round3.py` 仅通过 UPilot Streamable HTTP MCP 控制已运行的基准脚本。记录命令需要官方 UPilot Python SDK 及对应虚拟环境。计划和汇总命令只使用 Python 标准库。以下命令在示例目录运行，`<id>` 是运行时基准物体的实例 ID。切换工程、实例、配置或代码版本后使用新输出目录。

```sh
python Tools~/round3.py plan
python Tools~/round3.py plan --extra
python Tools~/round3.py record --object <id> --output round3
python Tools~/round3.py record --extra --object <id> --output round3
python Tools~/round3.py summary --output round3
python Tools~/round3.py visual --object <id> --output round3
python Tools~/audit.py round3
python Tools~/round3.py record --boundary --object <id> --output round3/Boundary
python Tools~/round3.py summary --boundary --output round3/Boundary
python Tools~/audit.py round3/Boundary --boundary
```

默认工程是 `F:/workspace/upilot/Tests~/UPilotTest2022`，复现时用 `--project` 指定自己的项目绝对路径（斜杠用 /）。默认地址为 `http://127.0.0.1:8014/mcp`，使用 `--url` 指定同一工程重新连接后的端点。脚本校验项目绝对路径、PlayMode、运行时修改回执、窗口前后状态和帧连续性。有未决的 .pending 记录时停止，先观察原采样身份与终态。不要同时启动其他采集器。各轮错开起点、交替顺序。每个窗口预热约 3 秒后记录 10 秒，单帧采样。核心 100 个窗口至少约 22 分钟，补充 250 个窗口至少约 54 分钟。

| 组别 | Drawing | 对照目的 |
| --- | --- | --- |
| A | Images | 同 Canvas 普通 Image |
| B | Tutorial | 第三章的全量路径 |
| C | Cached | 手动刷新通用版 |
| D | Whole | HUD 仅重算脏项，写完整属性流 |
| E | Adaptive | HUD 根据区间数量和密度选提交方式 |

核心组每轮覆盖 Still、One、Partial 和 All，分别移动 0、1、20、200 项。补充组每轮 50 个窗口，包含自动跟踪、连续与乱序修改 1% 到 100%、旋转、改色、500 和 1000 项、循环回收。乱序使用固定种子，同一配置每帧改变相同的索引集合。高数量组调整布局与尺寸，只做同数量内比较。

边界对照使用独立目录 Boundary。Custom 设为 1，交替运行连续组和乱序组。用同版本 Unity 的 System.Random(1729) 验证乱序第一项为 97。两组都重算并写入四个位置，只改变被选中的目标。此项比较另计 10 个窗口，不参与主实验的合并统计。

visual 与包含截图核验的 audit.py 需要 Pillow 及已启用的 UPilot 渲染诊断能力。在确认没有活动采集任务后单独运行。它通过 UPilot 采集五组各四张严格原生截图，核对哈希，比较 RGBA，在相位 30 额外抓帧并验证绘制详情。使用新的 Visual 子目录保留原始回执。验收要求 pixels.csv 的差异均为零。audit.py 需要完成核心、补充和 visual 三组任务。它逐窗口核对计划、ID、帧号、采样配置、焦点和回退状态，并检查原图哈希与抓帧详情。checks.csv 提供窗口清单，paired.csv 提供同轮差值。旋转、遮罩和交互示例另行验证。

## 统计与判定

- `raw/` 为原始报告，窗口回执保存输入、采样 ID 和前后状态。`pooled.csv` 按帧统计均值、中位数、第 95、99 百分位，`rounds.csv` 保存各轮均值和相对教程版的同轮差。缺少同配置对照时留空。不能把缺失的标记当成零耗时。
- 主要比较 PostLateUpdate.PlayerUpdateCanvases 以及移动脚本加 Canvas 两段合计。自动跟踪还要看单独的 MI.TrackTargets。子标记不与父标记相加。GC Allocated In Frame 包括编辑器和采集器分配，组件零分配需要可归因的额外证据。
- 目标是静止无重复提交，200 项全动时 C、E 的 Canvas 均值比同轮 B 分别降低至少 30%、60%。E 仅移动一项应重算并写 4 个位置，密集更新时 P95 相对 D 回退不超过 10%。稀疏场景对比 D、E 的均值和 P95，再决定是否调整 50% 和 8 段的初值。


## 验收结果与限制

- 200 项全动时，C 和 E 相对 B 的合并帧均值下降 35.2% 和 71.8%。同轮降幅分别为 33.2% 至 40.5%、70.8% 至 73.6%。E 的 P95 为 0.1289 ms，D 为 0.1349 ms。上述三项达到目标。静止时两版未新增提交。仅动一项时 E 计算并写入 4 个位置，D 计算 4 个、写入 800 个。
- 分段提交减少了指定的 API 数据量。单项移动时，五轮只有三轮 E 的 Canvas 均值低于 D。此次未扫描不同阈值，保留 50% 和 8 段作为可调初值。
- 附加的主线程 GC 检查、遮罩、尺寸、独立旋转和演示检查均在性能计时外进行。它们未纳入 round3.py 的 visual 命令。临时检查脚本和回执随本地原始证据归档，不需要导入示例工程。
- 全部结论仅针对本次 Editor、单一分辨率、Built-in 画布。未测移动设备、URP 或 GPU 内部复制。
