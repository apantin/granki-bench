"""Явные числовые результаты в комментариях: таблица данных плюс скрытая программа."""
from copy import deepcopy
import re
from urllib.parse import urlsplit

from lxml import etree, html

from .rendered_data import extract as previous
from .mixed_blocks import target, typed_program, LEXICAL_SPANS
from .console_results import pre_text
from .keyboard_chords import repair_markup
from .text_tables import safe
from ..html_structure import SKIP, choose_main, choose_editorial_main, decode
from ..publication_body import bind

VERSION = 'clean-v39-comment-results-candidate'
COUNTERS = ('recovered_commented_result_blocks', 'preserved_commented_results',
            'unwrapped_commented_result_tables', 'unresolved_commented_results',
            'comment_results_review_required')
TYPE = (r'(?:unsigned(?:\s+(?:char|short|int|long(?:\s+long)?))?|'
        r'signed(?:\s+(?:char|short|int|long(?:\s+long)?))?|'
        r'char|short|int|long(?:\s+long)?|u?int(?:8|16|32|64)_t|'
        r'intptr_t|uintptr_t|size_t|ptrdiff_t)')
NAME = r'[A-Za-z_][A-Za-z0-9_]*'
INTEGER = r'[+-]?(?:0[xX][0-9A-Fa-f]+|\d+)'
DECL = re.compile(r'(?P<statement>(?P<type>' + TYPE + r')\s+(?P<name>' + NAME + r')\s*=\s*(?P<expr>[^;]+);)')
RESULT = re.compile(DECL.pattern + r'\s*//\s*(?P<result>' + INTEGER + r')')
TOKEN = re.compile(r'0[xX][0-9A-Fa-f]+|\d+|' + NAME + r'|[-+*/%()]')
HEADERS = {'// результат:', '// результаты:', '// result:', '// results:'}
HEADER_SUFFIX = re.compile(r'//\s*(?:результат|результаты|result|results):\s*$', re.I)
PRE_CLASSES = {'prettyprint', 'code', 'language-c', 'language-cpp', 'lang-c', 'lang-cpp'}


def result_text(node):
    clone = deepcopy(node)
    for n in clone.iter():
        if (not safe(n) or n.get('style') or n.get('hidden') is not None
                or n.get('aria-hidden') == 'true' or set(n.attrib) - {'class'}):
            return None
        classes = {x.casefold() for x in n.get('class', '').split()}
        if n.tag in {'pre', 'code'}:
            if classes - PRE_CLASSES:
                return None
        elif n.tag == 'span':
            if classes - (LEXICAL_SPANS | {'comment'}):
                return None
        elif n.tag != 'br' or n.attrib or n.text or len(n):
            return None
        if 'class' in n.attrib:
            del n.attrib['class']
    for n in list(clone.xpath('.//span')):
        n.drop_tag()
    return pre_text(clone)


def expression(value, names):
    """Только форма арифметики/целочисленных cast, без вычисления выражения."""
    if any(x in value for x in ['++', '--', '//', '/*', '*/']):
        return False
    tokens = TOKEN.findall(value)
    if ''.join(tokens) != re.sub(r'\s+', '', value):
        return False
    operand, depth = True, 0
    for i, token in enumerate(tokens):
        if token == '(':
            if not operand:
                return False
            depth += 1
        elif token == ')':
            if operand or depth == 0:
                return False
            depth -= 1
        elif token in {'+', '-', '*', '/', '%'}:
            if operand and token not in {'+', '-'}:
                return False
            operand = True
        else:
            if not operand:
                return False
            if re.fullmatch(NAME, token):
                if i + 1 < len(tokens) and tokens[i + 1] == '(':
                    if not re.fullmatch(TYPE, token):
                        return False
                    continue
                if token not in names:
                    return False
            operand = False
    return bool(tokens) and not operand and depth == 0


def parse(value):
    if any(x in value for x in ['"', "'", '`', '/*', '*/', '{', '}']):
        return None
    lines = []
    for line in (line.strip() for line in value.splitlines() if line.strip()):
        header = HEADER_SUFFIX.search(line)
        if header is not None:
            prefix = line[:header.start()].strip()
            if prefix:
                lines.append(prefix)
            lines.append('// results:')
        else:
            lines.append(line)
    headers = [i for i, line in enumerate(lines) if line.casefold() in HEADERS]
    if len(headers) != 1 or headers[0] == 0:
        return None
    first = headers[0];names = set()
    for line in lines[:first]:
        match = DECL.fullmatch(line)
        if not match or not re.fullmatch(INTEGER, match['expr'].strip()) or match['name'] in names:
            return None
        names.add(match['name'])
    result = []
    for line in lines[first + 1:]:
        match = RESULT.fullmatch(line)
        if not match or match['name'] in names or not expression(match['expr'], names):
            return None
        names.add(match['name'])
        result.append((match['statement'], match['result']))
    return result if len(result) >= 2 else None


def repair(main):
    counts = dict.fromkeys(COUNTERS, 0)
    if not safe(main) or main.get('style') or typed_program(main) or main.tag in SKIP | {'pre', 'code', 'q'}:
        return counts
    for node in list(main.xpath('.//pre')):
        container = target(node, main)
        if container is None or any(n.get('hidden') is not None or n.get('aria-hidden') == 'true' for n in [node, *node.iterancestors()]):
            continue
        value = result_text(node)
        result = parse(value) if value is not None else None
        if result is None:
            if any(HEADER_SUFFIX.search(line) for line in node.text_content().splitlines()):
                counts['unresolved_commented_results'] += 1
            continue
        replacement = html.Element('div')
        etree.SubElement(replacement, 'pre').text = value  # Вся программа остаётся программой.
        table = etree.SubElement(replacement, 'table')
        header = etree.SubElement(table, 'tr')
        for label in ('Statement', 'Reported result'):
            etree.SubElement(header, 'th').text = label
        for statement, reported in result:
            row = etree.SubElement(table, 'tr')
            etree.SubElement(row, 'td').text = statement.replace('-', '−')
            etree.SubElement(row, 'td').text = reported
        replacement.tail = container.tail
        container.getparent().replace(container, replacement)
        counts['recovered_commented_result_blocks'] += 1
        counts['preserved_commented_results'] += len(result)
        counts['unwrapped_commented_result_tables'] += container is not node
    counts['comment_results_review_required'] = counts['recovered_commented_result_blocks'] + counts['unresolved_commented_results']
    return counts


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed);host = (urlsplit(url).hostname or '').removeprefix('www.')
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
    counts = repair(main)
    if not counts['recovered_commented_result_blocks']:
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    if after.get('extraction_method') != method or clean.code_blocks != before.code_blocks:
        return before, metadata | empty | dict(unresolved_commented_results=1, comment_results_review_required=1, clean_version=VERSION)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
