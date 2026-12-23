import { relative, posix } from 'node:path';
import { visit } from 'unist-util-visit';
import { docsDir } from './content.mjs';
import { docPath, urlPath } from './paths.mjs';

const legacyLanguages = { 'c#': 'cs', csharp: 'cs', oc: 'objective-c', gitignore: 'text' };

function escapeHtml(value) {
  return value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
}

function markerIndex(tree, label) {
  return tree.children.findIndex((node) => node.type === 'html' && node.value === `<!-- ${label} -->`);
}

function styleTagLinks(list) {
  list.data = { hProperties: { className: ['blog-tag-links'], role: 'list' } };
}

function layoutHome(tree) {
  const start = markerIndex(tree, 'home-articles:start');
  const tagsStart = markerIndex(tree, 'home-tags:start');
  const tagsEnd = markerIndex(tree, 'home-tags:end');
  const end = markerIndex(tree, 'home-articles:end');
  if (start < 0 || tagsStart <= start || tagsEnd <= tagsStart || end <= tagsEnd) return;

  const articles = tree.children.slice(start + 1, tagsStart);
  const tags = tree.children.slice(tagsStart + 1, tagsEnd);
  const feed = articles.find((node) => node.type === 'list');
  if (feed) feed.data = { hProperties: { className: ['blog-home-feed'], role: 'list' } };
  const tagLinks = tags.find((node) => node.type === 'list');
  if (tagLinks) styleTagLinks(tagLinks);

  tree.children.splice(start, end - start + 1, {
    type: 'container',
    data: { hName: 'div', hProperties: { className: ['blog-home-layout'] } },
    children: [...articles, {
      type: 'container',
      data: {
        hName: 'aside',
        hProperties: { className: ['blog-home-tags'], ariaLabel: '按标签浏览', 'data-pagefind-ignore': '' },
      },
      children: tags,
    }],
  });
}

function styleTagArchive(tree) {
  for (let index = tree.children.length - 2; index >= 0; index--) {
    const paragraph = tree.children[index];
    const heading = tree.children[index + 1];
    if (heading.type !== 'heading' || heading.depth !== 2 || paragraph.type !== 'paragraph') continue;
    if (!paragraph.children.every((child) => child.type === 'html')) continue;
    const html = paragraph.children.map((child) => child.value).join('');
    const anchor = html.match(/^<a id="(tag-[A-Za-z0-9_-]+)"><\/a>$/);
    if (!anchor) continue;
    heading.data = { hProperties: { id: anchor[1] } };
    // GitHub uses the explicit anchor. On the site, put that ID on the heading.
    tree.children.splice(index, 1);
  }
}

export function blogMarkdown({ documents, assets }) {
  return (tree, file) => {
    if (!file.path) return;
    const source = relative(docsDir, file.path).replaceAll('\\', '/');
    if (!documents.has(source)) return;

    const seriesMarker = tree.children.findIndex((node) => node.type === 'html' && node.value === '<!-- series-nav:start -->');
    const seriesNavigation = seriesMarker >= 0 ? tree.children[seriesMarker + 1] : undefined;
    if (seriesNavigation?.type === 'blockquote') {
      seriesNavigation.data = { hProperties: { className: ['blog-series-nav'], 'data-pagefind-ignore': '' } };
    }
    if (source === 'index.md') layoutHome(tree);
    if (['all-articles.md', 'archive-by-year.md', 'archive-by-tag.md'].includes(source)) {
      const views = tree.children.find((node) => node.type === 'paragraph');
      if (views) views.data = { hName: 'nav', hProperties: { ariaLabel: '归档浏览方式' } };
    }
    if (source === 'archive-by-year.md' || source === 'archive-by-tag.md') {
      const jumps = tree.children.findIndex((node) => node.type === 'list');
      const heading = tree.children.findIndex((node) => node.type === 'heading' && node.depth === 2);
      if (jumps !== -1 && jumps < heading) {
        const list = tree.children[jumps];
        if (source === 'archive-by-tag.md') {
          styleTagLinks(list);
        } else {
          list.data = { hProperties: { className: ['blog-archive-years'], ariaLabel: '年份' } };
        }
      }
    }
    if (source === 'archive-by-tag.md') styleTagArchive(tree);

    function resolveUrl(url, type) {
      if (!url || /^(?:[\w+.-]+:|\/\/|#)/.test(url)) return url;
      const [, path, suffix] = url.match(/^([^?#]*)(.*)$/);
      let decoded;
      try {
        decoded = decodeURIComponent(path);
      } catch {
        decoded = path;
      }
      const target = decoded.startsWith('/')
        ? posix.normalize(decoded.slice(1))
        : posix.join(posix.dirname(source), decoded);
      if (documents.has(target)) {
        if (documents.get(target).draft === true && documents.get(source).draft !== true) {
          throw new Error(`Published document links to a draft: docs/${source} → docs/${target}`);
        }
        return `${docPath(target)}${suffix}`;
      }
      if (assets.has(target)) return `${urlPath(target)}${suffix}`;
      if (type === 'image' || /\.md$/i.test(decoded)) {
        throw new Error(`Broken local ${type}: docs/${source} → ${url}`);
      }
      return url;
    }

    visit(tree, ['link', 'image', 'definition'], (node) => {
      node.url = resolveUrl(node.url, node.type);
    });

    visit(tree, 'html', (node) => {
      // Keep a collapsible cover clickable in GitHub Markdown and resolve its image on the blog.
      node.value = node.value.replace(/<summary\b[^>]*>[\s\S]*?<\/summary>/gi, (summary) =>
        summary.replace(/(<img\b[^>]*?\ssrc=)(["'])(.*?)\2/gi, (_image, prefix, quote, url) =>
          `${prefix}${quote}${resolveUrl(url, 'image')}${quote}`));
    });

    visit(tree, 'code', (node, index, parent) => {
      const language = node.lang?.toLowerCase();
      if (language) node.lang = legacyLanguages[language] ?? language;
      if (language === 'mermaid' && parent && index !== undefined) {
        parent.children[index] = { type: 'html', value: `<pre class="blog-mermaid">${escapeHtml(node.value)}</pre>` };
      }
    });
  };
}

function textContent(node) {
  return node.type === 'text' ? node.value : (node.children ?? []).map(textContent).join('');
}

function legacySlug(text) {
  // Python Markdown's default TOC slugifier normalizes to ASCII before stripping punctuation.
  return text.normalize('NFKD').replace(/[^\x00-\x7f]/g, '').replace(/[^\w\s-]/g, '')
    .trim().toLowerCase().replace(/[-\s]+/g, '-');
}

const chapterPrefix = /^([壹贰叁肆伍陆柒捌玖]|[贰叁肆伍陆柒捌玖]?拾[壹贰叁肆伍陆柒捌玖]?)、[ \t]*/;

function decorateChapterHeading(node, text) {
  const first = node.children[0];
  if (first?.type !== 'text') return;

  const prefix = first.value.match(chapterPrefix);
  if (!prefix || !text.slice(prefix[0].length).trim()) return;

  first.value = ' ' + first.value.slice(prefix[0].length);
  node.children.unshift(
    {
      type: 'element',
      tagName: 'span',
      properties: { className: ['blog-chapter-number'] },
      children: [{ type: 'text', value: prefix[1] }],
    },
    {
      type: 'element',
      tagName: 'span',
      properties: { className: ['blog-chapter-dot'], ariaHidden: 'true' },
      children: [],
    },
  );
}

export function blogHeadingIds() {
  return (tree, file) => {
    const source = file.path && relative(docsDir, file.path);
    const isArticleIndex = source === 'all-articles.md' || source === 'archive-by-tag.md';
    const ids = new Set();
    let firstHeading = true;
    visit(tree, 'element', (node) => {
      if (!/^h[1-6]$/.test(node.tagName)) return;
      const text = textContent(node);
      const isUndatedArchive = source === 'archive-by-year.md' && node.tagName === 'h2' && text === '未标注年份';
      const base = isUndatedArchive ? text : node.properties.id || legacySlug(text);
      let id = base;
      for (let suffix = 1; !id || ids.has(id); suffix++) id = `${base}_${suffix}`;
      ids.add(id);
      node.properties.id = id;
      if (!isArticleIndex && node.tagName === 'h2') {
        decorateChapterHeading(node, text);
      }
      if (firstHeading && node.tagName === 'h1' && text.trim() === file.data.astro?.frontmatter?.title) {
        // Starlight already renders the page title. Keep the old fragment addressable.
        node.tagName = 'span';
        node.children = [];
        node.properties.ariaHidden = 'true';
      }
      firstHeading = false;
    });
  };
}
