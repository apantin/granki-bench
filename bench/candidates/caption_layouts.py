"""Видимые WordPress-подписи с шириной figure и пустым конечным br поверх v53."""
import re
from urllib.parse import urlsplit

from lxml import html

from .linked_caption_credits import extract as previous, VERSION as PARENT, RECOVERY_FLAGS as PARENT_FLAGS
from .article_captions import only_added_captions, service_credit
from .quoted_captions import INLINE, EXCLUDED, visible_inline
from .text_tables import safe
from .keyboard_chords import repair_markup
from ..cleaning import typography
from ..html_structure import choose_main, choose_editorial_main, decode
from ..publication_body import bind
from ..quotation_policy import quote_figure

VERSION = 'clean-v54-caption-layouts-candidate'
WIDTH = re.compile(r'\s*width\s*:\s*[1-9][0-9]*px\s*;?\s*', re.I)
RECOVERY_FLAGS = (*PARENT_FLAGS, 'unresolved_linked_caption_credit_cleanup')


def caption_layout(node, main):
    """Только одно изображение/подпись, width:Npx и один пустой конечный br.

    Проверка не меняет дерево. Неизвестный CSS, скрытие, обработчики событий,
    атрибуция и произвольная блочная разметка не получают разрешения.
    """
    parent = node.getparent()
    if (node.tag != 'figcaption' or parent is None or parent is main or parent.tag != 'figure'
            or 'wp-caption' not in parent.get('class', '').split()
            or 'wp-caption-text' not in node.get('class', '').split()
            or len(parent.xpath('.//img')) != 1 or parent.xpath('.//figcaption') != [node]
            or parent.xpath('.//blockquote|.//cite|.//q|.//*[@itemprop="author"]'
                            '|.//svg|.//video|.//audio|.//iframe|.//object')
            or quote_figure(parent)):
        return None
    chain = [node, *node.iterancestors()]
    if main not in chain:
        return None
    if visible_inline(node, main):
        return None
    chain = chain[:chain.index(main) + 1]
    if any(n.tag in EXCLUDED | {'blockquote', 'cite', 'q'} or not safe(n)
           or n.get('hidden') is not None or n.get('aria-hidden', '').lower() == 'true'
           or n.get('style') and not (n is parent and WIDTH.fullmatch(n.get('style')))
           for n in chain):
        return None
    breaks = list(node.iter('br'))
    if breaks and (len(breaks) != 1 or breaks[0].getparent() is not node or node[-1] is not breaks[0]
                   or breaks[0].attrib or len(breaks[0]) or (breaks[0].text or '').strip()
                   or (breaks[0].tail or '').strip()):
        return None
    if any(n.tag not in INLINE | {'br'} or not safe(n) or n.get('style')
           or n.get('hidden') is not None or n.get('aria-hidden', '').lower() == 'true'
           for n in node.iterdescendants()):
        return None
    return (parent, breaks) if parent.get('style') or breaks else None


def recover(content, url, before, metadata):
    """Входной кэш v53 и исходник удостоверяет вызывающий код."""
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Восстановление макета подписи требует результата v53')
    counts = dict(clean_version=VERSION, restored_caption_layouts=0,
                  caption_layout_notes=0, unresolved_caption_layout_recovery=0)
    if any(metadata.get(k) for k in RECOVERY_FLAGS):
        return before, metadata | counts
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
        return before, metadata | counts
    restored = []
    for node in main.xpath('.//figcaption'):
        value = ' '.join(node.text_content().split())
        if not value or service_credit(value):
            continue
        layout = caption_layout(node, main)
        if layout is None:
            if 'wp-caption-text' in node.get('class', '').split() and not visible_inline(node, main):
                counts['caption_layout_notes'] += 1
            continue
        parent, breaks = layout
        parent.attrib.pop('style', None)
        for br in breaks:
            node.remove(br)  # Only an empty terminal node with whitespace tail.
        restored.append(value)
    if not restored:
        return before, metadata | counts
    after, fresh = previous(html.tostring(tree, encoding='unicode'), url)
    if (after.code_blocks != before.code_blocks
            or any(fresh.get(k) for k in RECOVERY_FLAGS)
            or not only_added_captions(before.raw, after.raw, restored)
            or not only_added_captions(before.norm, after.norm, [typography(v) for v in restored])
            or any(fresh.get(k) != metadata.get(k)
                   for k in ['author', 'author_method', 'title', 'date', 'extraction_method'])):
        return before, metadata | counts | dict(unresolved_caption_layout_recovery=len(restored))
    return after, metadata | counts | dict(restored_caption_layouts=len(restored),
                                          recovered_keyboard_chord_markup=chords)


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *previous(content, url))
