"""Сохраняет явно введённое короткое сообщение об ошибке поверх v41."""
import re
from urllib.parse import urlsplit

from lxml import html

from .struck_text import extract as previous
from .console_results import pre_text, PROMPT
from .text_tables import safe
from .keyboard_chords import repair_markup
from ..cleaning import extracted_text
from ..html_structure import SKIP, choose_main, choose_editorial_main, decode, code_table_blocks
from ..publication_body import bind

VERSION = 'clean-v42-diagnostic-outputs-candidate'
COUNTERS = ('recovered_diagnostic_messages', 'unresolved_diagnostic_messages',
            'diagnostic_messages_review_required')
INTRO = re.compile(r'(?:сообщени[а-яё]*\s+об\s+ошибк[а-яё]*|error\s+message)[:.!]?\s*$', re.I)
DIAGNOSTIC = re.compile(r'\b(?:error|exception|unexpected|ошибка|исключение)\b', re.I)
PROGRAM = re.compile(
    r'^(?:[#;]|//|--|(?:if|for|while|return|echo|print|raise|throw|class|public|def|'
    r'const|let|var|function|assert|except|try|pass|import|from|elif|else|switch|case|'
    r'break|continue|do|goto|call|set)\b|[A-Za-z_$][\w.$]*\s*\()', re.I)
EXCLUDED = (SKIP - {'table'}) | {'q'}


def opaque(node):
    return (node.tag in EXCLUDED or not safe(node) or node.get('style')
            or node.get('hidden') is not None or node.get('aria-hidden') == 'true')


def message(node):
    """Только одна диагностическая строка; язык программы не переопределяем."""
    value = pre_text(node)
    if value is None:
        return None
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    if len(lines) != 1:
        return None
    text = lines[0]
    if (not DIAGNOSTIC.search(text) or PROGRAM.search(text)
            or PROMPT.fullmatch(text) or re.search(r'[={}；;]', text)):
        return None
    return text


def repair(main):
    messages = []
    unresolved = 0
    for node in list(main.xpath('.//pre')):
        parents = [node, *node.iterancestors()]
        inside = parents[:parents.index(main) + 1]
        if any(opaque(n) for n in inside):
            continue
        before = node.xpath('preceding::p[1]')
        if (not before or main not in before[0].iterancestors()
                or not INTRO.search(' '.join(before[0].text_content().split()))):
            continue
        context = [before[0], *before[0].iterancestors()]
        if any(opaque(n) for n in context[:context.index(main) + 1]):
            continue
        text = message(node)
        if text is None:
            unresolved += 1
            continue
        tables = [n for n in inside if n.tag == 'table']
        target = node
        if tables:
            if len(tables) != 1:
                unresolved += 1
                continue
            wrapper = tables[0]
            if (code_table_blocks(wrapper) != [node]
                    or set(wrapper.attrib) - {'class', 'width'}
                    or set(wrapper.get('class', '').split()) != {'code'}
                    or any(n.tag not in {'table', 'tbody', 'tr', 'td', 'pre', 'br'}
                           or not safe(n)
                           or set(n.attrib) - ({'class', 'width'} if n is wrapper else set())
                           for n in wrapper.iter())):
                unresolved += 1
                continue
            target = wrapper
        replacement = html.Element('p')
        replacement.text = text
        replacement.tail = target.tail
        target.getparent().replace(target, replacement)
        messages.append(text)
    return messages, unresolved


def preserves_other_text(before, after, messages):
    """После вычитания новых сообщений слова и порядок должны быть прежними."""
    for field in ['raw', 'norm']:
        old, new = getattr(before, field), getattr(after, field)
        additions = messages if field == 'raw' else [extracted_text(t).norm for t in messages]
        if len(set(additions)) != len(additions):
            return False
        for text in additions:
            if not text or text in old or new.count(text) != 1:
                return False
            new = new.replace(text, '')
        if ' '.join(new.replace('[КОД]', '').split()) != ' '.join(old.replace('[КОД]', '').split()):
            return False
    return True


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    empty = dict.fromkeys(COUNTERS, 0) | dict(clean_version=VERSION)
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
    if (main is None or method != metadata.get('extraction_method')
            or any(opaque(n) for n in [main, *main.iterancestors()])):
        return before, metadata | empty
    messages, unresolved = repair(main)
    if not messages:
        return before, metadata | empty | dict(unresolved_diagnostic_messages=unresolved)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    if (clean.code_blocks != before.code_blocks - len(messages)
            or not preserves_other_text(before, clean, messages)
            or any(after.get(k) != metadata.get(k)
                   for k in ['extraction_method', 'author', 'author_method', 'title', 'date'])):
        return before, metadata | empty | dict(unresolved_diagnostic_messages=len(messages) + unresolved)
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | dict(recovered_diagnostic_messages=len(messages),
                               unresolved_diagnostic_messages=unresolved,
                               diagnostic_messages_review_required=len(messages), clean_version=VERSION)
