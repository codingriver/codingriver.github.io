---
title: "AI编程"
date: "2026-12-14"
categories:
  - AI编程
tags:
  - AI
  - Agent
  - Skill
comments: false
---

# AI编程

这里记录使用 AI 阅读、修改和验证代码的实践。

## AI Agent 工程实践

从一次背包容量变更开始，追踪需求、代码、测试与工具之间的关系。每篇带有可以复制到自己项目里的 Agent 规则模板。

- [00　AI Agent 工程实践：面向复杂软件系统的智能开发架构](00-agent-engineering.md)

### 第一卷　架构与能力设计

- [01　Agent 指令体系设计：从 AGENTS.md 到工程行为约束](01-agents-md.md)
- [02　上下文工程：从 AGENTS.md 到规则的动态加载与依赖解析](02-rule-routing.md)
- [03　Agent Skills 工程设计：知识封装与能力复用](03-code-guide.md)
- [04　Agent 协作架构：能力分解、MCP 工具调用与多智能体编排](04-agent-tools.md)
- [05　Agent 能力路由：意图识别、Skill 选择与组合执行](05-skill-routing.md)

### 第二卷　软件工程与 Agent 治理

- [06　软件变更治理：Agent 的决策边界、设计约束与缺陷管理](06-change-governance.md)
- [07　需求记忆架构：从决策溯源到功能知识的持续维护](07-requirement-memory.md)
- [08　工程反馈机制：从任务复盘到 Agent 能力的持续改进](08-feedback.md)
- [09　Agent 能力资产治理：规则与 Skill 的生命周期管理](09-skill-lifecycle.md)

### 第三卷　上下文、知识与长期记忆

- [10　多项目 Agent 架构：工作空间、环境隔离与配置继承](10-workspaces.md)
- [11　工程知识治理：权威来源、版本冲突与证据追溯](11-knowledge.md)
- [12　长任务上下文管理：信息预算、任务检查点与中断恢复](12-checkpoint.md)
- [13　Agent 权限体系：工具授权、行动约束与可信执行](13-permissions.md)

### 第四卷　任务执行与可靠性工程

- [14　复杂任务编排：从需求分解到跨模块依赖管理](14-orchestration.md)
- [15　AI 辅助开发的质量工程：验证策略、独立审查与交付证据](15-verification.md)
- [16　领域驱动的 Agent 协作：职责建模、能力组合与集成交付](16-domain-agents.md)
- [17　Agent 执行可靠性：状态管理、幂等控制与故障恢复](17-recovery.md)

### 第五卷　评估、演进与体系落地

- [18　Agent 评估工程：能力基准、行为度量与回归体系](18-evaluation.md)
- [19　Agent 持续演进：规则优化、技能迭代与效果归因](19-evolution.md)
- [20　AI 原生软件工程实践：构建可持续演进的 Agent 开发体系](20-adoption.md)

### 配套实验

[第一卷基础实验](files/agent-engineering.zip) · [第二卷](files/agent-engineering-v2.zip) · [第三卷](files/agent-engineering-v3.zip) · [第四卷](files/agent-engineering-v4.zip) · [第五卷完整工程](files/agent-engineering-v5.zip)

[公共 Skill 合集](files/agent-skills.zip) · [独立技能与使用说明](20-adoption.md) · [数值追踪技能](files/trace-value.zip)
