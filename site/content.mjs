import { createReadStream, existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { copyFile, mkdir, writeFile } from 'node:fs/promises';
import { dirname, extname, join, posix } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parse } from 'yaml';
import { docPath, docSlug, repoUrl, siteUrl, urlPath } from './paths.mjs';

export const docsDir = fileURLToPath(new URL('../docs/', import.meta.url));
const categories = JSON.parse(readFileSync(new URL('./categories.json', import.meta.url), 'utf8'));
const upilotSeries = JSON.parse(readFileSync(new URL('./upilot-series.json', import.meta.url), 'utf8'));
const upilotChapters = new Map([['00', upilotSeries.intro], ...upilotSeries.volumes
  .flatMap(({ chapters }) => chapters.map((chapter) => [chapter.number, chapter]))]
  .map(([number, chapter]) => [`${upilotSeries.directory}/${chapter.file}`, number]));

export function categoryName(directory) {
  return categories[directory] ?? directory;
}

const assetTypes = new Map(Object.entries({
  '.avif': 'image/avif', '.gif': 'image/gif', '.jpeg': 'image/jpeg', '.jpg': 'image/jpeg',
  '.png': 'image/png', '.svg': 'image/svg+xml', '.webp': 'image/webp', '.pdf': 'application/pdf',
  '.mp4': 'video/mp4', '.zip': 'application/zip',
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
    if (extension !== '.md' || posix.basename(name).startsWith('_') || name.endsWith('/index.md')) continue;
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
    { label: '文章归档', slug: 'all-articles' },
  ];
  const groups = new Map();
  for (const [filename, data] of documents) {
    const [directory, name] = filename.split('/');
    if (!name || data.draft === true) continue;
    const items = groups.get(directory) ?? [];
    const item = { label: data.title, slug: docSlug(filename) };
    const upilotNumber = upilotChapters.get(filename);
    const seriesNumber = upilotNumber ?? filename.match(/^ai-programming\/(\d{2})-/)?.[1];
    if (seriesNumber) item.badge = { text: seriesNumber, class: 'blog-series-number' };
    items.push(item);
    groups.set(directory, items);
  }
  for (const directory of new Set([...Object.keys(categories), ...groups.keys()])) {
    const items = groups.get(directory) ?? [];
    if (directory === upilotSeries.directory) {
      items.sort((a, b) => (a.badge?.text ?? '99').localeCompare(b.badge?.text ?? '99'));
    }
    if (items?.length) sidebar.push({ label: categoryName(directory), collapsed: true, items });
  }
  return sidebar;
}

function redirectHtml(destination, anchors = {}) {
  const safe = destination.replaceAll('&', '&amp;').replaceAll('"', '&quot;');
  const canonical = new URL(safe.split('#', 1)[0], siteUrl).href;
  const anchorMap = JSON.stringify(anchors).replaceAll('<', '\\u003c');
  return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="robots" content="noindex"><link rel="canonical" href="${canonical}"><script>
    const target = new URL(${JSON.stringify(destination)}, location.origin);
    if (target.origin === location.origin) {
      target.search = location.search;
      const anchors = ${anchorMap};
      let fragment = location.hash.slice(1);
      try { fragment = decodeURIComponent(fragment); } catch { /* Keep the original fragment. */ }
      target.hash ||= Object.hasOwn(anchors, fragment) ? anchors[fragment] : location.hash;
    }
    location.replace(target);
  </script><meta http-equiv="refresh" content="0;url=${safe}"><title>页面已迁移</title></head><body><a href="${safe}">打开页面</a></body></html>`;
}

export function oldSitePaths({ documents, assets }) {
  const redirects = new Map([
    ['tags/index.html', '/all-articles/'],
    ['all-categories.html', '/all-articles/'],
    ['all-categories/index.html', '/all-articles/'],
    ['博客维护说明/index.html', `${repoUrl}/blob/master/AGENTS.md`],
    ['博客维护说明.html', `${repoUrl}/blob/master/AGENTS.md`],
  ].map(([filename, destination]) => [filename, redirectHtml(destination)]));
  for (const [filename, data] of documents) {
    const html = filename.replace(/\.md$/i, '.html');
    if (data.redirectTo !== undefined) {
      const target = documents.get(data.redirectTo);
      if (data.draft !== true || !target || target.draft === true) {
        throw new Error(`Invalid article redirect: ${filename} → ${data.redirectTo}`);
      }
      const redirect = redirectHtml(docPath(data.redirectTo), data.redirectAnchors);
      redirects.set(`${docSlug(filename)}/index.html`, redirect);
      redirects.set(html, redirect);
    } else if (data.draft !== true && filename !== '404.md' && filename !== 'index.md') {
      redirects.set(html, redirectHtml(docPath(filename)));
    }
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
          const redirect = redirects.get(filename) ?? redirects.get(`${filename.replace(/\/$/, '')}/index.html`);
          if (redirect) {
            response.setHeader('Content-Type', 'text/html; charset=utf-8');
            return response.end(request.method === 'HEAD' ? undefined : redirect);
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
        for (const [filename, redirect] of redirects) {
          const target = join(output, filename);
          if (existsSync(target)) throw new Error(`Legacy URL conflicts with generated page: ${urlPath(filename)}`);
          await mkdir(dirname(target), { recursive: true });
          await writeFile(target, redirect);
        }
      },
    },
  };
}
