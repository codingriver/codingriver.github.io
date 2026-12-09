#!/usr/bin/env python3
"""Check the generated article indexes and smoke-test a deployed version."""

import argparse
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
from time import sleep
from unicodedata import normalize
from urllib.error import URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen


ARTICLE_INDEX = '/all-articles/'
LEGACY_INDEXES = ('/all-categories/', '/all-categories.html')
REVISION = re.compile(r'[0-9a-f]{40}')


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.links = []
        self.ids = set()
        self.article_divs = 0
        self.has_article_content = False
        self.revision = None
        self.canonical = None
        self.refresh = None
        self.feed(source)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if attrs.get('id'):
            self.ids.add(attrs['id'])
        if tag == 'meta' and attrs.get('name') == 'blog-revision':
            self.revision = attrs.get('content')
        if tag == 'meta' and (attrs.get('http-equiv') or '').lower() == 'refresh':
            self.refresh = (attrs.get('content') or '').partition('url=')[2]
        if tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonical = attrs.get('href')
        if tag == 'div' and (self.article_divs or 'sl-markdown-content' in (attrs.get('class') or '').split()):
            self.article_divs += 1
            self.has_article_content = True
        if tag == 'a' and self.article_divs:
            href = attrs.get('href') or ''
            if href.startswith('/') and not href.startswith('//'):
                self.links.append(unquote(href))

    def handle_endtag(self, tag):
        if tag == 'div' and self.article_divs:
            self.article_divs -= 1


def require(condition, message):
    if not condition:
        raise ValueError(message)


def article_route(filename):
    return '/' + normalize('NFC', unquote(filename).removesuffix('.md')) + '/'


def check_entries(actual, expected, label):
    counts = Counter(actual)
    for description, entries in (
        ('missing', expected - counts.keys()),
        ('unexpected', counts.keys() - expected),
        ('duplicate', {entry for entry, count in counts.items() if count > 1}),
    ):
        if entries:
            raise ValueError(f'{label}: {description} entries: ' + ', '.join(sorted(entries)[:8]))


def check_pages(home, index):
    require(home.has_article_content, 'Home: missing column directory content')
    require(ARTICLE_INDEX in home.links, 'Home: missing the all-articles link')
    require('/tags/' in home.links, 'Home: missing the tags link')
    require(index.has_article_content and bool(index.links), 'All articles: missing the article index')
    columns = [urlsplit(link).fragment for link in home.links if link.startswith(ARTICLE_INDEX + '#category-')]
    require(bool(columns), 'Home: missing column links')
    for fragment in columns:
        require(fragment in index.ids, f'All articles: missing column anchor #{fragment}')
    return columns


def check_redirect(page, route):
    require(page.refresh == ARTICLE_INDEX and urlsplit(page.canonical or '').path == ARTICLE_INDEX,
            f'{route}: expected a redirect to {ARTICLE_INDEX}')


def changed_article_sample(previous, revision, articles):
    if not REVISION.fullmatch(previous or '') or not revision or not previous.strip('0'):
        return []
    diff = subprocess.run(
        ['git', 'diff', '--name-only', '-z', '--diff-filter=AMR', previous, revision, '--', 'docs/'],
        capture_output=True, encoding='utf-8', check=False,
    )
    if diff.returncode:
        print('Previous revision unavailable; using the standard release pages for the live check.')
        return []
    return [
        route for path in diff.stdout.split('\0')
        if path.startswith('docs/') and (route := article_route(path[5:])) in articles
    ][:5]


def check_build(args):
    from generate_readme import scan_docs

    groups, skipped, drafts = scan_docs()
    require(not skipped, 'Markdown scan skipped: ' + ', '.join(skipped))
    records = [record for group in groups.values() for record in group]
    articles = {article_route(filename) for _, _, _, filename, _ in records}
    require(len(articles) == len(records), 'Multiple source articles share the same output route')
    directories = {record[4] for record in records}
    column_ids = {f'category-{directory}' for directory in directories if (Path('docs') / directory / 'index.md').is_file()}
    files = {path.relative_to(args.dist).as_posix() for path in args.dist.rglob('*.html')}

    def read(route):
        target = route.lstrip('/')
        if route.endswith('/'):
            target += 'index.html'
        require(target in files, f'Build output missing: {route}')
        return Page((args.dist / target).read_text(encoding='utf-8'))

    home, index, tags = read('/'), read(ARTICLE_INDEX), read('/tags/')
    for route, page in (('/', home), (ARTICLE_INDEX, index), ('/tags/', tags)):
        if args.revision:
            require(page.revision == args.revision, f'{route}: build revision mismatch')
    require(tags.has_article_content, 'Tags: missing page content')
    check_entries(check_pages(home, index), column_ids, 'Home columns')
    check_entries(index.links, articles, 'All articles')
    for route in articles:
        require(route.lstrip('/') + 'index.html' in files, f'Article output missing: {route}')
    for filename in drafts:
        require(article_route(filename[5:]).lstrip('/') + 'index.html' not in files, f'Draft was published: {filename}')
    for route in LEGACY_INDEXES:
        check_redirect(read(route), route)
    print(f'Checked {len(articles)} article routes, {len(column_ids)} column links and both legacy index URLs.')

    if args.github_output:
        manifest = {'articles': len(articles), 'columns': len(column_ids),
                    'sample': changed_article_sample(args.previous_revision, args.revision, articles)}
        with args.github_output.open('a', encoding='utf-8') as output:
            output.write('manifest=' + json.dumps(manifest, separators=(',', ':')) + '\n')


def check_live(args):
    manifest = json.loads(args.manifest) if args.manifest else {}

    def check_release(attempt):
        def read(route):
            require(route.startswith('/') and not route.startswith('//'), f'Invalid smoke-check route: {route}')
            url = args.url.rstrip('/') + quote(route) + f'?blog-check={args.revision}-{attempt}'
            request = Request(url, headers={'User-Agent': 'codingriver-release-check', 'Cache-Control': 'no-cache'})
            with urlopen(request, timeout=10) as response:
                return Page(response.read().decode('utf-8'))

        pages = ('/', ARTICLE_INDEX, '/tags/', *manifest.get('sample', []))
        checked = {}
        for route in pages:
            page = read(route)
            require(page.revision == args.revision, f'{route}: expected {args.revision}, got {page.revision}')
            require(page.has_article_content, f'{route}: missing page content')
            checked[route] = page
        columns = check_pages(checked['/'], checked[ARTICLE_INDEX])
        if 'columns' in manifest:
            require(len(set(columns)) == len(columns) == manifest['columns'], 'Home: incorrect column count')
        if 'articles' in manifest:
            links = checked[ARTICLE_INDEX].links
            require(len(set(links)) == len(links) == manifest['articles'], 'All articles: incorrect article count')
        for route in LEGACY_INDEXES:
            check_redirect(read(route), route)
        print(f'Live revision {args.revision[:12]} passed: {len(pages)} pages and both legacy index URLs.')

    for attempt in range(1, 7):
        try:
            check_release(attempt)
            return
        except (ValueError, URLError, TimeoutError) as error:
            if attempt == 6:
                raise SystemExit(f'Live check failed: {error}') from error
            print(f'Live check {attempt}/6: {error}. Retrying in 10 seconds.', flush=True)
            sleep(10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    build = commands.add_parser('build', help='Verify indexes and routes in the build output')
    build.add_argument('--dist', type=Path, default=Path('dist'))
    build.add_argument('--revision')
    build.add_argument('--previous-revision')
    build.add_argument('--github-output', type=Path)
    live = commands.add_parser('live', help='Verify the expected revision on the public site')
    live.add_argument('--url', required=True)
    live.add_argument('--revision', required=True)
    live.add_argument('--manifest')
    args = parser.parse_args()
    if args.revision and not REVISION.fullmatch(args.revision):
        parser.error('--revision must be a full 40-character Git commit SHA')
    try:
        if args.command == 'build':
            check_build(args)
        else:
            check_live(args)
    except (OSError, ValueError) as error:
        raise SystemExit(f'Site check failed: {error}') from error


if __name__ == '__main__':
    main()
