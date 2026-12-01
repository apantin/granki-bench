"""Явные результаты сравнения и поясняющие математические блоки поверх v36."""
from copy import deepcopy
import re
from urllib.parse import urlsplit

from lxml import etree, html

from .informative_blocks import extract as previous
from .console_results import pre_text
from .keyboard_chords import repair_markup
from .text_tables import safe
from ..html_structure import SKIP, choose_main, choose_editorial_main, code_table_blocks, decode
from ..publication_body import bind

VERSION = 'clean-v37-mixed-blocks-candidate'
COUNTERS = ('recovered_mixed_blocks', 'preserved_comparison_results',
            'preserved_explanatory_math_blocks', 'unwrapped_mixed_code_tables',
            'unresolved_mixed_blocks', 'mixed_blocks_review_required')
COMPARISON = re.compile(r'(\d+-bit system):\s*(sizeof\(\s*[A-Za-z_][A-Za-z0-9_.\[\]]*\s*\))\s*=\s*(\d+)')
FORMULA = re.compile(r'[A-Za-z][A-Za-z0-9_]*\s*=\s*([A-Za-z0-9_+*/.,\[\]() \t-]+);')
LEXICAL_SPANS = {'keyword', 'type', 'number', 'operator', 'identifier'}


def typed_program(node):
    classes = [c.casefold() for c in node.get('class', '').split()]
    return any(c in {'code', 'sourcecode', 'syntaxhighlighter', 'highlight', 'highlighttable',
                     'codehilite', 'prettyprint', 'hljs', 'gutter', 'linenos', 'linenums'}
               or c.startswith(('language-', 'lang-', 'code-', 'code_', 'hljs-')) for c in classes)


def block_text(node):
    """Текст/br и нейтральное оформление, без стилей, строковых или цитатных ролей."""
    clone = deepcopy(node)
    for child in list(clone.iterdescendants()):
        if not safe(child):
            return None
        if child.tag == 'br':
            if child.attrib or len(child) or child.text:
                return None
            continue
        if child.tag == 'span':
            if (set(child.attrib) - {'class'}
                    or set(c.casefold() for c in child.get('class', '').split()) - LEXICAL_SPANS):
                return None
        elif child.tag not in {'i', 'em', 'b', 'strong'} or child.attrib:
            return None
    for child in list(clone.iterdescendants()):
        if child.tag != 'br':
            child.drop_tag()
    return pre_text(clone)


def comparison_results(value):
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    first = next((i for i, line in enumerate(lines) if COMPARISON.fullmatch(line)), None)
    if first is None or first == 0:
        return None
    program, suffix = lines[:first], lines[first:]
    # Не разрезаем строковые литералы/комментарии или неизвестный хвост.
    if any(not re.fullmatch(r'[A-Za-z_][^{}\n\'"`]*;', line)
           or any(mark in line for mark in ['//', '/*', '*/']) for line in program):
        return None
    rows = [COMPARISON.fullmatch(line) for line in suffix]
    if (len(rows) < 2 or not all(rows)
            or len({row[1] for row in rows}) != len(rows)
            or len({row[2] for row in rows}) != 1):
        return None
    return '\n'.join(program), [row.groups() for row in rows]


def explanatory_math(value):
    """Целый блок чередующихся пояснений и простых формул, без вызовов программ."""
    if any(marker in value for marker in ['//', '/*', '*/', '"', "'", '«', '»', '`', '++', '--']):
        return None
    groups = []
    for line in (line.strip() for line in value.splitlines() if line.strip()):
        if line.startswith('- '):
            description = line[2:]
            if (groups and not groups[-1][1]
                    or not description.endswith(('.', ':'))
                    or len(re.findall(r'[A-Za-zА-Яа-яЁё]{2,}', description)) < 3
                    or re.search(r'[{}<>#=\'"«»`]|//|/\*|\*/', description)):
                return None
            groups.append((line, []))
        else:
            formula = FORMULA.fullmatch(line)
            if (not groups or formula is None
                    or not re.search(r'[A-Za-z0-9_]', formula[1])
                    or re.search(r'[A-Za-z0-9_]\s*\(', formula[1])):
                return None
            groups[-1][1].append(line)
    return groups if len(groups) >= 2 and all(lines for _, lines in groups) else None


def target(node, main):
    """Разрешает обычный pre и единственную явную одноячеечную code-оболочку."""
    parents = []
    for parent in node.iterancestors():
        if parent is main:
            break
        parents.append(parent)
    else:
        return None
    if not safe(node) or node.get('style'):
        return None
    if any(not safe(n) or n.get('style') or n.tag in (SKIP - {'table'}) | {'pre', 'code', 'q'}
           for n in parents):
        return None
    if any(typed_program(n) and not (n.tag == 'table' and set(n.get('class', '').split()) == {'code'})
           for n in parents):
        return None
    tables = [n for n in parents if n.tag == 'table']
    if not tables:
        return node
    if len(tables) != 1:
        return None
    table = tables[0]
    if (set(table.get('class', '').split()) != {'code'}
            or code_table_blocks(table) != [node]
            or any(n.tag not in {'table', 'tbody', 'tr', 'td', 'pre', 'i', 'em', 'b', 'strong', 'br', 'code', 'span'}
                   for n in table.iter())
            or len(table.xpath('./tr|./tbody/tr')) != 1
            or len(table.xpath('./tr/td|./tbody/tr/td')) != 1
            or any(n.get(k, '1') != '1' for n in table.xpath('.//td') for k in ['rowspan', 'colspan'])):
        return None
    return table


def repair(main):
    counts = dict.fromkeys(COUNTERS, 0)
    if not safe(main) or main.get('style') or typed_program(main) or main.tag in SKIP | {'pre', 'code', 'q'}:
        return counts
    for node in list(main.xpath('.//pre')):
        container = target(node, main)
        if container is None:
            continue
        text = block_text(node)
        if text is None:
            continue
        comparison, math = comparison_results(text), explanatory_math(text)
        if comparison is None and math is None:
            if any(COMPARISON.fullmatch(line.strip()) for line in text.splitlines()) or (
                    re.search(r'^\s*-\s+[А-Яа-яЁёA-Za-z]', text, re.M)
                    and any(FORMULA.fullmatch(line.strip()) for line in text.splitlines())):
                counts['unresolved_mixed_blocks'] += 1
            continue
        replacement = html.Element('div')
        if comparison is not None:
            program, rows = comparison
            etree.SubElement(replacement, 'pre').text = program
            table = etree.SubElement(replacement, 'table')
            header = etree.SubElement(table, 'tr')
            for label in ('Architecture', 'Expression', 'Result'):
                etree.SubElement(header, 'th').text = label
            for values in rows:
                row = etree.SubElement(table, 'tr')
                for value in values:
                    etree.SubElement(row, 'td').text = value
            counts['preserved_comparison_results'] += len(rows)
        else:
            for description, formulas in math:
                etree.SubElement(replacement, 'p').text = description
                for formula in formulas:
                    # Отдельный математический минус не становится прозаическим тире в norm.
                    etree.SubElement(replacement, 'p').text = formula.replace('-', '−')
            counts['preserved_explanatory_math_blocks'] += 1
        replacement.tail = container.tail
        container.getparent().replace(container, replacement)
        counts['recovered_mixed_blocks'] += 1
        counts['unwrapped_mixed_code_tables'] += container is not node
    counts['mixed_blocks_review_required'] = counts['recovered_mixed_blocks'] + counts['unresolved_mixed_blocks']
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
            or any(n.tag in SKIP | {'pre', 'code', 'q'} or not safe(n) or n.get('style')
                   for n in main.iterancestors())):
        return before, metadata | empty | dict(clean_version=VERSION)
    counts = repair(main)
    if not counts['recovered_mixed_blocks']:
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    expected = before.code_blocks - counts['preserved_explanatory_math_blocks']
    if after.get('extraction_method') != method or clean.code_blocks != expected:
        return before, metadata | empty | dict(unresolved_mixed_blocks=1, mixed_blocks_review_required=1,
                                               clean_version=VERSION)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
