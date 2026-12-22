---
title: "视觉验证体系：截图、基线与差异分析"
date: "2026-12-18"
categories:
  - unityTool
tags:
  - Unity
  - UPilot
---

# 视觉验证体系：截图、基线与差异分析

<!-- series-nav:start -->

> **UPilot 工程实践 · 第三卷**　**可观测性与工程诊断**
>
> [00　框架与能力导论 · 全系列目录](UPilot-engineering.md#series) · [开源仓库](https://github.com/codingriver/upilot)
>
> 沿对象、CPU、渲染、资源、内存和画面分别取证。
>
> - [11　UI 属性与调用追踪](UPilot-ui-tracer.md) · 找出属性变化来源
> - [12　Profiler 与性能采集](UPilot-profiler.md) · 对照工作量与采样
> - [13　Frame Debugger 与渲染诊断](UPilot-frame-debugger.md) · 解释绘制变化
> - [14　AssetProbe 资源审计](UPilot-assetprobe.md) · 确认精确引用
> - [15　Memory Explorer 内存分析](UPilot-memory-explorer.md) · 区分引用与持有
> - **16　视觉验证与基线管理 · 比较截图并定位差异（当前篇）**
>
> **阅读建议**　先确定需要哪种证据。调用看 **11**，性能看 **12 → 13**，资源与内存看 **14 → 15**，视觉比较看 **16**。
>
> [上一篇](UPilot-memory-explorer.md) · [下一篇](UPilot-flow-automation.md) · [下载示例工程](files/upilot-engineering.zip)

<!-- series-nav:end -->

商店卡片的尺寸变了两像素，截图是否应失败，取决于验收要检查什么。布局断言回答位置与尺寸，视觉回归回答同一场景在固定条件下呈现的画面差异。

## 壹、 选择采集与比较方式

| 目的 | 工具 | 最先检查 |
| --- | --- | --- |
| 快速留下一个现场 | `unity_fast_capture` | 原 Task 是否终结、`saved` 与实际文件 |
| 固定相机或 EditorWindow 采样 | `unity_snapshot_capture` | 目标身份、像素来源、完整裁剪 |
| 探查两张 PNG 的差异 | `unity_screenshot_compare` | 尺寸、通道 tolerance、区域与差异比例 |
| 有审批的视觉基线 | `unity_snapshot_baseline_compare` | 同一基线身份、像素或 SSIM 判定以及附件 |

工程中用固定窗口/相机、分辨率、渲染管线、图形 API 和测试数据。禁用测试不关心的动态动画或把采样时刻固定。PNG 已落盘时仍要确认取到正确画面。

## 贰、 从差异数字追到布局问题

1. 用稳定状态采三幅图。A 是初次基线，B 重复采集不动界面，C 只改变一个可见元素。
2. 对比 A/B 和 A/C。先检查像素尺寸、范围及采集 API。查看差异最多的区域，然后对照目标控件矩形。
3. 有意的视觉变化需要走显式基线更新流程，保留原基线的新旧身份和预览证据。一条测试失败时保留原基线作为调查依据。

像素差对轻微抗锯齿敏感。SSIM 关注局部结构，可用于判断相似程度。热力图适于定位变化的区域，其色标、阈值和包含的背景应该随报告保留。商店截图可验证金额标签是否跑出布局，余额仍由业务接口独立验证。

![原商店状态、成交后的状态与放大后的差异图](image/UPilot-visual-regression/shop-diff.png)

在同一教学窗口完成一次出售，用 Fast Capture 得到两张 500 × 550 的 PNG。用 `unity_screenshot_compare` 只比较回执区的 450 × 48 像素，容差为 0，读到 **2,181 个像素不同，占 10.10%**。图中亮色来自放大后的差值，用来定位变化。它与工具原始像素计数采用同一裁剪范围。

## 叁、 让报告可以复查

记录 target、版本、尺寸、图片哈希、比较参数和结果。窗口捕获确认 `PixelSourceVerified` 与 `ContentRectVerified`，后台采集的降级或裁剪差异单独记录。第 28 篇把报告截图与测试项 ID 对上，第 29 篇把同一做法用到商店。

> **Agent 规则模板**　采集前固定目标和环境，保留原采集编号。获得已保存、完整尺寸且来源可核的图像后再比较。汇报差异区域、比较条件和基线决定。
