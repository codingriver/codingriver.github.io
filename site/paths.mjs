export const siteTitle = '王国庆的博客';
export const siteUrl = 'https://codingriver.github.io';
export const repoUrl = 'https://github.com/codingriver/codingriver.github.io';

export function docSlug(filename) {
  const path = filename.replaceAll('\\', '/').replace(/\.md$/i, '');
  return path.replace(/\/index$/, '').normalize();
}

export function urlPath(filename) {
  return `/${filename.split('/').map(encodeURIComponent).join('/')}`;
}

export function docPath(filename) {
  const slug = docSlug(filename);
  return slug === 'index' ? '/' : `${urlPath(slug)}/`;
}
