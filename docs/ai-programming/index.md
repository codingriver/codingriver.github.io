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

## Agent 规则与 Skill 系列

从一个背包拾取提示的 Bug 开始，逐步搭建项目规则、代码导读技能和路由测试。五篇均使用独立编写的教学示例，文末附可复制的 Agent 规则模板。

1. [给 AI 写项目规则：我的 AGENTS.md 是如何设计的](01-agents-md.md)
2. [当 AGENTS.md 越写越长，如何按需加载 Agent 规则](02-rule-routing.md)
3. [从 Prompt 到 Skill：把一次代码导读变成可复用的技能](03-code-guide.md)
4. [AGENTS.md、Skill、MCP 和 SubAgent 到底怎么分工？](04-agent-tools.md)
5. [当项目有了 42 个 Skill，如何避免 AI 选错技能？](05-skill-routing.md)

想直接动手，可以从第三篇的 C# 小程序开始。已经维护了多个 Skill，可以先拿第五篇的用例检查触发范围。
