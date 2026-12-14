import { defineConfig } from 'astro/config';
import { unified } from '@astrojs/markdown-remark';
import starlight from '@astrojs/starlight';
import { pluginLineNumbers } from '@expressive-code/plugin-line-numbers';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import { buildSidebar, oldSitePaths, readSiteContent } from './site/content.mjs';
import { blogHeadingIds, blogMarkdown } from './site/markdown.mjs';
import { repoUrl, siteTitle, siteUrl } from './site/paths.mjs';

const content = readSiteContent();
const revision = process.env.GITHUB_SHA;

export default defineConfig({
  site: siteUrl,
  trailingSlash: 'always',
  build: { format: 'directory' },
  markdown: {
    processor: unified({
      smartypants: false,
      remarkPlugins: [remarkMath, [blogMarkdown, content]],
      rehypePlugins: [rehypeKatex, [blogHeadingIds, content]],
    }),
  },
  integrations: [
    starlight({
      title: siteTitle,
      description: '王国庆的技术博客，记录 Unity、Shader、C#、图形学和客户端工程实践。',
      locales: { root: { label: '简体中文', lang: 'zh-CN' } },
      defaultLocale: 'root',
      head: revision ? [{ tag: 'meta', attrs: { name: 'blog-revision', content: revision } }] : [],
      social: [{ icon: 'github', label: 'GitHub', href: repoUrl }],
      editLink: { baseUrl: `${repoUrl}/edit/master/` },
      sidebar: buildSidebar(content.documents),
      routeMiddleware: './src/article-toc-label.ts',
      customCss: ['./src/styles/blog.css', 'katex/dist/katex.min.css'],
      expressiveCode: { plugins: [pluginLineNumbers()], defaultProps: { showLineNumbers: true } },
      components: {
        Footer: './src/components/BlogFooter.astro',
        PageTitle: './src/components/BlogPageTitle.astro',
        SocialIcons: './src/components/SiteLinks.astro',
        TableOfContents: './src/components/BlogTableOfContents.astro',
      },
    }),
    oldSitePaths(content),
  ],
});
