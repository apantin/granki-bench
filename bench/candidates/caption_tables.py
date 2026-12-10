"""Подписи в таблицах раскладки фотографий поверх неизменной v56."""
import re
from urllib.parse import urlsplit

from lxml import html

from .figure_caption_normalization import extract as previous, VERSION as PARENT, PROTECTED
from .article_captions import only_added_captions, service_credit, EMBEDDED_CREDIT
from .caption_credits import separate
from .quoted_captions import INLINE, EXCLUDED
from .text_tables import safe
from .keyboard_chords import repair_markup
from ..cleaning import typography
from ..html_structure import choose_main, choose_editorial_main, decode
from ..publication_body import bind

VERSION = 'clean-v57-caption-tables-candidate'
WIDTH = re.compile(r'\s*width\s*:\s*[1-9][0-9]*px\s*(?:!important)?\s*;?\s*', re.I)
MAX_WIDTH = re.compile(r'\s*max-width\s*:\s*[1-9][0-9]*px\s*;?\s*', re.I)
PADDING = re.compile(r'\s*padding-top\s*:\s*[0-9]+(?:\.[0-9]+)?%\s*;?\s*', re.I)
TABLE_FLAGS = {'unresolved_text_tables', 'unresolved_data_tables'}


def primary_scope(tree, url):
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    bound = bind(tree, host)
    if bound is not None:
        return bound['main'], bound['method']
    main, method = choose_main(tree, host)
    return choose_editorial_main(tree, host) if main is None else (main, method)


def caption_grid(table, main):
    """Одна фотография/подпись на ячейку, только размерный CSS; без мутации DOM.

    Наличие table или figcaption само по себе ничего не разрешает. Цитатные
    роли, скрытие, обработчики, источники и произвольная табличная проза
    остаются вне этого узкого макета. Проверка общая для извлечения и ролей.
    """
    if (main is None or table.tag != 'table' or table.get('class') != 'desktop-table'
            or table.xpath('.//table') or any(n.tag == 'table' for n in table.iterancestors())):
        return None
    parent = table.getparent()
    if parent is None or 'media-container--for-table' not in parent.get('class', '').split():
        return None
    chain = [table, *table.iterancestors()]
    if main not in chain:
        return None
    if any(not safe(node) or node.tag in (EXCLUDED - {'table'}) | {'blockquote', 'cite', 'q'}
           or node.get('hidden') is not None or node.get('aria-hidden', '').lower() == 'true'
           or node.get('style') and not (node is table and WIDTH.fullmatch(node.get('style')))
           for node in chain[:chain.index(main) + 1]):
        return None
    if (any(node.tag not in {'tbody', 'tr'} for node in table)
            or any(node.tag != 'tr' for group in table if group.tag == 'tbody' for node in group)
            or any(node.tag != 'td' for row in table.xpath('./tr|./tbody/tr') for node in row)):
        return None
    captions = table.xpath('.//figcaption')
    cells = table.xpath('./tr/td|./tbody/tr/td')
    if (not captions or len(captions) != len(cells)
            or any(len(cell) != 1 or cell[0].tag != 'figure'
                   or len(cell[0].xpath('.//img')) != 1
                   or cell[0].xpath('.//figcaption') != [caption]
                   or caption.getparent() is not cell[0]
                   for cell, caption in zip(cells, captions))):
        return None
    labels = [' '.join(node.text_content().split()) for node in captions]
    if (any(not value or service_credit(value) or EMBEDDED_CREDIT.search(value)
            or separate(value) is not None for value in labels)
            or ''.join(table.text_content().split()) != ''.join(''.join(v.split()) for v in labels)):
        return None
    if any(node.tag not in INLINE or not safe(node) or node.get('style')
           or node.get('hidden') is not None or node.get('aria-hidden', '').lower() == 'true'
           for caption in captions for node in caption.iterdescendants()):
        return None
    allowed = {'table', 'tbody', 'tr', 'td', 'figure', 'div', 'picture', 'source', 'img', 'figcaption'} | INLINE
    for node in table.iter():
        if (node.tag not in allowed or not safe(node) or node.get('hidden') is not None
                or node.get('aria-hidden', '').lower() == 'true'
                or node.get('colspan', '1') != '1' or node.get('rowspan', '1') != '1'):
            return None
        style = node.get('style')
        if style and not ((node.tag in {'table', 'td'} and WIDTH.fullmatch(style))
                          or (node.tag == 'div' and 'media-container__wrap' in node.get('class', '').split()
                              and MAX_WIDTH.fullmatch(style))
                          or (node.tag == 'picture' and 'media-container__ratiobox' in node.get('class', '').split()
                              and PADDING.fullmatch(style))):
            return None
    return captions


def recover(content, url, before, metadata):
    """Только доказанная прибавка подписей; прочие старые удержания сохраняются."""
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Подписи в таблице требуют результата v56')
    counts = dict(clean_version=VERSION, restored_caption_table_captions=0,
                  caption_table_layout_notes=0, unresolved_caption_table_recovery=0)
    fixed, _ = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    main, method = primary_scope(tree, url)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts
    grids, labels = [], []
    original = ' '.join(before.raw.split())
    for table in main.xpath('.//table[.//figcaption]'):
        captions = caption_grid(table, main)
        if captions is None:
            counts['caption_table_layout_notes'] += 1
            continue
        values = [' '.join(node.text_content().split()) for node in captions]
        if all(value in original for value in values):
            continue
        # Частичная/повторная вставка не удостоверена одним совпадением строки.
        if any(value in original for value in values):
            return before, metadata | counts | dict(unresolved_caption_table_recovery=len(values))
        grids.append(table)
        labels.extend(values)
    if not grids:
        return before, metadata | counts
    for table in grids:
        for node in table.iter():
            if node.tag in {'table', 'td'}:
                node.attrib.pop('style', None)
            if node.tag in {'table', 'tbody', 'tr', 'td', 'figure'}:
                node.tag = 'div'
            elif node.tag == 'figcaption':
                node.tag = 'p'
    after, fresh = previous(html.tostring(tree, encoding='unicode'), url)
    flags = {k for data in (metadata, fresh) for k in data if k.startswith('unresolved_')}
    flags_exact = all(metadata.get(k) == fresh.get(k)
                      or k in TABLE_FLAGS and metadata.get(k, 0) - fresh.get(k, 0) == len(grids)
                      for k in flags)
    if (after.code_blocks != before.code_blocks
            or not only_added_captions(before.raw, after.raw, labels)
            or not only_added_captions(before.norm, after.norm,
                                       [typography(v).replace('\u00ad', '') for v in labels])
            or any(fresh.get(k) != metadata.get(k) for k in PROTECTED)
            or not flags_exact):
        return before, metadata | counts | dict(unresolved_caption_table_recovery=len(labels))
    # Внутренний div не доказывает разрешение остальных таблиц или полноты.
    # Исторические счётчики не переписываются результатом преобразованного DOM.
    return after, metadata | counts | dict(restored_caption_table_captions=len(labels))


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *previous(content, url))
