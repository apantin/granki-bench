"""Подписи простых иллюстраций: мягкие переносы и обычная проза поверх v55."""
from urllib.parse import urlsplit

from lxml import html

from .legacy_snob_captions import extract as previous, VERSION as PARENT
from .article_captions import only_added_captions, service_credit
from .quoted_captions import QUOTED, visible_inline
from .text_tables import safe
from .keyboard_chords import repair_markup
from ..cleaning import typography
from ..html_structure import choose_main, choose_editorial_main, decode
from ..publication_body import bind
from ..quotation_policy import quote_figure

VERSION = 'clean-v56-figure-caption-normalization-candidate'
PROTECTED = ('author', 'author_method', 'title', 'date', 'extraction_method')


def simple_figure(caption, main):
    """Одна видимая иллюстрация и подпись, без другого содержимого figure."""
    parent = caption.getparent()
    if (parent is None or parent is main or parent.tag != 'figure'
            or [n.tag for n in parent] not in (['img', 'figcaption'], ['a', 'figcaption'])
            or len(parent.xpath('.//img')) != 1
            or parent.xpath('.//figcaption') != [caption]
            or (parent.text or '').strip() or any((n.tail or '').strip() for n in parent)
            or not visible_inline(caption, main)):
        return False
    image = parent[0]
    if image.tag == 'a' and (len(image) != 1 or image[0].tag != 'img'
                             or (image.text or '').strip() or (image[0].tail or '').strip()):
        return False
    return all(safe(n) and not n.get('style') and n.get('hidden') is None
               and n.get('aria-hidden', '').lower() != 'true' for n in image.iter())


def recover(content, url, before, metadata):
    """Повторяем извлечение; возвращаем только доказанную прибавку подписей."""
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Нормализация подписей требует результата v55')
    counts = dict(clean_version=VERSION, restored_figure_captions=0,
                  figure_caption_layout_notes=0)
    pending = metadata.get('unresolved_article_caption_recovery', 0)
    other_flags = {k for k in metadata if k.startswith('unresolved_')
                   and k != 'unresolved_article_caption_recovery'}
    if not pending:
        return before, metadata | counts
    fixed, _ = repair_markup(decode(content))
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
        return before, metadata | counts | dict(figure_caption_layout_notes=1)
    labels = []
    for node in main.xpath('.//figcaption'):
        if node.getparent() is not None and quote_figure(node.getparent()):
            continue
        value = ' '.join(node.text_content().split())
        if not value or service_credit(value):
            continue
        if QUOTED.fullmatch(value) and metadata.get('preserved_quotation_captions'):
            continue
        if not simple_figure(node, main):
            return before, metadata | counts | dict(figure_caption_layout_notes=1)
        # Подпись иллюстрации не становится цитатным блоком внутри figure.
        node.getparent().tag = 'div'
        node.tag = 'p'
        labels.append(value)
    if len(labels) != pending:
        return before, metadata | counts | dict(figure_caption_layout_notes=1)
    after, fresh = previous(html.tostring(tree, encoding='unicode'), url)
    other_flags |= {k for k in fresh if k.startswith('unresolved_')
                    and k != 'unresolved_article_caption_recovery'}
    # v18 и последующие версии удаляют U+00AD только в norm; raw остаётся точным.
    normalized = [typography(value).replace('\u00ad', '') for value in labels]
    if (after.code_blocks != before.code_blocks
            or not only_added_captions(before.raw, after.raw, labels)
            or not only_added_captions(before.norm, after.norm, normalized)
            or any(fresh.get(k) != metadata.get(k) for k in PROTECTED)
            or any(fresh.get(k) != metadata.get(k) for k in other_flags)
            or fresh.get('unresolved_article_caption_recovery')):
        return before, metadata | counts | dict(figure_caption_layout_notes=1)
    return after, fresh | counts | dict(restored_figure_captions=len(labels))


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *previous(content, url))
