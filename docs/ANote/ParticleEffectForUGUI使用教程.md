---
title: "ParticleEffectForUGUI使用教程"
date: "2022-03-06"
tags:
  - 随笔
  - 笔记
  - UI
  - Git
  - 网络
categories:
  - ANote
comments: true
---
# ParticleEffectForUGUI使用教程

# `UIParticle`使用教程

> Unity中 `UGUI` 使用 `Particle System`每次需要设置rendererorder和layer等信息来控制排序，非常繁琐，这里使用`ParticleEffectForUGUI`插件来解决该问题。   
> [ParticleEffectForUGUI](https://github.com/mob-sakai/ParticleEffectForUGUI)  

## 使用
设置Game窗口的分辨率 `1920*1080`  

将带`Particle System`组件的物体放到`UGUI`根节点里面  

将带`Particle System`组件的物体添加 `UIParticle` 组件,该组件会自动添加到子节点的所有带`Particle System`组件的物体上

![](image/ParticleEffectForUGUI使用教程/2022-02-17-17-23-49.png)

`Scale`:调整该`Particle System`的缩放,不影响子物体  
`Animatable Properties`:如果使用Animation或者其他动画更新（Update）材质球上的属性，则勾选上对应的Shader属性即可  
![](image/ParticleEffectForUGUI使用教程/2022-02-17-17-29-55.png)

删除则需要每个物体去删除 `UIParticle` 组件  

## 说明
每个带`Particle System`组件的物体都要增加 `UIParticle` 组件  （可以挂到prefab根节点物体上，可以是空物体）

`ParticleEffectForUGUI`会自动合批处理，不被打算的情况下  

`ParticleEffectForUGUI`插件支持 `Mask` `Rect Mask2D`等遮罩，需要在使用的Shader上添加模板测试(`Stencil`)和`ClipRect`代码进行支持

<a id="uiparticle-performance"></a>

## UIParticle 与普通 Particle System 的性能对照

地图上有一批带粒子特效的怪物头像。2024 年的隔离测试在 Unity Editor 中摆了 33 个 Prefab，共 66 个 `UIParticle` 组件。对照组去掉这些组件，保留 Particle System，改走普通 3D 粒子渲染。

| 编辑器 Profiler 采样项 | 使用 UIParticle | 普通粒子渲染 |
| --- | ---: | ---: |
| CPU 总采样 | 40.96 ms | 35.72 ms |
| `Canvas.SendWillRenderCanvases` | 8.10 ms | 0.03 ms |

使用 UIParticle 的样本里，Canvas 回调下有网格创建、合并顶点和索引等记录。换成普通粒子后，这些工作离开了该 Canvas 回调。CPU 总采样还包含 `EditorLoop` 和常规粒子更新，两个采样项应各自比较。

![隔离测试使用 UIParticle 时的 Profiler，Canvas 回调为 8.10 ms](image/ParticleEffectForUGUI使用教程/uiparticle-editor-before.png)

![隔离测试改用普通粒子渲染后的 Profiler，Canvas 回调为 0.03 ms](image/ParticleEffectForUGUI使用教程/uiparticle-editor-after.png)

游戏场景还保留了启用和禁用 UIParticle 时的各一帧采样，同一 Canvas 回调分别是 **1.15 ms 和 0.03 ms**。两帧有其他业务和场景更新，适合确认相关开销出现在 Canvas 阶段。要估算实际帧时间收益，应在目标设备固定相机、粒子数量和播放阶段，多轮采样 CPU 和 GPU，并确认切换后的层级、遮罩和画面符合需求。

<details>
<summary>查看游戏运行中的两张 Profiler 截图</summary>

![游戏场景启用 UIParticle 时的 Canvas 回调为 1.15 ms](image/ParticleEffectForUGUI使用教程/uiparticle-game-before.png)

![游戏场景禁用 UIParticle 时的 Canvas 回调为 0.03 ms](image/ParticleEffectForUGUI使用教程/uiparticle-game-after.png)

</details>
