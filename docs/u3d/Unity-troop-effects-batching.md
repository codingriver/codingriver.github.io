---
title: "Unity 世界地图部队特效的 Draw Call 排查与优化"
draft: true
redirectTo: u3d/世界地图合批优化实战分享.md
redirectAnchors:
  "1": vehicles-results
  "2": why-exhaust
  "3": idle-draw-events
  "4": shadow-renderer-selection
  "_top": troop-effects
  "100-100": vehicles-overview
  "壹-100-辆车和-100-组尾气特效": vehicles-overview
  "1-先看优化后的画面": vehicles-results
  "2-为什么先看尾气": why-exhaust
  "_1": idle-batches
  "贰-一辆车为什么需要三个绘制批次": idle-batches
  "1_1": idle-baseline
  "1-先把所有车辆移出画面": idle-baseline
  "2-1-2-5": idle-vehicle-counts
  "2-对比-1-辆2-辆和-5-辆车": idle-vehicle-counts
  "3-顺着绘制事件找到车身烟和火": idle-draw-events
  "_2": shadow-properties
  "叁-第一次排查阴影脚本影响了粒子合批": shadow-properties
  "1_2": shadow-batch-cause
  "1-从相邻的两条烟雾事件入手": shadow-batch-cause
  "2_1": shadow-script
  "2-找到写入属性的脚本": shadow-script
  "3_1": shadow-particle-renderers
  "3-为什么阴影参数会写到烟上": shadow-particle-renderers
  "4-缩小阴影脚本的作用范围": shadow-renderer-selection
  "_3": particle-order
  "肆-第二次排查相同材质的尾气仍然无法合批": particle-order
  "1_3": particle-in-game
  "1-回到游戏里重新抓一帧": particle-in-game
  "2-prefab": particle-prefab-inspector
  "2-同时选中两个-prefab-的粒子节点": particle-prefab-inspector
  "3_2": particle-interleaved-draws
  "3-看看中间插进了哪条绘制": particle-interleaved-draws
  "4_1": particle-order-verification
  "4-怎样验证调整是否有效": particle-order-verification
  "_4": hundred-vehicles
  "伍-回到百辆车的测试场景": hundred-vehicles
  "1-100": exhaust-count
  "1-100-组尾气怎样计数": exhaust-count
  "2_2": exhaust-batch-estimate
  "2-如果尾气还在逐车绘制": exhaust-batch-estimate
  "3_3": exhaust-cost
  "3-批次已经很少了尾气还值得优化吗": exhaust-cost
  "_5": combat-comparison
  "陆-战斗状态下的性能分析": combat-comparison
  "1_4": combat-baseline
  "1-战斗场景的基础开销": combat-baseline
  "2_3": combat-same-skin
  "2-从三支部队增加到五支": combat-same-skin
  "3-18": combat-skin-comparison
  "3-同样是三支部队为什么相差-18-个批次": combat-skin-comparison
  "_6": batching-summary
  "柒-这次优化带来的项目经验": batching-summary
---

本文已合入《世界地图合批优化实战分享》。[阅读百车尾气的完整排查过程](世界地图合批优化实战分享.md#troop-effects)。
