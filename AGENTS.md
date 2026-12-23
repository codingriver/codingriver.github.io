# 博客仓库协作规则

博客共用 `docs/` 中的一份文章源码，提供两个阅读入口。[公开博客](https://codingriver.github.io/)使用 Astro Starlight，由 GitHub Actions 发布。[GitHub 源码博客](https://github.com/codingriver/codingriver.github.io)从 README 进入同一份[文章归档](docs/all-articles.md)。

## 内容与兼容性

- 正式文章直接放在 `docs/<栏目>/<文章>.md`。索引生成器只扫描栏目直属的 Markdown。新文章填写 `title`、`date`、`categories` 和 `tags`，笔记、随笔和日常记录类文章省略 `tags`。公开栏目按目录分组，`categories` 记录文章分类，`tags` 记录主题。新建栏目时，在 [栏目配置](site/categories.json) 登记显示名称。
- README 的栏目入口、首页 `home-articles:start` 与 `home-articles:end` 标记之间的文章列表，以及「文章归档」的栏目和年份视图由脚本生成。栏目入口统一使用全局归档中的 `category-<目录名>` 锚点。首页先显示置顶文章，再按时间显示最新文章，置顶顺序见 [首页配置](site/home.json)。调整生成列表的结构或排序时修改[索引生成器](scripts/generate_readme.py)。公开侧栏直接列出正式文章，构建产物留在 `dist/`。
- 移动已发布文章时保留原目录式 URL 和旧 `.html` 入口，同时更新源码相对链接。兼容层根据当前文件名生成跳转，改名或移动时需显式保留原地址。Giscus 以「文章标题 - 站点标题」匹配讨论，调整任一标题时核对已有评论归属。
- 文章使用 GitHub Markdown 和公开博客共同支持的写法。正文、公式、配图和章节链接应在两个入口可读可用，主题提供的章标、折叠和图片放大等增强功能以可读的 Markdown 内容为基础。[双端内容兼容](.agents/skills/blog-write-article/SKILL.md#双端内容兼容)

## 选择工作流

仓库级约定集中在本文件，具体操作步骤维护在对应技能中。

- 撰写、修订文章或维护栏目索引时，使用 [blog-write-article](.agents/skills/blog-write-article/SKILL.md)。
- 修改主题、首页布局、导航、搜索或路由兼容时，使用 [blog-maintain-site](.agents/skills/blog-maintain-site/SKILL.md)。
- 本地构建、预览或发布时，使用 [blog-deploy](.agents/skills/blog-deploy/SKILL.md)。按用户授权执行推送和上线，文章发布完成后核对两个阅读入口。
- 发布前核对文档、图片、生成索引和博客生产预览。发布后用同一次发布对应的提交检查 GitHub 文章页和公开博客，按实际改动复核渲染、资源和跳转。发布工作流会验证公开站点版本。[双端验收](.agents/skills/blog-write-article/SKILL.md#双端验收)
