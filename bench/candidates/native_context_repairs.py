"""Контекст говорящего и содержательная подпись перед галереей в кандидате v58."""
from urllib.parse import urlsplit

from lxml import html

from .article_captions import only_added_captions
from .article_quotations import CREDIT
from .caption_tables import primary_scope
from .contextual_blocks import quoted_speaker
from .keyboard_chords import repair_markup
from .native_caption_repairs import preserved, canonical, visible
from .quoted_captions import INLINE
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import decode
from ..publication_body import has
from ..publisher_roles import byline

VERSION = 'clean-v58-norm-extraction-candidate'
COUNTERS = ('restored_native_speaker_attributions', 'restored_mixed_illustration_captions',
            'unresolved_native_context_repairs')


def safe_author_card(node):
    """Роль author допустима у этой карточки, но не скрытие или обработчики."""
    return (node.get('itemprop') == 'author' and not node.get('cite')
            and not any(k.lower().startswith('on') for k in node.attrib)
            and not any(c.endswith(('__author', '__source', '__credit'))
                        for c in node.get('class', '').split()))


def visible_card(card, main):
    chain = [card, *card.iterancestors()]
    return (main in chain and all(
        isinstance(n.tag, str) and n.tag not in {'blockquote', 'q', 'cite', 'pre', 'code',
                                               'table', 'figure', 'aside', 'nav', 'footer'}
        and (safe_author_card(n) if n is card else safe(n))
        and not n.get('style') and n.get('hidden') is None
        and n.get('aria-hidden', '').lower() != 'true'
        for n in chain[:chain.index(main) + 1]))


def field_text(node, card):
    chain = [node, *node.iterancestors()]
    if card not in chain:
        return None
    if (any(not safe(n) or n.get('style') or n.get('hidden') is not None
            or n.get('aria-hidden', '').lower() == 'true'
            for n in chain[:chain.index(card)])
            or any(n.tag not in INLINE or not safe(n) or n.get('style')
                   or n.get('hidden') is not None or n.get('aria-hidden', '').lower() == 'true'
                   for n in node.iterdescendants())):
        return None
    return ' '.join(node.text_content().split()) or None


def speaker_contexts(main, author):
    result = []
    for box in main.xpath('./div'):
        if (not has(box, 'highlight--with-heading') or not quoted_speaker(box, main, author)):
            continue
        wrapper = box[0]
        if len(wrapper) < 3 or wrapper[0].tag != 'h2' or not has(wrapper[0], 'heading'):
            continue
        card = wrapper[1]
        if not byline(card, 'article-author') or not visible_card(card, main):
            continue
        names = card.xpath('.//*[@itemprop="name" and normalize-space()]')
        positions = [n for n in card.iterdescendants() if has(n, 'article-author__position')]
        if len(names) != 1 or len(positions) != 1:
            continue
        name, position = field_text(names[0], card), field_text(positions[0], card)
        if not name or not position:
            continue
        # Иногда издатель уже продублировал контекст обычными абзацами.
        if [canonical(p.text_content()) for p in list(wrapper)[2:4]] == [canonical(name), canonical(position)]:
            continue
        result.append((card, [name, position]))
    return result


def mixed_legends(main):
    result = []
    for gallery in main.xpath('./div'):
        if (not has(gallery, 'photogall') or gallery.get('contenteditable') != 'false'
                or not safe(gallery) or gallery.get('style') or gallery.get('hidden') is not None
                or gallery.get('aria-hidden', '').lower() == 'true'
                or not gallery.get('data-pg') or not gallery.xpath('.//img')):
            continue
        node = gallery.getprevious()
        if (node is None or node.tag != 'p' or node.getparent() is not main
                or not visible(node, main) or len(node) != 1 or node[0].tag not in {'strong', 'em'}
                or (node.text or '').strip() or (node[0].tail or '').strip()):
            continue
        label = ' '.join(node.text_content().split())
        if (not label.startswith('Илл.') or CREDIT.fullmatch(label)
                or not label.removeprefix('Илл.').strip()):
            continue
        result.append((node, label))
    return result


def recover(content, url, before, metadata, *, extractor):
    if metadata.get('clean_version') != VERSION:
        raise ValueError('Контекст требует кандидата v58')
    counts = dict.fromkeys(COUNTERS, 0)
    if metadata.get('unresolved_norm_extraction') or metadata.get('unresolved_native_caption_repairs'):
        return before, metadata | counts
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host not in {'journal.tinkoff.ru', 'zavtra.ru'}:
        return before, metadata | counts
    tree = html.fromstring(repair_markup(decode(content))[0]);main, method = primary_scope(tree, url)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts
    labels = []
    if host == 'journal.tinkoff.ru':
        for card, fields in speaker_contexts(main, metadata.get('author')):
            parent = card.getparent();index = parent.index(card)
            for j, label in enumerate(fields):
                paragraph = html.Element('p');paragraph.text = label;parent.insert(index + j, paragraph)
            labels.extend(fields);counts['restored_native_speaker_attributions'] += 1
    else:
        for node, label in mixed_legends(main):
            if canonical(label) in canonical(before.raw):
                continue
            for child in list(node):
                node.remove(child)
            node.text = label
            labels.append(label);counts['restored_mixed_illustration_captions'] += 1
    if not labels:
        return before, metadata | counts
    after, fresh = extractor(html.tostring(tree, encoding='unicode'), url)
    if (not preserved(before, after, metadata, fresh)
            or not only_added_captions(before.raw, after.raw, labels)
            or not only_added_captions(before.norm, after.norm,
                                      [typography(v).replace('\u00ad', '') for v in labels])):
        return before, metadata | dict.fromkeys(COUNTERS, 0) | dict(unresolved_native_context_repairs=1)
    return after, fresh | counts
