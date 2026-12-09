import { createReadStream, existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { copyFile, mkdir, writeFile } from 'node:fs/promises';
import { dirname, extname, join, posix } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parse } from 'yaml';
import { docPath, docSlug, siteUrl, urlPath } from './paths.mjs';

export const docsDir = fileURLToPath(new URL('../docs/', import.meta.url));
const categories = JSON.parse(readFileSync(new URL('./categories.json', import.meta.url), 'utf8'));

const assetTypes = new Map(Object.entries({
  '.avif': 'image/avif', '.gif': 'image/gif', '.jpeg': 'image/jpeg', '.jpg': 'image/jpeg',
  '.png': 'image/png', '.svg': 'image/svg+xml', '.webp': 'image/webp', '.pdf': 'application/pdf',
}));

function files(dir = docsDir, prefix = '') {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    if (entry.name.startsWith('.')) return [];
    const name = `${prefix}${entry.name}`;
    if (entry.isDirectory()) return files(join(dir, entry.name), `${name}/`);
    return entry.isFile() ? [name] : [];
  }).sort();
}

export function readSiteContent() {
  const documents = new Map();
  const assets = new Set();
  const slugs = new Map();
  for (const name of files()) {
    const extension = extname(name).toLowerCase();
    if (assetTypes.has(extension)) assets.add(name);
    if (extension !== '.md' || posix.basename(name).startsWith('_')) continue;
    const source = readFileSync(join(docsDir, name), 'utf8');
    const header = source.match(/^\uFEFF?---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/);
    const data = header ? parse(header[1]) : {};
    if (!data?.title) throw new Error(`Missing title: docs/${name}`);
    const slug = docSlug(name);
    if (slugs.has(slug)) throw new Error(`Duplicate document route: ${slugs.get(slug)} and ${name}`);
    slugs.set(slug, name);
    documents.set(name, data);
  }
  return { documents, assets };
}

export function buildSidebar(documents) {
  const sidebar = [
    { label: '首页', slug: 'index' },
    { label: '关于', slug: 'about' },
    { label: '全部栏目', slug: 'all-articles' },
    { label: '全部分类', slug: 'all-categories' },
    { label: '标签', slug: 'tags' },
    { label: '博客维护说明', slug: '博客维护说明' },
  ];
  const groups = new Map();
  for (const [filename, data] of documents) {
    const [directory, name] = filename.split('/');
    if (!name || directory === 'tags' || data.draft === true) continue;
    const items = groups.get(directory) ?? [];
    const item = { label: name === 'index.md' ? '栏目首页' : data.title, slug: docSlug(filename) };
    if (name === 'index.md') items.unshift(item);
    else items.push(item);
    groups.set(directory, items);
  }
  for (const directory of new Set([...Object.keys(categories), ...groups.keys()])) {
    const items = groups.get(directory);
    if (items?.length) sidebar.push({ label: categories[directory] ?? directory, collapsed: true, items });
  }
  return sidebar;
}

function redirectHtml(destination) {
  const safe = destination.replaceAll('&', '&amp;').replaceAll('"', '&quot;');
  return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="robots" content="noindex"><link rel="canonical" href="${siteUrl}${safe}"><script>location.replace(${JSON.stringify(destination)}+location.search+location.hash)</script><meta http-equiv="refresh" content="0;url=${safe}"><title>页面已迁移</title></head><body><a href="${safe}">打开文章</a></body></html>`;
}

export function oldSitePaths({ documents, assets }) {
  const redirects = new Map();
  for (const [filename, data] of documents) {
    // Directory-format builds already emit the historic index.html paths.
    if (data.draft === true || filename === '404.md' || posix.basename(filename) === 'index.md') continue;
    redirects.set(filename.replace(/\.md$/i, '.html'), docPath(filename));
  }

  return {
    name: 'codingriver:static-assets-and-old-links',
    hooks: {
      'astro:server:setup': ({ server }) => {
        server.middlewares.use((request, response, next) => {
          if (request.method !== 'GET' && request.method !== 'HEAD') return next();
          let filename;
          try {
            filename = decodeURIComponent(request.url.split('?', 1)[0]).replace(/^\//, '');
          } catch {
            return next();
          }
          if (redirects.has(filename)) {
            response.setHeader('Content-Type', 'text/html; charset=utf-8');
            return response.end(request.method === 'HEAD' ? undefined : redirectHtml(redirects.get(filename)));
          }
          const source = join(docsDir, filename);
          if (!assets.has(filename) || !existsSync(source)) return next();
          response.setHeader('Content-Type', assetTypes.get(extname(filename).toLowerCase()));
          response.setHeader('Content-Length', statSync(source).size);
          if (request.method === 'HEAD') return response.end();
          createReadStream(source).on('error', (error) => response.destroy(error)).pipe(response);
        });
      },
      // After Starlight indexes the canonical pages, publish legacy URLs and original images.
      'astro:build:done': async ({ dir }) => {
        const output = fileURLToPath(dir);
        for (const filename of assets) {
          const target = join(output, filename);
          await mkdir(dirname(target), { recursive: true });
          await copyFile(join(docsDir, filename), target);
        }
        for (const [filename, destination] of redirects) {
          const target = join(output, filename);
          if (existsSync(target)) throw new Error(`Legacy URL conflicts with generated page: ${urlPath(filename)}`);
          await mkdir(dirname(target), { recursive: true });
          await writeFile(target, redirectHtml(destination));
        }
      },
    },
  };
}
