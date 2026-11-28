"""Отдельный кандидат: границы прозы и кода без изменения прежних очисток."""
import re
from urllib.parse import urlsplit

from lxml import html

from .blogspot_uniform import extract as previous
from .keyboard_chords import repair_markup
from ..habr_body import safe
from ..html_structure import choose_editorial_main, choose_main, decode
from ..publication_body import bind

VERSION = 'clean-v24-code-boundaries-candidate'
BLOCKED = {'pre', 'code', 'blockquote', 'figure', 'aside', 'nav', 'footer', 'table'}


def visible(node, main):
    for parent in node.iterancestors():
        if parent is main:
            return True
        if parent.tag in BLOCKED:
            return False
    return False


def prose_group(value):
    """Кандидат предложения; не доказательство его автора или смысла."""
    return (bool(re.fullmatch(r'[А-ЯЁ][А-Яа-яЁёA-Za-z0-9\s.,:!?—–-]*[.!?:]', value))
            and len(re.findall(r'\b[А-Яа-яЁё]{2,}\b', value)) >= 2)


def split_code(node, main):
    # Именно тот standalone-code, который прежний Habr-обработчик маскирует.
    before, after = node.getprevious(), node.getnext()
    if (node.getparent() is not main or node.attrib or not safe(node)
            or before is None or after is None or before.tag != 'br' or after.tag != 'br'
            or (before.tail or '').strip() or (node.tail or '').strip()
            or any(child.tag != 'br' or child.attrib or len(child) for child in node)):
        return 0
    value = (node.text or '') + ''.join('\n' + (child.tail or '') for child in node)
    groups = [part.strip() for part in re.split(r'\n\s*\n', value) if part.strip()]
    kinds = [prose_group(part) for part in groups]
    if not any(kinds) or all(kinds):
        return 0
    # Явная пустая строка отделяет предложение от оставшегося типизированного кода.
    node.tag = 'div'
    node.text = None
    node[:] = []
    for part, prose in zip(groups, kinds):
        if not prose and len(node) and node[-1].tag == 'pre':
            node[-1].text += '\n\n' + part
            continue
        child = html.Element('p' if prose else 'pre')
        child.text = part
        node.append(child)
    return sum(kinds)


def code_cell(table):
    """Одна ячейка с кодом; ни одной подписи или ячейки данных не теряется."""
    rows = table.xpath('./tr|./tbody/tr')
    if (len(rows) != 1 or len(rows[0]) != 1 or rows[0][0].tag != 'td'
            or any(rows[0][0].get(k, '1') != '1' for k in ('rowspan', 'colspan'))):
        return None
    if (any(n.tag not in {'tr', 'tbody'} for n in table)
            or table.xpath('.//table|.//caption|.//th') or not safe(table)
            or ''.join(table.xpath('.//text()[not(ancestor::pre)]')).strip()):
        return None
    blocks = table.xpath('.//pre')
    allowed = {'table', 'tbody', 'tr', 'td', 'div', 'span', 'br', 'pre'}
    if (not blocks or any(not n.text_content().strip() or n.xpath('.//pre') for n in blocks)
            or any(n.tag not in allowed for n in table.iter()
                   if not any(p.tag == 'pre' for p in n.iterancestors()))):
        return None
    return blocks


def repair(main, host):
    counts = dict(recovered_code_prose_groups=0, code_prose_review_required=0,
                  recovered_single_cell_code_tables=0)
    if main is None:
        return counts
    if host == 'habr.com':
        for node in list(main.xpath('.//code')):
            counts['recovered_code_prose_groups'] += split_code(node, main)
    counts['code_prose_review_required'] = counts['recovered_code_prose_groups']
    for node in list(main.xpath('.//table')):
        if not visible(node, main):
            continue
        blocks = code_cell(node)
        if blocks is None:
            continue
        node.tag = 'div'
        node.attrib.clear()
        node.text = None
        node[:] = blocks
        for block in blocks:
            block.tail = None
        counts['recovered_single_cell_code_tables'] += 1
    return counts


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    publication = bind(tree, host)
    if publication is not None:
        main = publication['main']
    else:
        main, _ = choose_main(tree, host)
        if main is None:
            main, _ = choose_editorial_main(tree, host)
    counts = repair(main, host)
    if not any(counts.values()):
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    # Данные шапки и факт восстановления клавиш относятся к исходному HTML.
    after.update({key: metadata[key] for key in ['author', 'author_method', 'title', 'date']
                  if key in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
