import { spawnSync } from 'node:child_process';

const commitsByFile = new Map();
const sentinel = 'BLOG-GIT-COMMIT';
const result = spawnSync('git', [
  '-c', 'core.quotepath=false', 'log', `--format=%x00${sentinel}%x00%aI%x00%an%x00`,
  '--name-only', '-z', '--', 'docs',
], { cwd: process.cwd(), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024 });

if (result.status === 0) {
  const records = result.stdout.split('\0');
  let date;
  let author;
  for (let index = 0; index < records.length; index++) {
    const field = records[index].replace(/^\n+/, '');
    if (field === sentinel) {
      date = records[++index];
      author = records[++index];
    } else if (date && field.startsWith('docs/') && field.endsWith('.md')) {
      const info = commitsByFile.get(field) ?? { updated: date, created: date, authors: new Set() };
      info.created = date;
      if (author) info.authors.add(author);
      commitsByFile.set(field, info);
    }
  }
}

export function getArticleHistory(filename) {
  return commitsByFile.get(filename);
}
