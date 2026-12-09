---
name: blog-write-article
description: 为 codingriver.github.io 撰写或修订 Markdown 文章、整理草稿、添加文章图片和维护 GitHub 源码栏目索引。在用户要新增技术笔记或修改现有博客文章时使用。
---

# 写博客文章

## 写作与元数据

- 按用户给定的题目、素材和读者写作。新文章放在 `docs/<栏目>/`，用户指定栏目时优先采用，其他情况下按主题选最贴合的现有栏目。公开侧栏和「全部文章」会按目录收录。[栏目配置](../../../site/categories.json)
- 创建文章时直接在 Markdown 的 YAML 文档头写入 `title`、`date`、`categories` 和 `tags`。用户指定日期、分类或标签时采用指定值。否则 `date` 填文章创建当天的日期，使用上海时区的 `YYYY-MM-DD`。站点把它显示为发布日期，Git 历史另用于显示最近更新时间。
- `categories` 沿用同栏或同主题文章的分类值。分类值有时和目录名不同，例如 `unity-editor` 栏目的文章使用 `unity编辑器`。按正文主题选具体的 `tags`，优先复用现有拼写。
- 修改旧文时保留原始 `date`，并遵循用户的改动范围。草稿用 `draft: true`，关闭该页评论用 `comments: false`。正文可以保留与 `title` 一致的一级标题，方便在 GitHub 阅读。
- 文章间用相对 Markdown 链接，含空格的目标用 `%20` 或尖括号。公式用 `$...$` 或 `$$...$$`，Mermaid 图用 `mermaid` 代码块。代码示例标注语言，并注明有必要的版本或运行条件。[博客维护说明](../../../docs/博客维护说明.md)
- 单篇新配图放在 `docs/<栏目>/image/<文章文件名去掉扩展名>/`，目录名里的连续空白换成一个短横线。正文用相对路径引用，优先给新图片取不含空格的文件名。共用图片时先复用已有资源，再运行 `python scripts/normalize_images.py --check`。需要批量整理时，`--fix` 会扫描全站、复制图片并改写引用，检查变更范围和旧图片地址。[图片规范化脚本](../../../scripts/normalize_images.py)

## 两个博客入口的维护

- GitHub 源码博客通过 README 和栏目 `index.md` 阅读文章。新增或草稿转正式时补上栏目链接，跨栏目移动时同步更新两端目录，删除或转回草稿时移除公开文章和手工索引中指向它的链接。移动或改名还要核对旧地址和评论。[GitHub 源码博客](https://github.com/codingriver/codingriver.github.io) · [站点维护技能](../blog-maintain-site/SKILL.md)
- 公开博客构建时生成侧栏。维护首页栏目列表、「全部文章」和 GitHub README 索引时，运行 `python scripts/generate_readme.py --target all`。文章文件名、标题、日期或栏目变动也需要重新生成。[公开博客](https://codingriver.github.io/)
- 写入文章的 `tags` 用于记录主题。公开标签索引由编辑维护，适合纳入精选入口或需要修正链接时，更新对应分组。草稿留在源码中，待转为正式文章后再加入手工索引。[标签索引](../../../docs/tags/index.md)

## 验证

在仓库根目录用装有 PyYAML 的 Python 运行 `python scripts/check_docs.py --strict`，检查文件可读性和 YAML 文档头。有图片时也运行图片检查。更新索引后用 `python scripts/generate_readme.py --check` 核对生成结果，再从受影响的 GitHub 栏目 `index.md` 跟随链接确认能打开目标 Markdown。遇到排版、相对链接或元数据改动，用生产构建和本地预览检查实际页面。用户要求发布时，按部署技能验收上线。[部署技能](../blog-deploy/SKILL.md)
