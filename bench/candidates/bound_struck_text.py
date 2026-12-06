"""Нативное зачёркивание v41 поверх v44 без отката прежних исправлений."""
from urllib.parse import urlsplit

from lxml import html

from .bound_introductions import VERSION as PARENT_VERSION, extract as previous
from .keyboard_chords import repair_markup
from .struck_text import EXCLUDED, INLINE
from .text_tables import safe
from ..html_structure import attributed_quote, choose_editorial_main, choose_main, decode
from ..publication_body import bind
from ..quotation_policy import retaining_quotations, retained_role

VERSION = 'clean-v45-bound-struck-text-candidate'
COUNTERS = ('preserved_struck_spans', 'unresolved_struck_spans', 'struck_scope_review_required')


def from_v44(content, url, before, metadata):
    """Для отдельно проверенного v44-кэша тех же source/кода/среды.

    Вызывающий код доказывает эту привязку; функция не выдаёт разрешений
    доступа и не подтверждает пригодность самого исходника.
    """
    if metadata.get('clean_version') != PARENT_VERSION:
        raise ValueError('Нужна проверенная база v44')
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
        return before, metadata | empty | dict(
            struck_scope_review_required=int(bool(tree.xpath('//s|//strike|//del'))),
            clean_version=VERSION)
    repaired = unresolved = 0
    for node in main.xpath('.//s|.//strike|.//del'):
        chain = [node, *node.iterancestors()]
        scope = chain[:chain.index(main) + 1]
        if (any(n.tag in EXCLUDED and not retained_role(n) for n in scope)
                or not retaining_quotations() and any(n.tag == 'blockquote' and attributed_quote(n) for n in scope)):
            continue
        descendants = list(node.iterdescendants())
        if (any((not safe(n) and not (retained_role(n) and not any(k.lower().startswith('on') for k in n.attrib)))
                or n.get('style') or n.get('hidden') is not None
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
    return clean, after | empty | dict(preserved_struck_spans=count // 2,
                                      unresolved_struck_spans=unresolved, clean_version=VERSION)


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    return from_v44(content, url, before, metadata)
