---
name: blog-maintain-site
description: 维护 codingriver.github.io 的 Astro Starlight 主题和站点行为。修改首页布局、桌面或手机导航、搜索、文章交互、评论映射或旧 URL 兼容时使用。
---

# 维护博客主题与站点行为

## 找到改动入口

- 旧标签入口 `/tags/` 和分类入口 `/all-categories/`、`/all-categories.html` 均跳转到文章归档 `/all-articles/`。
- **首页与导航。** 首页文章列表由[索引生成器](../../../scripts/generate_readme.py)写入[首页源码](../../../docs/index.md)的 `home-articles` 标记。侧栏入口、栏目分组和默认折叠状态在 [site/content.mjs](../../../site/content.mjs)，显示名在[栏目配置](../../../site/categories.json)。桌面侧栏分隔线和首页列表布局在[主题样式](../../../src/styles/blog.css)。
- **主题与文章交互。** 从 [Astro 配置](../../../astro.config.mjs) 查 Starlight 的语言、样式、Markdown 插件和组件覆盖。图片放大、长代码折叠和 Mermaid 渲染在[正文客户端脚本](../../../src/components/article-client.ts)。文章日期、贡献者与 Giscus 的匹配值在[页脚组件](../../../src/components/BlogFooter.astro)。
- **路由与旧链接。** [路径规则](../../../site/paths.mjs)定义文章 URL，[内容集合](../../../src/content.config.ts)决定哪些 Markdown 渲染成公开页面，[Markdown 转换](../../../site/markdown.mjs)处理相对链接和标题锚点。旧地址兼容由 [site/content.mjs](../../../site/content.mjs) 在开发和生产构建时提供。移动文章时把原目录式入口和原 `.html` 入口都指向新页面，并核对已有片段链接。栏目入口统一使用索引生成器在「全部文章」中生成的 `category-<目录名>` 锚点。
  - 原 Markdown 路径可保留迁移提示，写入 `draft: true` 和 `redirectTo: upilot/UPilot-engineering.md`，其中 `redirectTo` 为相对于 `docs/` 的正式文章路径。提示正文提供新 Markdown 的相对链接。构建会从旧目录式和 `.html` 地址直接跳到新正文，并保留查询参数及片段。

## 按改动验收

- 首页置顶在 [首页配置](../../../site/home.json) 的 `pinned` 数组填写相对 `docs/` 的 Markdown 路径，数组顺序即显示顺序。修改后运行 `python scripts/generate_readme.py --target home`，核对置顶、发布时间顺序和年份归档入口。
- 首页或侧栏变更后，在桌面展开一个长栏目，打开一篇文章并收起分组。在手机宽度打开菜单、展开同栏并进入正文。确认当前文章可辨识、导航和正文边界清楚，并从首页进入年份归档、切换到栏目视图。
- 搜索或路由变更使用 `pnpm build` 和 `pnpm preview`。搜索用实际中文关键词，打开一条 Pagefind 结果。路由用浏览器访问原地址，核对目标正文和锚点。构建产物可用 `python scripts/check_site.py build` 检查索引与文章路径。[构建与预览](../blog-deploy/SKILL.md)
- 正文交互变更时选一篇含对应元素的现有文章，实际操作或查看渲染结果。改文章标题、站点标题或评论组件时，取一篇已有讨论的文章，比对改动前后的 Giscus 匹配值并确认原讨论仍可找到。
