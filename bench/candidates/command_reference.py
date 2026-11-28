"""Авторский справочник команд в подсвеченном блоке, отдельно от программы."""
import re
from urllib.parse import urlsplit

from lxml import html

from .formatted_code import extract as previous
from .keyboard_chords import repair_markup
from .technical_markup import highlighted_listing, visible
from ..habr_body import safe
from ..html_structure import decode
from ..publication_body import bind

VERSION = 'clean-v26-command-reference-candidate'
IDENTIFIER = r'[A-Za-z_][A-Za-z0-9_-]*'
PARAMETER = r'<' + IDENTIFIER + r'>'
ARGUMENT = r'(?:' + PARAMETER + r'|\[(?:' + PARAMETER + r'|[A-Za-z0-9_-]+)\]|\.\.\.)'
COMMAND = re.compile(IDENTIFIER + r'(?:\s+' + ARGUMENT + r')*')
CHOICES = re.compile(PARAMETER + r'\s*:=\s*\[' + IDENTIFIER + r'(?:\|' + IDENTIFIER + r')+\]')
CONTEXT = re.compile(r'\b(?:набор|список|описание|синтаксис|справочник)\s+(?:команд|параметров|аргументов)\b', re.I)
OUTPUT = re.compile(r'\b(?:вывод\w*|вывед\w*|распечата\w*|результат\w*|сообщени\w*)\b', re.I)
LITERAL_CLASSES = {'comment', 'string', 'c', 'c1', 'cm', 's', 's1', 's2'}


def reference_lines(lines):
    """Целый справочник: заголовки и определения, без выбирания отдельных строк."""
    commands = []; descriptions = []; current = False; parameters = False
    for line in lines:
        value = line.strip()
        if not value:
            continue
        if not line[0].isspace():
            if not COMMAND.fullmatch(value) or commands and not current:
                return False
            commands.append(value.split()[0]); descriptions.append(0); current = False
            parameters |= bool(re.search(PARAMETER, value))
        elif not commands:
            return False
        elif CHOICES.fullmatch(value):
            continue
        elif (len(re.findall(r'\b[А-Яа-яЁё]{2,}\b', value)) >= 2
              and not re.search(r'[{};`\"\'#]|//|/\*|\*/', value)
              and not re.search(r'(?<!:)=(?!=)|=>|<<|>>', value)):
            descriptions[-1] += 1; current = True
        else:
            return False
    return len(set(commands)) >= 2 and parameters and current and all(descriptions)


def repair(main):
    counts = dict(preserved_command_reference_blocks=0, preserved_command_reference_lines=0,
                  command_reference_review_required=0, unresolved_command_reference_blocks=0)
    if main is None:
        return counts
    for node in list(main.xpath('.//code')):
        before = node.getprevious()
        if not visible(node, main, code=True) or before is None or before.tag != 'p':
            continue
        context = ' '.join(before.text_content().replace('\xad', '').split())
        if not CONTEXT.search(context) or OUTPUT.search(context):
            continue
        if (not highlighted_listing(node) or not safe(node) or not safe(before)
                or set(node.attrib) - {'class', 'id'}
                or any(set(n.attrib) - {'class'} or n.tag == 'br'
                       or LITERAL_CLASSES.intersection(n.get('class', '').split())
                       for n in node.iterdescendants())):
            counts['unresolved_command_reference_blocks'] += 1
            continue
        lines = [line.text_content().replace('\xa0', ' ') for line in node[0]]
        if not reference_lines(lines):
            counts['unresolved_command_reference_blocks'] += 1
            continue
        node.tag = 'div'; node.attrib.clear(); node.text = None; node[:] = []
        for line in lines:
            if line.strip():
                paragraph = html.Element('p'); paragraph.text = line.strip(); node.append(paragraph)
        counts['preserved_command_reference_blocks'] += 1
        counts['preserved_command_reference_lines'] += len(node)
    counts['command_reference_review_required'] = counts['preserved_command_reference_blocks']
    return counts


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    counts = repair(None)
    if host != 'xakep.ru':
        return before, metadata | counts | dict(clean_version=VERSION)
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed); publication = bind(tree, host)
    counts = repair(publication['main'] if publication is not None else None)
    if not counts['preserved_command_reference_blocks']:
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    after.update({key: metadata[key] for key in ['author', 'author_method', 'title', 'date'] if key in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
