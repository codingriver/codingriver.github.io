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
YEAR_ARCHIVE = '/archive-by-year/'
TAG_ARCHIVE = '/archive-by-tag/'
LEGACY_INDEXES = ('/all-categories/', '/all-categories.html', '/tags/')
REVISION = re.compile(r'[0-9a-f]{40}')


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.links = []
        self.home_tag_links = []
        self.jump_links = []
        self.sections = {}
        self.section = None
        self.ids = set()
        self.article_divs = 0
        self.in_home_tags = False
        self.has_article_content = False
        self.revision = None
        self.canonical = None
        self.refresh = None
        self.pagefind = False
        self.feed(source)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if attrs.get('id'):
            self.ids.add(attrs['id'])
        if 'data-pagefind-body' in attrs:
            self.pagefind = True
        if tag == 'meta' and attrs.get('name') == 'blog-revision':
            self.revision = attrs.get('content')
        if tag == 'meta' and (attrs.get('http-equiv') or '').lower() == 'refresh':
            self.refresh = (attrs.get('content') or '').partition('url=')[2]
        if tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonical = attrs.get('href')
        if tag == 'div' and (self.article_divs or 'sl-markdown-content' in (attrs.get('class') or '').split()):
            self.article_divs += 1
            self.has_article_content = True
        if tag == 'aside' and 'blog-home-tags' in (attrs.get('class') or '').split():
            self.in_home_tags = True
        if tag == 'h2' and self.article_divs and attrs.get('id'):
            self.section = attrs['id']
            self.sections[self.section] = []
        if tag == 'a' and self.article_divs:
            href = unquote(attrs.get('href') or '')
            if self.in_home_tags:
                self.home_tag_links.append(href)
            elif href.startswith('/') and not href.startswith('//'):
                self.links.append(href)
                if self.section is not None:
                    self.sections[self.section].append(href)
            elif href.startswith('#') and self.section is None:
                self.jump_links.append(href[1:])

    def handle_endtag(self, tag):
        if tag == 'div' and self.article_divs:
            self.article_divs -= 1
        if tag == 'aside':
            self.in_home_tags = False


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


def check_pages(home, index, archive, tags):
    require(home.has_article_content, 'Home: missing article feed')
    require(home.links.count(YEAR_ARCHIVE) == 1, 'Home: missing or duplicate year archive link')
    require('/tags/' not in home.links, 'Home: links to the retired tag index')
    require(home.home_tag_links.count(TAG_ARCHIVE) == 1, 'Home: missing or duplicate tag archive link')
    valid_tag_links = {f'{TAG_ARCHIVE}#{anchor}' for anchor in tags.sections} | {TAG_ARCHIVE}
    require(set(home.home_tag_links) <= valid_tag_links,
            'Home: a featured tag links to an unknown tag section')
    require(index.has_article_content and bool(index.links), 'All articles: missing the article index')
    require(archive.has_article_content, 'Year archive: missing article archive')
    require(index.links.count(YEAR_ARCHIVE) == 1, 'All articles: missing or duplicate year view link')
    require(archive.links.count(ARTICLE_INDEX) == 1, 'Year archive: missing or duplicate column view link')
    require(not archive.pagefind, 'Year archive: included in Pagefind')
    require(archive.jump_links == list(archive.sections), 'Year archive: mismatched year jumps and headings')
    require(tags.has_article_content, 'Tag archive: missing archive content')
    require(index.links.count(TAG_ARCHIVE) == 1, 'All articles: missing or duplicate tag view link')
    require(archive.links.count(TAG_ARCHIVE) == 1, 'Year archive: missing or duplicate tag view link')
    require(tags.links[:2] == [ARTICLE_INDEX, YEAR_ARCHIVE], 'Tag archive: missing archive view links')
    require(not tags.pagefind, 'Tag archive: included in Pagefind')
    require(tags.jump_links == list(tags.sections), 'Tag archive: mismatched tag jumps and headings')
    columns = {anchor for anchor in index.ids if anchor.startswith('category-')}
    require(bool(columns), 'All articles: missing column anchors')
    return columns


def check_redirect(page, route, destination=ARTICLE_INDEX):
    require(unquote(page.refresh or '') == destination and unquote(urlsplit(page.canonical or '').path) == destination,
            f'{route}: expected a redirect to {destination}')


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
    from generate_readme import (
        archive_sections, featured_tags, home_article_lists, parse_front_matter, scan_docs, tag_anchor, tag_sections,
    )

    groups, skipped, drafts = scan_docs()
    require(not skipped, 'Markdown scan skipped: ' + ', '.join(skipped))
    records = [record for group in groups.values() for record in group]
    articles = {article_route(record.docs_path) for record in records}
    require(len(articles) == len(records), 'Multiple source articles share the same output route')
    column_ids = {f'category-{directory}' for directory in groups}
    files = {path.relative_to(args.dist).as_posix() for path in args.dist.rglob('*.html')}

    def read(route):
        target = route.lstrip('/')
        if route.endswith('/'):
            target += 'index.html'
        require(target in files, f'Build output missing: {route}')
        return Page((args.dist / target).read_text(encoding='utf-8'))

    pages = {route: read(route) for route in ('/', ARTICLE_INDEX, YEAR_ARCHIVE, TAG_ARCHIVE)}
    home, index, archive, tags = pages.values()
    for route, page in pages.items():
        if args.revision:
            require(page.revision == args.revision, f'{route}: build revision mismatch')
    check_entries(check_pages(home, index, archive, tags), column_ids, 'Column archive anchors')
    pinned, recent = home_article_lists(groups)
    expected_feed_links = [article_route(article.docs_path) for article in pinned + recent]
    require(home.links == expected_feed_links + [YEAR_ARCHIVE], 'Home: incorrect article feed or link order')
    expected_tag_links = [f'{TAG_ARCHIVE}#{tag_anchor(tag)}' for tag, _ in featured_tags(groups)]
    require(home.home_tag_links == expected_tag_links + [TAG_ARCHIVE], 'Home: incorrect featured tags or link order')
    check_entries([link for link in index.links if link not in (YEAR_ARCHIVE, TAG_ARCHIVE)], articles, 'All articles')
    check_entries([link for link in archive.links if link not in (ARTICLE_INDEX, TAG_ARCHIVE)], articles, 'Year archive')
    expected_sections = [
        (year, [article_route(entry.docs_path) for entry in entries])
        for year, entries in archive_sections(groups)
    ]
    require(list(archive.sections.items()) == expected_sections, 'Year archive: incorrect grouping or article order')
    expected_tags = [
        (tag_anchor(tag), [article_route(entry.docs_path) for entry in entries])
        for tag, entries in tag_sections(groups)
    ]
    require(list(tags.sections.items()) == expected_tags, 'Tag archive: incorrect grouping or article order')
    for route in articles:
        require(route.lstrip('/') + 'index.html' in files, f'Article output missing: {route}')
    redirects = 0
    for filename in drafts:
        source = Path(filename)
        data = parse_front_matter(source, source.read_text(encoding='utf-8'))
        route = article_route(filename[5:])
        if 'redirectTo' not in data:
            require(route.lstrip('/') + 'index.html' not in files, f'Draft was published: {filename}')
            continue
        destination = article_route(data['redirectTo'])
        require(destination in articles, f'Article redirect target is not published: {filename}')
        for legacy in (route, route.rstrip('/') + '.html'):
            check_redirect(read(legacy), legacy, destination)
            redirects += 1
    for route in LEGACY_INDEXES:
        check_redirect(read(route), route)
    print(f'Checked {len(articles)} articles across three archive views, {len(expected_sections)} year sections, '
          f'{len(expected_tags)} tag sections, '
          f'{len(column_ids)} column anchors, {len(LEGACY_INDEXES)} legacy index URLs and {redirects} article redirects.')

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

        pages = ('/', ARTICLE_INDEX, YEAR_ARCHIVE, TAG_ARCHIVE, *manifest.get('sample', []))
        checked = {}
        for route in pages:
            page = read(route)
            require(page.revision == args.revision, f'{route}: expected {args.revision}, got {page.revision}')
            require(page.has_article_content, f'{route}: missing page content')
            checked[route] = page
        index, archive, tags = checked[ARTICLE_INDEX], checked[YEAR_ARCHIVE], checked[TAG_ARCHIVE]
        columns = check_pages(checked['/'], index, archive, tags)
        column_articles = [link for link in index.links if link not in (YEAR_ARCHIVE, TAG_ARCHIVE)]
        year_articles = [link for link in archive.links if link not in (ARTICLE_INDEX, TAG_ARCHIVE)]
        article_routes = set(column_articles)
        check_entries(year_articles, article_routes, 'Year archive')
        for anchor, entries in tags.sections.items():
            require(bool(entries) and set(entries) <= article_routes and len(entries) == len(set(entries)),
                    f'Tag archive: invalid article links under {anchor}')
        if 'columns' in manifest:
            require(len(columns) == manifest['columns'], 'All articles: incorrect column anchor count')
        if 'articles' in manifest:
            require(len(set(column_articles)) == len(column_articles) == manifest['articles'],
                    'All articles: incorrect article count')
        for route in LEGACY_INDEXES:
            check_redirect(read(route), route)
        print(f'Live revision {args.revision[:12]} passed: {len(pages)} pages and {len(LEGACY_INDEXES)} legacy index URLs.')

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
