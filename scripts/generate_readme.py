#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
自动生成 README.md 的文章索引、首页文章列表、文章归档和系列篇首目录。

用法：
  python scripts/generate_readme.py                    # 生成所有索引
  python scripts/generate_readme.py --target readme
  python scripts/generate_readme.py --target all-articles
  python scripts/generate_readme.py --target archive-by-year
  python scripts/generate_readme.py --target archive-by-tag
  python scripts/generate_readme.py --target home
  python scripts/generate_readme.py --target series    # 仅同步系列篇首目录
  python scripts/generate_readme.py --target both      # readme + all-articles
  python scripts/generate_readme.py --target all       # 所有索引
  python scripts/generate_readme.py --check            # 检查现有索引，不写文件
"""

import argparse
import json
import os
import re
from pathlib import Path
from collections import defaultdict
from datetime import date, datetime
from html import escape
from itertools import chain, groupby
from typing import NamedTuple
from urllib.parse import quote, unquote

import yaml
from front_matter import load_front_matter
from series_nav import render_series

# ──────────────────────────────────────────────
CATEGORY_NAMES = json.loads(
    (Path(__file__).resolve().parents[1] / 'site/categories.json').read_text(encoding='utf-8')
)


class Article(NamedTuple):
    title: str
    display_date: str
    docs_path: str
    published_date: date | None
    tags: tuple[str, ...]


# ──────────────────────────────────────────────
# front matter 解析
# ──────────────────────────────────────────────

def extract_front_matter(text):
    if not text.startswith('---'):
        return None
    lines = text.splitlines()
    if not lines or lines[0].strip() != '---':
        return None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == '---':
            return '\n'.join(lines[1:idx])
    return ''


def parse_front_matter(filepath, content):
    front_matter = extract_front_matter(content)
    if front_matter is None:
        return None
    if front_matter == '':
        raise ValueError('front matter 已开始但没有结束分隔符 ---')
    try:
        data = load_front_matter(front_matter)
    except yaml.MarkedYAMLError as e:
        line = getattr(getattr(e, 'problem_mark', None), 'line', None)
        col = getattr(getattr(e, 'problem_mark', None), 'column', None)
        line_info = f' (line {line + 2}, col {col + 1})' if line is not None and col is not None else ''
        message = getattr(e, 'problem', None) or str(e)
        raise ValueError(f'front matter YAML 解析失败{line_info}: {message}') from e
    if data is not None and not isinstance(data, dict):
        raise ValueError('front matter 顶层必须是键值对象')
    return data or {}


# ──────────────────────────────────────────────
# 文章信息提取
# ──────────────────────────────────────────────

def parse_published_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.strip()).date()
        except ValueError:
            return None
    return None


def article_tags(value):
    values = [value] if isinstance(value, str) else value
    if not isinstance(values, list):
        return ()
    return tuple(dict.fromkeys(tag.strip() for tag in values if isinstance(tag, str) and tag.strip()))


def get_article_info(filepath):
    """返回文章信息 dict 或 None（需跳过）"""
    try:
        content = Path(filepath).read_text(encoding='utf-8')
    except Exception as e:
        print(f'warning: cannot read {filepath}: {e}')
        return None

    try:
        fm = parse_front_matter(filepath, content)
    except ValueError as e:
        print(f'warning: skip {filepath}: {e}')
        return None

    title = None
    date = None
    raw_date = None
    is_draft = False

    if fm is not None:
        raw_title = fm.get('title')
        raw_date = fm.get('date')
        is_draft = fm.get('draft') is True

        if raw_title is not None:
            title = str(raw_title).strip()
        if raw_date is not None:
            date = str(raw_date).strip()

    if not title:
        m = re.search(r'title:\s*["\']?([^"\'\n]+)["\']?', content)
        if m:
            title = m.group(1).strip()
    if not date:
        m = re.search(r'date:\s*["\']?([^"\'\n]+)["\']?', content)
        if m:
            date = m.group(1).strip()
    if not title:
        title = Path(filepath).stem
    if not date:
        date = datetime.fromtimestamp(os.path.getmtime(filepath)).strftime('%Y-%m-%d')

    return {
        'title': title,
        'date': date,
        'published_date': parse_published_date(raw_date),
        'is_draft': is_draft,
        'tags': article_tags((fm or {}).get('tags')),
    }


# ──────────────────────────────────────────────
# 扫描 docs/
# ──────────────────────────────────────────────

def scan_docs():
    """返回按栏目目录分组的文章，以及跳过的文章和草稿。"""
    docs_dir = Path('docs').resolve()
    repo_root = docs_dir.parent
    articles = defaultdict(list)
    skipped_files = []
    skipped_draft_files = []

    if not docs_dir.exists():
        print(f'error: {docs_dir} does not exist')
        return articles, skipped_files, skipped_draft_files

    for category_dir in sorted(docs_dir.iterdir(), key=lambda path: path.name):
        if not category_dir.is_dir() or category_dir.name.startswith('.'):
            continue
        dir_name = category_dir.name
        for md_file in sorted(category_dir.glob('*.md'), key=lambda path: path.name):
            if md_file.name == 'index.md' or md_file.name.startswith(('.', '_')):
                continue
            info = get_article_info(md_file)
            if info is None:
                skipped_files.append(str(md_file.relative_to(repo_root)).replace('\\', '/'))
                continue
            if info['is_draft']:
                skipped_draft_files.append(str(md_file.relative_to(repo_root)).replace('\\', '/'))
                continue

            title = info['title']
            date = info['date']

            docs_path = md_file.relative_to(docs_dir).as_posix().replace(' ', '%20')

            entry = Article(title, date, docs_path, info['published_date'], info['tags'])
            articles[dir_name].append(entry)

    return articles, skipped_files, skipped_draft_files


def archive_columns(articles):
    return sorted((CATEGORY_NAMES.get(directory, directory), directory) for directory in articles)


# ──────────────────────────────────────────────
# README
# ──────────────────────────────────────────────

def generate_readme_section(articles):
    lines = [
        '## \U0001f4da 完整文章索引',
        '',
        '[按栏目浏览全部文章](docs/all-articles.md) · [按年份浏览](docs/archive-by-year.md) · '
        '[按标签浏览](docs/archive-by-tag.md)',
        '',
    ]
    lines.extend(f'- [{category}](docs/all-articles.md#category-{quote(directory, safe="")})'
                 for category, directory in archive_columns(articles))
    return '\n'.join(lines)


def render_readme(content, new_section):
    start_marker = '## \U0001f4da 完整文章索引'
    end_marker = '## \U0001f3d7\ufe0f 仓库定位'
    start_idx = content.find(start_marker)
    end_idx = content.find(end_marker)
    if start_idx == -1:
        raise SystemExit('README.md is missing the article index heading')

    if end_idx == -1 or end_idx < start_idx:
        # 如果 README 里没有后续“仓库定位”分节，则替换到文件末尾
        return content[:start_idx] + new_section + '\n'
    return content[:start_idx] + new_section + '\n\n' + content[end_idx:]


# ──────────────────────────────────────────────
# 文章归档
# ──────────────────────────────────────────────

def generate_all_articles_page(articles):
    lines = [
        '---',
        'title: "文章归档"',
        'date: "2026-03-23"',
        'comments: false',
        '---',
        '',
        '# 文章归档',
        '',
        '**按栏目** · [按年份](archive-by-year.md) · [按标签](archive-by-tag.md)',
        '',
        f'按栏目浏览全部 {sum(map(len, articles.values()))} 篇文章。每个栏目按发布日期从新到旧排列。',
        '',
    ]
    for category, directory in archive_columns(articles):
        items = articles[directory]
        lines.extend([f'<a id="category-{escape(directory)}"></a>', '', f'## {category}', ''])
        for article in sorted(items, key=lambda item: item.display_date, reverse=True):
            lines.append(f'- **{article.display_date}** - [{article.title}]({article.docs_path})')
        lines.append('')
    return '\n'.join(lines)


def newest_first(articles):
    def sort_key(article):
        day = article.published_date.toordinal() if article.published_date else 0
        return -day, unquote(article.docs_path)

    return sorted(chain.from_iterable(articles.values()), key=sort_key)


def archive_sections(articles):
    sections = groupby(newest_first(articles), key=lambda item: item.published_date and item.published_date.year)
    return [
        (f'{year:04d}' if year is not None else '未标注年份', list(items))
        for year, items in sections
    ]


def generate_year_archive_page(articles):
    sections = archive_sections(articles)
    lines = [
        '---',
        'title: "文章归档 · 按年份"',
        'comments: false',
        'pagefind: false',
        'tableOfContents: false',
        'prev: false',
        'next: false',
        '---',
        '',
        '# 文章归档 · 按年份',
        '',
        '[按栏目](all-articles.md) · **按年份** · [按标签](archive-by-tag.md)',
        '',
        f'共 {sum(len(items) for _, items in sections)} 篇文章。',
        '',
    ]
    lines.extend(f'- [{year}（{len(items)} 篇）](#{year})' for year, items in sections)
    if sections:
        lines.append('')
    for year, items in sections:
        lines.extend([f'## {year}', ''])
        lines.extend(f'- [{article.title}]({article.docs_path})' for article in items)
        lines.append('')
    return '\n'.join(lines)


def tag_sections(articles):
    sections = defaultdict(list)
    for article in newest_first(articles):
        for tag in article.tags:
            sections[tag].append(article)
    return sorted(sections.items(), key=lambda section: (-len(section[1]), section[0].casefold(), section[0]))


def tag_anchor(tag):
    # Preserve readable ASCII tags and escape other UTF-8 bytes, including underscores.
    escaped = re.sub(rb'[^A-Za-z0-9-]', lambda match: b'_' + match[0].hex().encode('ascii'), tag.encode('utf-8'))
    return 'tag-' + escaped.decode('ascii')


def markdown_tag(tag):
    text = escape(' '.join(tag.splitlines()), quote=False)
    return re.sub(r'([\\`*_\[\]~#])', r'\\\1', text)


def generate_tag_archive_page(articles):
    sections = tag_sections(articles)
    lines = [
        '---',
        'title: "文章归档 · 按标签"',
        'comments: false',
        'pagefind: false',
        'tableOfContents: false',
        'prev: false',
        'next: false',
        '---',
        '',
        '# 文章归档 · 按标签',
        '',
        '[按栏目](all-articles.md) · [按年份](archive-by-year.md) · **按标签**',
        '',
        f'共 {len(sections)} 个标签。',
        '',
    ]
    lines.extend(f'- [{markdown_tag(tag)}（{len(items)} 篇）](#{tag_anchor(tag)})' for tag, items in sections)
    if sections:
        lines.append('')
    for tag, items in sections:
        lines.extend([f'<a id="{tag_anchor(tag)}"></a>', '', f'## {markdown_tag(tag)}（{len(items)} 篇）', ''])
        lines.extend(f'- [{article.title}]({article.docs_path})' for article in items)
        lines.append('')
    return '\n'.join(lines)


# ──────────────────────────────────────────────
# 首页
# ──────────────────────────────────────────────

HOME_CONFIG = Path('site/home.json')


def read_home_config():
    try:
        config = json.loads(HOME_CONFIG.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ValueError(f'{HOME_CONFIG}: {error}') from error
    if not isinstance(config, dict):
        raise ValueError(f'{HOME_CONFIG}: expected a JSON object')
    return config


def home_article_lists(articles):
    paths = read_home_config().get('pinned')
    if not isinstance(paths, list) or any(not isinstance(path, str) for path in paths):
        raise ValueError(f'{HOME_CONFIG}: "pinned" must be a list of Markdown paths relative to docs/')

    ordered = newest_first(articles)
    by_path = {unquote(article.docs_path): article for article in ordered}
    pinned = {}
    for path in paths:
        if path in pinned:
            raise ValueError(f'{HOME_CONFIG}: duplicate pinned article: {path}')
        if path not in by_path:
            raise ValueError(f'{HOME_CONFIG}: pinned path must point to a published article: {path}')
        pinned[path] = by_path[path]

    pinned_articles = list(pinned.values())
    pinned_links = {article.docs_path for article in pinned_articles}
    recent = [
        article for article in ordered
        if article.published_date and article.docs_path not in pinned_links
    ][:12]
    return pinned_articles, recent


def featured_tags(articles):
    tags = read_home_config().get('featuredTags', [])
    if not isinstance(tags, list) or any(not isinstance(tag, str) for tag in tags):
        raise ValueError(f'{HOME_CONFIG}: "featuredTags" must be a list of tag names')
    counts = {tag: len(entries) for tag, entries in tag_sections(articles)}
    return [(tag, counts[tag]) for tag in dict.fromkeys(tags) if tag in counts]


def render_home(content, articles):
    before, start, after_start = content.partition('<!-- home-articles:start -->')
    _, end, after = after_start.partition('<!-- home-articles:end -->')
    if not start or not end:
        raise ValueError('docs/index.md is missing the home-articles markers')

    pinned, recent = home_article_lists(articles)
    lines = []
    for position, article in enumerate(pinned + recent):
        title = f'**置顶** {article.title}' if position < len(pinned) else article.title
        line = f'- [{title}]({article.docs_path})'
        if article.published_date:
            published = article.published_date.isoformat()
            line += f' <time datetime="{published}">{published}</time>'
        lines.append(line)
    if lines:
        lines.append('')
    lines.append('[查看全部文章](archive-by-year.md)')
    lines.extend(['', '<!-- home-tags:start -->', ''])
    tags = featured_tags(articles)
    if tags:
        lines.extend(['## 按标签浏览', ''])
        lines.extend(
            f'- [{markdown_tag(tag)}（{count}）](archive-by-tag.md#{tag_anchor(tag)})' for tag, count in tags
        )
        lines.append('')
    lines.extend(['[查看全部标签](archive-by-tag.md)', '', '<!-- home-tags:end -->'])
    return before + start + '\n\n' + '\n'.join(lines) + '\n\n' + end + after


# ──────────────────────────────────────────────
# main
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='检查索引是否与正式文章一致，不写文件')
    parser.add_argument(
        '--target',
        choices=['readme', 'all-articles', 'archive-by-year', 'archive-by-tag', 'home', 'series', 'both', 'all'],
        default='all',
        help='选择要生成的目标（both=readme+all-articles，all=所有索引）',
    )
    args = parser.parse_args()

    print('scanning docs/...')
    articles, skipped_files, skipped_draft_files = scan_docs()

    if not articles:
        print('warning: no articles found')
    else:
        total = sum(len(items) for items in articles.values())
        print(f'found {total} articles in {len(articles)} columns')

    if skipped_files:
        print(f'warning: skipped {len(skipped_files)} file(s) due to invalid front matter')
        for path in skipped_files:
            print(f'warning: skipped file: {path}')
        if args.check:
            raise SystemExit('Fix the skipped Markdown files before checking the indexes.')

    if skipped_draft_files:
        print(f'info: skipped {len(skipped_draft_files)} draft file(s)')
        for path in skipped_draft_files:
            print(f'info: skipped draft file: {path}')

    outputs = {}
    if args.target in ('readme', 'both', 'all'):
        readme = Path('README.md')
        outputs[readme] = render_readme(readme.read_text(encoding='utf-8'), generate_readme_section(articles))
    if args.target in ('all-articles', 'both', 'all'):
        outputs[Path('docs/all-articles.md')] = generate_all_articles_page(articles)
    if args.target in ('archive-by-year', 'all'):
        outputs[Path('docs/archive-by-year.md')] = generate_year_archive_page(articles)
    if args.target in ('archive-by-tag', 'all'):
        outputs[Path('docs/archive-by-tag.md')] = generate_tag_archive_page(articles)
    if args.target in ('home', 'all'):
        home = Path('docs/index.md')
        try:
            outputs[home] = render_home(home.read_text(encoding='utf-8'), articles)
        except ValueError as error:
            raise SystemExit(str(error)) from error

    if args.target in ('series', 'all'):
        try:
            outputs.update(render_series(chain.from_iterable(articles.values())))
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise SystemExit(str(error)) from error

    stale = []
    for path, expected in outputs.items():
        if path.is_file() and path.read_text(encoding='utf-8') == expected:
            continue
        if args.check:
            stale.append(path.as_posix())
        else:
            path.write_text(expected, encoding='utf-8', newline='\n')
            print(f'{path.as_posix()} updated')
    if stale:
        raise SystemExit('Stale indexes: ' + ', '.join(stale) + '. Run python scripts/generate_readme.py --target all.')
    if args.check:
        print(f'Checked {len(outputs)} up-to-date indexes.')


if __name__ == '__main__':
    main()
