"""Диагностические отчёты и доказанные адаптивные дубли поверх неизменной v37."""
from copy import deepcopy
import re
from urllib.parse import urlsplit

from lxml import etree, html

from .mixed_blocks import extract as previous, target
from .console_results import pre_text
from .keyboard_chords import repair_markup
from .text_tables import safe
from ..html_structure import SKIP, choose_main, choose_editorial_main, decode, render, table_grid
from ..publication_body import bind

VERSION = 'clean-v38-rendered-data-candidate'
COUNTERS = ('recovered_hook_output_blocks', 'preserved_hook_output_records',
            'removed_responsive_table_copies', 'removed_responsive_table_items',
            'unresolved_hook_outputs', 'unresolved_responsive_tables',
            'rendered_data_review_required')
HEX = r'[0-9A-Fa-f]{1,16}'
NAME = r'[A-Za-z_][A-Za-z0-9_]*'
PATH = r'(?:[A-Za-z]:\\|\\)(?:[A-Za-z0-9_. -]+\\)*[A-Za-z0-9_.-]+\.(?:sys|dll|exe)'
SDT = re.compile(r'SDT entry [0-9A-Fa-f]+ \(' + NAME + r'\) hooked ' + HEX + ' ' + PATH + r'!')
SHADOW = re.compile(r'Shadow SDT: ' + HEX + r', limit \d+')
SHADOW_ROW = re.compile(r'[A-Za-z_][A-Za-z0-9_]*_sdt\[\d+\] \(' + NAME + r'\) hooked, addr ' + HEX + ' ' + PATH)
JUMP = re.compile(r'\.text ' + PATH + r'\[\d+\] [A-Za-z0-9_.]+!' + NAME + ' ' + HEX + r' \d+ Bytes JMP ' + HEX + ' ' + PATH)
OUTPUT_CLASSES = {'prettyprint', 'language-console', 'language-text', 'console', 'output'}
INLINE = {'a', 'span', 'b', 'strong', 'em', 'i', 'u', 's', 'small', 'abbr', 'br'}


def output_text(node):
    clone = deepcopy(node)
    for child in clone.iter():
        classes = set(child.get('class', '').split())
        if classes - OUTPUT_CLASSES:
            return None
        if classes:
            del child.attrib['class']
    return pre_text(clone)


def hook_output(value):
    """Весь блок одного формата; строки программы, команды и неизвестный хвост запрещены."""
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    if not lines:
        return None
    normalized = [' '.join(line.split()) for line in lines]
    rows = normalized[1:] if SHADOW.fullmatch(normalized[0]) else normalized
    pattern = SHADOW_ROW if len(rows) != len(lines) else SDT if SDT.fullmatch(normalized[0]) else JUMP
    records = 0
    for i, line in enumerate(rows):
        if pattern.fullmatch(line):
            records += 1
        elif line == '...' and 0 < i < len(rows) - 1:
            continue
        else:
            return None
    return (lines, records) if records else None


def visible(node, main):
    for parent in [node, *node.iterancestors()]:
        if (not safe(parent) or parent.tag in SKIP | {'pre', 'code', 'q'}
                or parent.get('style') or parent.get('hidden') is not None
                or parent.get('aria-hidden') == 'true'):
            return False
        if parent is main:
            return True
    return False


def text(node):
    clone = deepcopy(node)
    clone.tag = 'span'  # Сравниваем значение, без Markdown-маркера li/h3.
    return ' '.join(render(clone).split())


def table_style(value):
    """Разрешены только размеры и раскладка; правила видимости не угадываем."""
    for declaration in value.split(';'):
        if not declaration.strip():
            continue
        key, sep, val = declaration.strip().lower().partition(':')
        key, val = key.strip(), val.strip()
        val = re.sub(r'\s*!important\s*$', '', val)
        if not sep or not (key in {'width', 'max-width', 'min-width'} and re.fullmatch(r'\d+(?:\.\d+)?(?:%|px)', val)
                           or key == 'table-layout' and val in {'fixed', 'auto'}
                           or key == 'border-collapse' and val in {'collapse', 'separate'}):
            return False
    return True


def responsive_copy(desktop, mobile, raw):
    if (desktop.tag != 'div' or mobile.tag != 'div'
            or dict(desktop.attrib) != {'class': 'hidemobile-and-tablet'}
            or dict(mobile.attrib) != {'class': 'showmobile-and-tablet'}
            or (desktop.text or '').strip() or (mobile.text or '').strip()
            or any((c.tail or '').strip() for c in [*desktop, *mobile])):
        return None
    tables = desktop.xpath('./table')
    if (len(tables) != 1 or any(n is not tables[0] and n.tag not in {'h2', 'h3', 'h4'} for n in desktop)):
        return None
    table = tables[0]
    allowed = INLINE | {'table', 'thead', 'tbody', 'tr', 'th', 'td', 'p'}
    if any(not isinstance(n.tag, str) or n.tag not in allowed or not safe(n)
           or n.get('hidden') is not None or n.get('aria-hidden') == 'true'
           or n.get('style') and (n.tag not in {'table', 'th', 'td'} or not table_style(n.get('style')))
           for n in table.iter()):
        return None
    grid = table_grid(table)
    # Удаляем альтернативу только если основная таблица действительно была извлечена.
    if grid is None or any(' '.join(line.split()) not in ' '.join(raw.split()) for line in grid.splitlines() if line.strip()):
        return None
    header = table.xpath('./thead/tr')
    rows = table.xpath('./tbody/tr|./tr')
    if (len(header) != 1 or not rows or any(n.tag != 'th' for n in header[0])
            or len(mobile) != 2 * len(header[0])):
        return None
    names = [text(n) for n in header[0]]
    if not all(names) or len(set(names)) != len(names):
        return None
    total = 0
    for col, name in enumerate(names):
        title, values = mobile[2 * col:2 * col + 2]
        if (title.tag not in {'strong', 'b', 'p', 'h2', 'h3', 'h4'}
                or text(title).removesuffix(':') != name or values.tag not in {'ul', 'ol'}
                or (values.text or '').strip()
                or any(n.tag != 'li' or (n.tail or '').strip() for n in values)
                or any(k in values.attrib for k in ['start', 'reversed', 'value'])):
            return None
        for n in [title, values, *title.iterdescendants(), *values.iterdescendants()]:
            if (not isinstance(n.tag, str) or n.tag not in INLINE | {'p', 'h2', 'h3', 'h4', 'ul', 'ol', 'li'}
                    or not safe(n) or n.get('style') or n.get('hidden') is not None
                    or n.get('aria-hidden') == 'true' or n.get('value') is not None
                    or n.tag in {'ul', 'ol'} and n is not values):
                return None
        items = [text(n) for n in values]
        expected = [text(row[col]) for row in rows if text(row[col])]
        if not items or not all(items) or items != expected:
            return None
        total += len(items)
    return total


def repair(main, raw):
    counts = dict.fromkeys(COUNTERS, 0)
    if not visible(main, main):
        return counts
    for node in list(main.xpath('.//pre')):
        container = target(node, main)
        if container is None or any(n.get('hidden') is not None or n.get('aria-hidden') == 'true'
                                    for n in [node, *node.iterancestors()]):
            continue
        value = output_text(node)
        parsed = hook_output(value) if value is not None else None
        if parsed is None:
            if re.search(r'(?:SDT entry |Shadow SDT: |Bytes JMP )', node.text_content()):
                counts['unresolved_hook_outputs'] += 1
            continue
        lines, records = parsed
        replacement = html.Element('div')
        for line in lines:
            etree.SubElement(replacement, 'p').text = line
        replacement.tail = container.tail
        container.getparent().replace(container, replacement)
        counts['recovered_hook_output_blocks'] += 1
        counts['preserved_hook_output_records'] += records
    for desktop in list(main.xpath('.//div[@class="hidemobile-and-tablet"]')):
        mobile = desktop.getnext()
        if mobile is None or mobile.get('class') != 'showmobile-and-tablet':
            continue
        if not visible(desktop, main) or not visible(mobile, main):
            continue
        count = responsive_copy(desktop, mobile, raw)
        if count is None:
            counts['unresolved_responsive_tables'] += 1
            continue
        mobile.drop_tree()  # lxml переносит внешний tail, не съедая продолжение статьи.
        counts['removed_responsive_table_copies'] += 1
        counts['removed_responsive_table_items'] += count
    counts['rendered_data_review_required'] = sum(counts[k] for k in (
        'recovered_hook_output_blocks', 'removed_responsive_table_copies',
        'unresolved_hook_outputs', 'unresolved_responsive_tables'))
    return counts


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    bound = bind(tree, host)
    if bound is not None:
        main, method = bound['main'], bound['method']
    else:
        main, method = choose_main(tree, host)
        if main is None:
            main, method = choose_editorial_main(tree, host)
    empty = dict.fromkeys(COUNTERS, 0)
    if (main is None or method != metadata.get('extraction_method')
            or any(n.tag in SKIP | {'pre', 'code', 'q'} or not safe(n) or n.get('style') for n in main.iterancestors())):
        return before, metadata | empty | dict(clean_version=VERSION)
    counts = repair(main, before.raw)
    if not counts['recovered_hook_output_blocks'] and not counts['removed_responsive_table_copies']:
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    if after.get('extraction_method') != method or clean.code_blocks != before.code_blocks - counts['recovered_hook_output_blocks']:
        return before, metadata | empty | dict(unresolved_hook_outputs=1, rendered_data_review_required=1, clean_version=VERSION)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
