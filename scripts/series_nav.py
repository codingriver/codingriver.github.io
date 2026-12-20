"""把分卷目录写入 GitHub 和公开站共用的 Markdown。"""

import json
import re
from pathlib import Path
from urllib.parse import unquote

START = '<!-- series-nav:start -->'
END = '<!-- series-nav:end -->'


def insert_navigation(path, text, navigation):
    block = f'{START}\n\n{navigation}\n\n{END}'
    if START not in text and END not in text:
        # 新文章可省略正文一级标题。保留标题下已有的兼容锚点。
        header = re.match(r'---\n.*?\n---\n\n*(?:# [^\n]*\n\n*)?(?:<a id="[^"]+"></a>\n\n*)*', text, re.S)
        if not header:
            raise ValueError(f'{path}: 无法定位文章开头')
        return header.group().rstrip('\n') + '\n\n' + block + '\n\n' + text[header.end():]

    before, _, rest = text.partition(START)
    old, end, after = rest.partition(END)
    if text.count(START) != 1 or text.count(END) != 1 or not end:
        raise ValueError(f'{path}: series-nav 标记缺失、重复或顺序错误')
    if any(line.strip() and not line.startswith('>') for line in old.splitlines()):
        raise ValueError(f'{path}: 目录标记之间包含非引用正文，请核对标记位置')
    return before + block + after


def chapter_list(chapters, files, current=None):
    for chapter in chapters:
        key = chapter['number']
        label = f"{key}　{chapter['title']}"
        if key == current:
            yield f"> - **{label} · {chapter['goal']}（当前篇）**"
        else:
            yield f"> - [{label}]({files[key]}) · {chapter['goal']}"


def overview(config, files, order):
    intro, volumes = config['intro'], config['volumes']
    complete = next((v['download'] for v in reversed(volumes) if v.get('download')), None)
    links = ['[阅读导论正文](#intro)']
    if config.get('repository'):
        links.append(f"[开源仓库]({config['repository']})")
    if complete:
        links.append(f'[下载完整工程]({complete})')
    if intro.get('skills'):
        links.append(f"[下载公共 Skill]({intro['skills']})")
    lines = [
        f"> **{config['title']} · 系列总目录**", '>',
        f"> {intro['summary']}", '>',
        f"> **共 {len(volumes)} 卷 · {len(order)} 篇文章**", '>',
        '> ' + ' · '.join(links), '>',
        '> **导论**',
        f"> - **00　{intro['title']} · {intro['goal']}（当前篇）**",
    ]
    for volume in volumes:
        lines.extend(['>', f"> **{volume['title']}**"])
        lines.extend(chapter_list(volume['chapters'], files))
    lines.extend(['>', f'> [运行本篇实验](#lab) · [下一篇]({files[order[1]]})'])
    return lines


def volume_navigation(config, volume, files, order, index):
    part, _, topic = volume['title'].partition('　')
    heading = f"> **{config['title']} · {part}**"
    if topic:
        heading += f"　**{topic}**"
    references = [f"[00　{config['intro']['title']} · 全系列目录]({files['00']}#series)"]
    if config.get('repository'):
        references.append(f"[开源仓库]({config['repository']})")
    lines = [
        heading, '>',
        '> ' + ' · '.join(references), '>',
        f"> {volume['summary']}", '>',
    ]
    lines.extend(chapter_list(volume['chapters'], files, order[index]))
    lines.extend(['>', f"> **阅读建议**　{volume['reading']}"])
    previous = files[order[index - 1]] + ('#intro' if index == 1 else '')
    links = [f'[上一篇]({previous})']
    if index + 1 < len(order):
        links.append(f'[下一篇]({files[order[index + 1]]})')
    if volume.get('download'):
        links.append(f"[下载示例工程]({volume['download']})")
    lines.extend(['>', '> ' + ' · '.join(links)])
    return lines


def render_series(articles):
    articles = {article.docs_path for article in articles}
    outputs = {}
    for conf_path in sorted(Path('site').glob('*-series.json')):
        try:
            config = json.loads(conf_path.read_text(encoding='utf-8'))
            rendered = render_config(config, articles)
            if outputs.keys() & rendered.keys():
                raise ValueError('同一篇文章不能同时登记在多个系列')
            outputs.update(rendered)
        except (KeyError, TypeError, ValueError, OSError) as error:
            raise ValueError(f'{conf_path}: {error}') from error
    return outputs


def render_config(config, articles):
    volumes = config['volumes']
    directory = config.get('directory', 'ai-programming')
    root = Path('docs') / directory
    files = {}
    if not volumes or any(not volume['chapters'] for volume in volumes):
        raise ValueError('每卷至少需要一篇正式文章')
    chapters = [chapter for volume in volumes for chapter in volume['chapters']]
    order = ['00'] + [chapter['number'] for chapter in chapters]
    if order != [f'{i:02d}' for i in range(len(order))]:
        raise ValueError('00 为导论，分卷篇目从 01 起按编号递增排列，不能重复')
    if 'file' in config['intro']:
        for number, chapter in zip(order, [config['intro'], *chapters]):
            filename = chapter['file']
            if not re.fullmatch(r'[^/\\]+\.md', filename) or f'{directory}/{filename}' not in articles:
                raise ValueError(f'找不到正式文章 {number}: {directory}/{filename}')
            files[number] = filename
        if len(set(files.values())) != len(files):
            raise ValueError('同一篇文章重复登记')
    else:
        for article in sorted(articles):
            match = re.fullmatch(rf'{re.escape(directory)}/([0-9]{{2}})-[^/]+\.md', article)
            if match:
                number = match[1]
                if number in files:
                    raise ValueError(f'重复的文章编号 {number}: {files[number]}, {article}')
                files[number] = article.split('/', 1)[1]
    if set(order) != files.keys():
        missing = set(order) - files.keys()
        extra = files.keys() - set(order)
        raise ValueError(f'找不到正式文章 {sorted(missing)}，未登记的文章 {sorted(extra)}')

    if config['intro'].get('skills') and not (root / config['intro']['skills']).is_file():
        raise ValueError(f"公共技能合集不存在: {config['intro']['skills']}")
    for volume in volumes:
        download = volume.get('download')
        if download and not (root / download).is_file():
            raise ValueError(f'示例工程不存在: {download}')

    outputs = {}
    by_number = {c['number']: volume for volume in volumes for c in volume['chapters']}
    for index, number in enumerate(order):
        path = root / unquote(files[number])
        text = path.read_text(encoding='utf-8')
        if number == '00':
            for anchor in ('series', 'intro', 'lab'):
                if text.count(f'<a id="{anchor}"></a>') != 1:
                    raise ValueError(f'{path}: 请保留唯一的 #{anchor} 锚点')
            lines = overview(config, files, order)
        else:
            lines = volume_navigation(config, by_number[number], files, order, index)
        outputs[path] = insert_navigation(path, text, '\n'.join(lines))
    return outputs
