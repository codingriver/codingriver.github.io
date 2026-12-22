---
name: blog-deploy
description: 构建、预览或发布 codingriver.github.io 的 Astro Starlight 博客。在用户请求本地预览、发布前检查、诊断 Pages 失败、推送上线或验收已部署提交时使用。
---

# 构建与部署博客

在仓库根目录操作。按发布工作流使用 Node.js 24，pnpm 版本以 `package.json` 的 `packageManager` 为准。Python 文档脚本需要 PyYAML。Windows 上如果 PowerShell 拦截 pnpm 的脚本入口，可以用 `pnpm.cmd`。如果 `python` 不在 PATH 且已安装 uv，可以把下面的 `python` 换成 `uv run --no-project --with pyyaml python`。[依赖与命令](../../../package.json) · [发布工作流](../../../.github/workflows/deploy-pages.yml)

## 本地验证

- 日常看排版用 `pnpm dev`。验证 Pagefind 中文搜索、旧 URL 跳转或即将发布的产物时，用 `pnpm build` 生成 `dist/`，再用 `pnpm preview`。
- 发布前检查工作区和目标变更。依赖未安装或锁文件变更时运行 `pnpm install --frozen-lockfile`。
- 文章清单、标题、日期或栏目有变动时，运行 `python scripts/generate_readme.py --target all`。发布前用 `python scripts/generate_readme.py --check` 确认首页文章列表、文章归档和 README 与源码一致，再运行 `python scripts/check_docs.py --strict` 和 `python scripts/normalize_images.py --check`。
- 运行 `pnpm build`，然后用 `python scripts/check_site.py build` 核对构建产物中的文章、栏目锚点、草稿排除和旧索引跳转。
- 改动涉及草稿或其附件时，在现有发布检查中核对本次推送会公开的源码和附件，并在 `dist/` 中核对附件是否按预期随站点发布。草稿排除检查覆盖文章页面。[草稿源码与附件的公开范围](../blog-write-article/SKILL.md#草稿源码与附件的公开范围)

## 判断哪条工作流负责

- 面向 `master` 的 PR 会检查提交中的文档、图片和生成索引，然后构建并核对路由。索引过期时在本地重新生成，审阅差异后随 PR 提交。[Docs CI](../../../.github/workflows/docs-ci.yml)
- Pages 在构建工作区重新生成索引，检查文档、图片及产物后上传，并在部署后验收。仅涉及 README 或「全部文章」生成文件的推送会跳过 Pages。包含根规则或项目技能的 `master` 推送也会触发 Pages。[Pages 发布](../../../.github/workflows/deploy-pages.yml)
- 推送至 `master` 后，索引工作流可回写 README、首页和「全部文章」，图片工作流在 `docs/` 有变动时可回写图片和引用。出现机器人后续提交时，按本次发布运行的 SHA 验收。[索引更新](../../../.github/workflows/update-readme.yml) · [图片修复](../../../.github/workflows/docs-autofix.yml)

## 发布与验收

1. 在用户授权范围内提交或推送。需要手动发布 `master` 当前版本时，可以运行 `gh workflow run deploy-pages.yml --ref master`。
2. 按提交 SHA 查找对应的运行，可用 `gh run list --workflow deploy-pages.yml --commit <SHA>`。用 `gh run watch <运行ID> --exit-status` 等待构建、发布和线上抽查完成。工作流会核对线上版本、首页、文章索引、旧标签及分类索引跳转和本次改动的文章样本。失败时通过 `gh run view <运行ID> --log-failed` 找到失败步骤，再按授权范围处理和复验。
3. 打开公开首页和这次改动涉及的页面。迁移页面时，确认原目录式 URL 和旧 `.html` 入口都跳到新页面，并核对已有锚点。明确撤下页面并停用旧地址时，确认原页面和旧 `.html` 入口均返回 HTTP 404。搜索有变更时用实际中文关键词检查结果。[公开博客](https://codingriver.github.io/)
4. 发布文章时，从 GitHub 上对应版本的 README 跳到全局归档的栏目锚点，再打开文章 Markdown。确认同一文章能从公开博客的侧栏和全局归档找到。交付两个相关页面的链接、部署记录和仍未解决的问题。[GitHub 源码博客](https://github.com/codingriver/codingriver.github.io)

单独复验当前线上版本时，从目标 Pages 运行取得完整 40 位提交 SHA，运行 `python scripts/check_site.py live --url https://codingriver.github.io/ --revision <完整SHA>`。这会检查首页和「全部文章」的版本，并验证旧标签及分类入口跳转到「全部文章」。需要复验该次发布的预期数量和文章样本时，把构建步骤生成的 JSON 作为 `--manifest` 参数传入。[站点验收脚本](../../../scripts/check_site.py)
