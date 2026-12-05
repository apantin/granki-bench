"""Редакционное представление с точным именем автора поверх неизменной v43."""
import re
from urllib.parse import urlsplit

from lxml import html

from .blog_residue import extract as previous, only_removed_labels
from .keyboard_chords import repair_markup
from .publication_cleanup import normalized
from .publisher_roles import plain
from ..html_structure import choose_main, decode

VERSION = 'clean-v44-bound-introductions-candidate'
COUNTERS = ('removed_bound_editorial_introductions',
            'unresolved_bound_editorial_introductions')
ROLES = r'(?:юрист|создатель|(?:диджитал-)?рекрутер)'
BLOCKS = {'p', 'h1', 'h2', 'h3', 'h4', 'blockquote', 'pre', 'table', 'ul', 'ol'}


def introduction(main, author):
    if not author or (main.text or '').strip():
        return None
    blocks = [n for n in main.iterdescendants()
              if n.tag in BLOCKS and n.text_content().strip()]
    if not blocks or blocks[0].tag != 'p':
        return None
    node = blocks[0]
    text, name = normalized(node.text_content()), normalized(author)
    marker = re.search(r'\b(?:рассказал[аи]?|написал[аи]?|составил[аи]?)\b', text)
    if marker is None or not re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text[:marker.start()]):
        return None
    prefix = text[:marker.start()].strip()
    if not (re.match(ROLES + r'\b', prefix)
            or prefix.startswith(name + ',') and re.search(r'\b' + ROLES + r'\b', prefix[len(name):])):
        return None
    return node


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    counts = dict.fromkeys(COUNTERS, 0)
    result = metadata | counts | dict(clean_version=VERSION)
    if (urlsplit(url).hostname or '').removeprefix('www.') != 'netology.ru':
        return before, result
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    main, method = choose_main(tree, 'netology.ru')
    if main is None or method != 'class:entry-content' or method != metadata.get('extraction_method'):
        return before, result
    node = introduction(main, metadata.get('author'))
    if node is None:
        return before, result
    label = ' '.join(node.text_content().split())
    if (not plain(node) or 'нетологи' not in normalized(label)
            or any(a.tag in {'blockquote', 'q', 'pre', 'code', 'table', 'figure', 'aside'}
                   for a in node.iterancestors() if a is not main)
            or re.search(r'[.!?…]\s+\S', label.rstrip('.!?…'))):
        return before, result | dict(unresolved_bound_editorial_introductions=1)
    node.drop_tree()
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    if (any(after.get(k) != metadata.get(k) for k in ['extraction_method', 'author', 'author_method', 'title', 'date'])
            or clean.code_blocks != before.code_blocks
            or not only_removed_labels(before.raw, clean.raw, [label])):
        return before, result | dict(unresolved_bound_editorial_introductions=1)
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(removed_bound_editorial_introductions=1, clean_version=VERSION)
