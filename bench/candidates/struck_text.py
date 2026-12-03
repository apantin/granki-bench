"""Сохраняет статус нативного зачёркивания, не удаляя авторские слова."""
from urllib.parse import urlsplit

from lxml import html

from .terminal_navigation import extract as previous
from .keyboard_chords import repair_markup
from .text_tables import safe
from ..html_structure import SKIP, choose_main, choose_editorial_main, decode, attributed_quote
from ..publication_body import bind

VERSION = 'clean-v41-struck-text-candidate'
COUNTERS = ('preserved_struck_spans', 'unresolved_struck_spans')
INLINE = {'a', 'abbr', 'b', 'em', 'i', 'small', 'span', 'strong', 'u'}
EXCLUDED = (SKIP - {'blockquote'}) | {'pre', 'code', 'q', 'textarea', 'select', 'option'}


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    empty = dict.fromkeys(COUNTERS, 0)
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
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | empty | dict(clean_version=VERSION)
    repaired = unresolved = 0
    for node in main.xpath('.//s|.//strike|.//del'):
        chain = [node, *node.iterancestors()]
        scope = chain[:chain.index(main) + 1]
        if (any(n.tag in EXCLUDED for n in scope)
                or any(n.tag == 'blockquote' and attributed_quote(n) for n in scope)):
            continue
        descendants = list(node.iterdescendants())
        if (any(not safe(n) or n.get('style') or n.get('hidden') is not None
                or n.get('aria-hidden') == 'true' for n in scope + descendants)
                or any(n.tag not in INLINE for n in descendants)
                or any(n.tag in {'s', 'strike', 'del'} for n in scope[1:])
                or '~~' in before.raw or not node.text_content().strip()):
            unresolved += 1
            continue
        node.text = '~~' + (node.text or '')
        if len(node):
            node[-1].tail = (node[-1].tail or '') + '~~'
        else:
            node.text += '~~'
        repaired += 1
    if not repaired:
        return before, metadata | empty | dict(unresolved_struck_spans=unresolved, clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    count = clean.raw.count('~~')
    if (count % 2 or count > 2 * repaired or clean.raw.replace('~~', '') != before.raw
            or clean.norm.replace('~~', '') != before.norm
            or clean.code_blocks != before.code_blocks
            or any(after.get(k) != metadata.get(k)
                   for k in ['extraction_method', 'author', 'author_method', 'title', 'date'])):
        return before, metadata | empty | dict(unresolved_struck_spans=unresolved + repaired, clean_version=VERSION)
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | dict(preserved_struck_spans=count // 2,
                               unresolved_struck_spans=unresolved, clean_version=VERSION)
