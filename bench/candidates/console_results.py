"""Явные гистограммы консольных измерений поверх неизменной v34."""
import re
from urllib.parse import urlsplit

from lxml import etree, html

from .service_residue import extract as previous
from .keyboard_chords import repair_markup
from .text_tables import safe
from ..html_structure import SKIP, choose_main, choose_editorial_main, decode
from ..publication_body import bind

VERSION = 'clean-v35-console-results-candidate'
HEADER = re.compile(r'([A-Za-zµμ][A-Za-z0-9_µμ/.-]*)\s*:\s*count\s+distribution')
ROW = re.compile(r'(\d+)\s*->\s*(\d+)\s*:\s*(\d+)\s*(\|[ \t*]*\|)')
PROMPT = re.compile(r'(?:~#|\$|[A-Za-z0-9_.@:/~-]+[#$>])\s+\S.*')
STATUS = re.compile(r'Tracing [^\n]+\.\.\. Hit Ctrl-C to end\.')
COUNTERS = ('recovered_console_result_blocks', 'preserved_console_histograms',
            'separated_console_commands', 'console_results_review_required',
            'unresolved_console_results')


def parse(value):
    """Весь блок: необязательная команда/статус, затем только полные таблицы.

    Не распознаёт программы по ключевым словам. Неизвестная строка или
    неполная таблица отменяет преобразование всего блока.
    """
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    command = status = None
    if lines and PROMPT.fullmatch(lines[0]):
        command = lines.pop(0)
    if lines and STATUS.fullmatch(lines[0]):
        status = lines.pop(0)
    tables = []
    for line in lines:
        header = HEADER.fullmatch(line)
        if header:
            if tables and not tables[-1][1]:
                return None
            tables.append((header[1], []))
            continue
        row = ROW.fullmatch(line)
        if not tables or not row:
            return None
        low, high = row[1].lstrip('0') or '0', row[2].lstrip('0') or '0'
        if (len(low), low) > (len(high), high):
            return None
        tables[-1][1].append((row[1] + ' -> ' + row[2], row[3], row[4]))
    if not tables or not tables[-1][1]:
        return None
    return command, status, tables


def pre_text(node):
    """Только текст/явные переводы строк; язык программы не переопределяем."""
    if not safe(node) or set(node.attrib) - {'class'}:
        return None
    if set(node.get('class', '').split()) - {'language-console', 'language-text', 'console', 'output'}:
        return None
    if len(node) == 1 and node[0].tag == 'code' and not (node.text or '').strip() and not (node[0].tail or '').strip():
        return pre_text(node[0])
    if any(c.tag != 'br' or c.attrib or len(c) or c.text for c in node):
        return None
    return (node.text or '') + ''.join('\n' + (c.tail or '') for c in node)


def repair(main):
    counts = dict.fromkeys(COUNTERS, 0)
    if main is None or not safe(main) or main.tag in SKIP | {'pre', 'code'}:
        return counts
    for node in list(main.xpath('.//pre')):
        parents = []
        for parent in node.iterancestors():
            if parent is main:
                break
            parents.append(parent)
        if any(n.tag in SKIP | {'pre', 'code', 'q'} or not safe(n) for n in parents):
            continue
        if 'distribution' not in node.text_content():
            continue
        value = pre_text(node)
        result = parse(value) if value is not None else None
        if result is None:
            counts['unresolved_console_results'] += 1
            continue
        command, status, tables = result
        replacement = html.Element('div')
        if command:
            etree.SubElement(replacement, 'pre').text = command
        if status:
            etree.SubElement(replacement, 'p').text = status
        for units, rows in tables:
            table = etree.SubElement(replacement, 'table')
            header = etree.SubElement(table, 'tr')
            for label in (units, 'count', 'distribution'):
                etree.SubElement(header, 'th').text = label
            for values in rows:
                row = etree.SubElement(table, 'tr')
                for cell in values:
                    etree.SubElement(row, 'td').text = cell
        replacement.tail = node.tail
        node.getparent().replace(node, replacement)
        counts['recovered_console_result_blocks'] += 1
        counts['preserved_console_histograms'] += len(tables)
        counts['separated_console_commands'] += bool(command)
    counts['console_results_review_required'] = counts['recovered_console_result_blocks']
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
            or any(n.tag in SKIP | {'pre', 'code', 'q'} or not safe(n) for n in main.iterancestors())):
        return before, metadata | empty | dict(clean_version=VERSION)
    counts = repair(main)
    if not counts['recovered_console_result_blocks']:
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    expected = before.code_blocks - counts['recovered_console_result_blocks'] + counts['separated_console_commands']
    if after.get('extraction_method') != method or clean.code_blocks != expected:
        return before, metadata | empty | dict(unresolved_console_results=1, clean_version=VERSION)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
