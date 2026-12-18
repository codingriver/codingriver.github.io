import { relative, posix } from 'node:path';
import { visit } from 'unist-util-visit';
import { categoryName, docsDir } from './content.mjs';
import { categoryAnchor, categoryPath, docPath, sourceCategory, urlPath } from './paths.mjs';

const legacyLanguages = { 'c#': 'cs', csharp: 'cs', oc: 'objective-c', gitignore: 'text' };

function escapeHtml(value) {
  return value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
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
    if (source === 'index.md') {
      const marker = tree.children.findIndex((node) => node.type === 'html' && node.value === '<!-- home-articles:start -->');
      const list = tree.children[marker + 1];
      if (marker !== -1 && list?.type === 'list') {
        list.data = { hProperties: { className: ['blog-home-feed'], role: 'list' } };
      }
    }
    if (source === 'all-articles.md' || source === 'archive-by-year.md') {
      const views = tree.children.find((node) => node.type === 'paragraph');
      if (views) views.data = { hName: 'nav', hProperties: { ariaLabel: '归档浏览方式' } };
    }
    if (source === 'archive-by-year.md') {
      const years = tree.children.findIndex((node) => node.type === 'list');
      const heading = tree.children.findIndex((node) => node.type === 'heading' && node.depth === 2);
      if (years !== -1 && years < heading) {
        tree.children[years].data = {
          hProperties: { className: ['blog-archive-years'], ariaLabel: '年份' },
        };
      }
    }

    visit(tree, ['link', 'image', 'definition'], (node) => {
      if (!node.url || /^(?:[\w+.-]+:|\/\/|#)/.test(node.url)) return;
      const [, path, suffix] = node.url.match(/^([^?#]*)(.*)$/);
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
        const category = sourceCategory(target);
        node.url = category ? categoryPath(category, suffix.split('#', 1)[0]) : `${docPath(target)}${suffix}`;
      } else if (assets.has(target)) {
        node.url = `${urlPath(target)}${suffix}`;
      } else if (node.type === 'image' || /\.md$/i.test(decoded)) {
        throw new Error(`Broken local ${node.type}: docs/${source} → ${node.url}`);
      }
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

export function blogHeadingIds({ documents }) {
  const anchors = new Map();
  for (const filename of documents.keys()) {
    const directory = sourceCategory(filename);
    if (directory) anchors.set(categoryName(directory), categoryAnchor(directory));
  }
  return (tree, file) => {
    const source = file.path && relative(docsDir, file.path);
    const isArticleIndex = source === 'all-articles.md';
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
      if (isArticleIndex && node.tagName === 'h2' && anchors.has(text)) {
        node.children.unshift({ type: 'element', tagName: 'span', properties: { id: anchors.get(text) }, children: [] });
      } else if (node.tagName === 'h2') {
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
