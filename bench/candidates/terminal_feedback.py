"""Удаление доказанной терминальной UI-панели поверх неизменной v63."""
from dataclasses import replace
import re
from urllib.parse import urlsplit

from lxml import html

from . import caption_entities as parent
from .caption_credits import only_removed
from .caption_tables import primary_scope
from .keyboard_chords import repair_markup
from .native_service_repairs import destination
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import decode

VERSION = 'clean-v64-terminal-feedback-candidate'
RECOVERY_FLAGS = (*parent.RECOVERY_FLAGS, 'unresolved_terminal_feedback')
COUNTERS = ('removed_terminal_feedback_panels',)
INLINE = {'span', 'strong', 'b', 'em', 'i', 'br'}


def panel_parts(node, main, url):
    """Нативная роль и простой макет; словарь содержания не определяет удаление."""
    if (node.tag != 'div' or node.getparent() is not main or node.getnext() is not None
            or not {'panel', 'feedback_button'} <= set(node.get('class', '').split())
            or (node.tail or '').strip() or not parent.active(node, main)):
        return None
    if any(n.tag in {'blockquote', 'q', 'cite', 'pre', 'code'}
           for n in node.iterancestors()):
        return None
    nodes = list(node.iter())
    if any(n.tag not in INLINE | {'div', 'p', 'a'} or not safe(n)
           or not parent.active(n, main) for n in nodes):
        return None
    paragraphs, links = node.xpath('.//p'), node.xpath('.//a')
    if len(paragraphs) != 1 or len(links) != 1:
        return None
    paragraph, link = paragraphs[0], links[0]
    if ('button' not in link.get('class', '').split()
            or destination(link.get('href', ''), url) is None
            or any(n.tag not in INLINE for n in paragraph.iterdescendants())
            or any(n.tag not in INLINE for n in link.iterdescendants())
            or link in paragraph.iterdescendants()):
        return None
    description = parent.canonical(paragraph.text_content())
    label = parent.canonical(link.text_content())
    # Обёртки не должны добавлять ни слов, ни знаков; порядок тоже значим.
    if (not description or not label
            or ''.join(node.text_content().split()) != ''.join((description + label).split())):
        return None
    return description, label


def cut_suffix(text, parts):
    # Меняется только доказанный терминальный участок, все предшествующие
    # символы и порядок остаются. Различаться могут межблочные пробелы.
    pattern = r'\s+'.join(re.escape(v) for v in ' '.join(parts).split()) + r'\s*\Z'
    match = re.search(pattern, text)
    if match is None or match.start() == 0 or not text[match.start() - 1].isspace():
        return None
    after = text[:match.start()].rstrip()
    return after if after and only_removed(text, after, parts) else None


def recover(content, url, before, metadata):
    if metadata.get('clean_version') != parent.VERSION:
        raise ValueError('Терминальная панель требует результата v63')
    counts = dict.fromkeys(COUNTERS, 0) | dict(
        clean_version=VERSION, unresolved_terminal_feedback=0)
    if (any(metadata.get(k) for k in parent.RECOVERY_FLAGS)
            or (urlsplit(url).hostname or '').removeprefix('www.') != 'journal.tinkoff.ru'):
        return before, metadata | counts
    tree = html.fromstring(repair_markup(decode(content))[0])
    main, method = primary_scope(tree, url)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts
    node = main[-1] if len(main) else None
    parts = panel_parts(node, main, url) if node is not None else None
    if parts is None:
        return before, metadata | counts
    raw = cut_suffix(before.raw, parts)
    normalized = [typography(v).replace('\u00ad', '') for v in parts]
    norm = cut_suffix(before.norm, normalized)
    if raw is None or norm is None:
        return before, metadata | counts | dict(unresolved_terminal_feedback=1)
    return (replace(before, raw=raw, norm=norm), metadata | counts
            | dict(removed_terminal_feedback_panels=1))


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *parent.extract(content, url))
