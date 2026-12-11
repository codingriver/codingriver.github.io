---
name: blog-write-article
description: 为 codingriver.github.io 撰写或修订 Markdown 文章、整理草稿、添加文章图片和维护 GitHub 源码栏目索引。在用户要新增技术笔记或修改现有博客文章时使用。
---

# 写博客文章

## 新文章流程

1. **选栏目。** 用户指定栏目时优先采用，其他情况下按主题选最贴合的现有栏目。公开侧栏和「全部文章」按目录收录，栏目显示名取自 `site/categories.json`。例如 `unity-editor` 是目录名，「Unity 编辑器扩展」是栏目显示名，`unity编辑器` 是该栏文章常用的 `categories` 值。新建栏目时，创建 `docs/<栏目>/`，在配置中登记目录名和显示名，并建立供 GitHub 源码阅读的 `docs/<栏目>/index.md`。[栏目配置](../../../site/categories.json) · [栏目页示例](../../../docs/unity-editor/index.md)
2. **创建文章。** 将 Markdown 文件直接放在 `docs/<栏目>/` 下，例如 `docs/unity-editor/Unity 编辑器批量修改资源.md`。索引生成器只扫描栏目直属的 Markdown。把下方 YAML 模板放在文件开头，再按用户给定的题目、素材和读者写正文。有配图或跨文链接时，按本文的正文与配图约定处理。[索引生成器](../../../scripts/generate_readme.py)
3. **更新手工索引。** 正式文章或转正的草稿，在同栏 `index.md` 添加相对链接，例如 `- [Unity 编辑器批量修改资源](Unity%20编辑器批量修改资源.md)`。仍在写作的草稿添加 `draft: true`，转为正式文章时删除该字段或改为 `false`。正式文章才进入公开侧栏、「全部文章」和手工栏目索引。
4. **生成索引。** 在仓库根目录，用装有 PyYAML 的 Python 运行 `python scripts/generate_readme.py --target all`。脚本更新 `docs/all-articles.md`、首页的栏目列表和文章数，以及 README 的「完整文章索引」。打开 `docs/all-articles.md`，在对应栏目下确认标题、日期和链接，栏目内按发布日期从新到旧排列。[全部文章源码](../../../docs/all-articles.md)
5. **检查两个入口。** 按下方「验证」运行检查。对于正式文章，从 GitHub 源码的栏目 `index.md` 跟随链接打开 Markdown。在本地生产预览中，从首页进入「全部文章」，找到对应栏目并打开文章，再确认公开侧栏也能进入同一篇。用户要求发布时，按部署技能验收 GitHub 源码入口和已上线的公开入口。[公开「全部文章」](https://codingriver.github.io/all-articles/) · [部署技能](../blog-deploy/SKILL.md)

### YAML 文档头模板

```yaml
---
title: "Unity 编辑器批量修改资源"
date: "2026-12-09"
categories:
  - unity编辑器
tags:
  - Unity
  - 编辑器扩展
---
```

- 替换示例标题和日期。`date` 使用上海时区的 `YYYY-MM-DD`，默认填写文章创建当天。站点将它显示为发布日期，最近更新时间来自 Git 历史。
- 用户指定日期、分类或标签时采用指定值。其他情况下，`categories` 沿用同栏或同主题文章的分类值，`tags` 按正文主题填写并优先复用现有拼写。
- 需要关闭该页评论时，添加 `comments: false`。正文可以保留与 `title` 一致的一级标题，方便在 GitHub 阅读。

## 章节层级与编号

新写或整体重排的中文技术长文默认采用下面的格式。短篇笔记可直接使用主题标题。用户指定章节样式时按指定格式写。

- `#` 用于文章标题，标题后可直接写导语。
- `##` 用于主章，通篇连续编号。使用中文大写数字「壹、贰、叁、肆、伍、陆、柒、捌、玖、拾」，把章号放进 `<span class="blog-chapter-number">壹</span>`。博客用 1 px 浅蓝色（`#7596F7`）描边的圆角细框显示。章号居中，采用正文文字色。
- 两位数章号按十进制读法写。第 11 至 19 章以「拾」开头，如第 12 章写 `拾贰`。第 20 至 99 章先写大写十位和「拾」，再写大写个位。如第 23 章写 `贰拾叁`，第 20 章写 `贰拾`。完整章号放在同一个 `blog-chapter-number` 标签内，圆角框会随字数加宽。
- 章号后接 `<span class="blog-chapter-dot" aria-hidden="true"></span>` 和一个半角空格，再写标题。博客将该标记渲染为蓝色实心圆点（`#356DF3`），正文直径 6 px，桌面和手机目录直径 4 px。GitHub 源文按章号和标题阅读。
- `###` 用于章内小节，每章从 `1.` 开始。`####` 用于可独立查找的推导或操作步骤，继承父节编号，如 `2.1`、`2.2`。数字编号后留一个半角空格。

```markdown
## <span class="blog-chapter-number">壹</span><span class="blog-chapter-dot" aria-hidden="true"></span> 骨骼蒙皮的数学原理
### 1. 绑定顶点在哪个空间
### 2. 一根骨骼怎样带动顶点
#### 2.1 绑定矩阵 P
#### 2.2 姿势矩阵 A

## <span class="blog-chapter-number">贰</span><span class="blog-chapter-dot" aria-hidden="true"></span> 编辑器烘焙
### 1. 建立骨骼槽
```

解释实现原理时，可先用一个算例推导，再沿用同一个算例对应到代码和数据，最后用工程数据验算。

有三级小节时，在当前文章的 YAML 文档头加入以下设置，公开博客的桌面右栏和手机「本页内容」都展示章、节、步骤三层。

```yaml
tableOfContents:
  minHeadingLevel: 2
  maxHeadingLevel: 4
```

## 正文与配图

- 文章间用相对 Markdown 链接，含空格的目标用 `%20` 或尖括号。公式用 `$...$` 或 `$$...$$`，Mermaid 图用 `mermaid` 代码块。代码示例标注语言，并注明有必要的版本或运行条件。
- 单篇新配图放在 `docs/<栏目>/image/<文章文件名去掉扩展名>/`，目录名里的连续空白换成一个短横线。正文用相对路径引用，优先给新图片取不含空格的文件名。共用图片时先复用已有资源，再运行 `python scripts/normalize_images.py --check`。需要批量整理时，`--fix` 会扫描全站、复制图片并改写引用，检查变更范围和旧图片地址。[图片规范化脚本](../../../scripts/normalize_images.py)

## 修改已有文章

- 遵循用户的改动范围，保留原始 `date`，用户指定修改日期时按指定值处理。
- 跨栏目移动时同步更新两个栏目的 `index.md`。删除文章或转回草稿时，移除正式文章和手工索引中指向它的链接。移动或改名还要核对旧地址和评论。[站点维护技能](../blog-maintain-site/SKILL.md)
- 文章文件名、标题、日期、栏目或收录状态变化时，运行 `python scripts/generate_readme.py --target all` 重新生成索引。

## 验证

- 在仓库根目录运行 `python scripts/check_docs.py --strict`，检查文件可读性和 YAML 文档头。有图片时运行 `python scripts/normalize_images.py --check`。
- 更新索引后运行 `python scripts/generate_readme.py --check`，核对三个生成索引与文章源码一致。若正式文章未出现在「全部文章」，检查它是否直接位于栏目目录下、是否带有 `draft: true`，以及生成索引是否已更新。
- 检查新文章、排版、相对链接或元数据时，按部署技能用生产构建和本地预览查看实际页面。[部署技能](../blog-deploy/SKILL.md)
- 有编号章节时，核对正文和目录的编号、缩进与跳转。检查 GitHub 源文中的章号，并确认博客正文、桌面右栏和手机目录都显示浅蓝色圆角框，章号在框内居中。重排已发布文章前记录原锚点，保留旧锚点并确认它们仍指向对应内容。
- 检查蓝点位于圆角框与标题之间，正文实际直径 6 px，两端目录实际直径 4 px。
