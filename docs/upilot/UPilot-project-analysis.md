---
title: "Unity 工程分析与编辑：场景、资源和依赖"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# Unity 工程分析与编辑：场景、资源和依赖

<!-- series-nav:start -->

> **UPilot 工程实践 · 第二卷**　**Unity 工程自动化能力**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 按日常开发任务选择编辑器能力，理解写入、回读和输入的边界。
>
> - **06　工程分析与编辑 · 从工程清单定位依赖（当前篇）**
> - [07　Unity AI 编程与验证](UPilot-ai-programming.md) · 关联编译与测试结果
> - [08　动态执行与工程调试](UPilot-dynamic-execution.md) · 选择反射或临时诊断
> - [09　UGUI 布局与 Prefab 编辑](UPilot-ugui-layout.md) · 核对预览、保存和回读
> - [10　Unity UI 自动化架构](UPilot-ui-architecture.md) · 匹配控件、驱动与焦点
>
> **阅读建议**　工程巡检读 **06**，代码交付读 **07**，动态调试看 **08**，UI 工程读 **09 → 10**。
>
> [上一篇](UPilot-reliable-execution.md) · [下一篇](UPilot-ai-programming.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

商店图标换错时，先沿着脚本类型、场景、Prefab、图集和 Sprite 子资源追踪。各工具回答的问题不同，组合之前先确定要找的是源文件、序列化引用，还是 Unity 此刻加载的对象。

## 壹、 从范围最小的只读查询开始

| 要找的证据 | 入口 | 核对方式 |
| --- | --- | --- |
| Unity 版本、包与 asmdef | `unity_project_stack_detect` | 与当前项目的包解析结果交叉核对 |
| 脚本与可能的引用点 | `unity_script_analyze`、`unity_script_dependency_graph` | 区分正则线索和编译语义，检查同名类型与外部本地包 |
| 已加载对象和组件 | `unity_scene_summary`、`unity_gameobject_*`、`unity_component_*` | 对照场景和完整层级，记录截断范围 |
| 资源和子资源 | `unity_asset_dependencies`、`unity_asset_subresources_list` | 区分 GUID 和 local file ID，检查扫描模式 |
| Prefab 与物理属性 | `unity_prefab_query_components`、`unity_prefab_physics_audit` | 区分静态结构与真实运行行为 |
| 材质、Shader、导航 | `unity_shader_inspect`、`unity_shader_check_errors`、`unity_navmesh_sample` | 着色错误看管线与平台，导航采样说明位置和范围 |

读取项目清单时先选一个模块。依赖图的 `maxDepth` 限制遍历深度，初始源码索引仍可能读较多文件。把 `missingRoots` 和文件范围写进记录。

<a id="project-writes"></a>

## 贰、 只修改已明确的资源

CSV 参数用 `unity_config_csv_get` 查旧值，针对明确行列使用 `unity_config_csv_patch` 并读回目标文本。导入器变动先确认修改内容与重新导入范围。修改 Prefab 字段用 `unity_prefab_patch` 的预览和确认流程，核对冻结范围及持久化结果。移动或复制后使用资源身份和目标路径检查部分成功项。

| 示例操作 | 验证 |
| --- | --- |
| 将商品图标换为同图集另一枚 Sprite | 对照子资源标识，并在重新加载的 Prefab 中单独读属性 |
| 更新一组商店配置参数 | 核对约定的行列、旧值与重新读取后的新值 |
| 调整场景中的商店入口位置 | 对照对象身份、保存状态和回读坐标 |

## 叁、 一次工程巡检

从商店 Prefab 的准确路径开始，列出负责显示库存的脚本、根节点下的图标组件和其 Sprite 的持久身份。再在 PlayMode 中核对被加载的实例和组件。若发现未授权修复的引用缺陷，记录源和接收者以及可复查的证据到 TODO，继续完成本次巡检。适合批量分析的情况见 [AssetProbe](UPilot-assetprobe.md)。

> **Agent 规则模板**　先读明确目标和实际覆盖范围。将脚本线索、序列化资产与运行对象分别记入结果。写入仅处理已明确批准的目标，提交后核对实际存档。
