"""Смешанные фотокредиты и содержательные нативные подписи кандидата v58."""
import re
from urllib.parse import urlsplit

from lxml import html

from .article_captions import only_added_captions, service_credit
from .caption_credits import owner, only_removed
from .caption_tables import primary_scope
from .figure_caption_normalization import PROTECTED
from .keyboard_chords import repair_markup
from .publication_cleanup import image_link
from .quoted_captions import visible_inline
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import decode

VERSION = 'clean-v58-norm-extraction-candidate'
AUTHOR = re.compile(r'(.+[.!?])(\s+Автор:\s*(.+))', re.I)
SOURCE = re.compile(r'(.+?)(,\s+источник:\s*(.+))', re.I)
UI_LABEL = re.compile(r'(?:увеличить|скачать|открыть|показать)(?:\s+(?:фото|изображение|рисунок))?'
                      r'|полный размер|(?:открыть\s+)?в полном размере', re.I)
BOTTOM_SPACE = re.compile(r'\s*margin-bottom\s*:\s*[0-9]+px\s*;?\s*', re.I)
COUNTERS = ('separated_native_caption_credits', 'restored_native_image_captions',
            'restored_native_image_links', 'unresolved_native_caption_repairs')


def canonical(value):
    return ' '.join(typography(value).replace('\u00ad', '').split())


def visible(node, main):
    chain = [node, *node.iterancestors()]
    return (main in chain and visible_inline(node, main)
            and not any(n.tag in {'blockquote', 'q', 'cite'}
                        for n in chain[:chain.index(main) + 1]))


def mixed_credit(caption, main):
    figure = caption.getparent()
    if (figure is None or figure.tag != 'figure' or not visible(caption, main)
            or figure.xpath('.//figcaption') != [caption]
            or len(figure.xpath('.//img')) != 1
            or figure.xpath('.//blockquote|.//cite|.//q|.//*[@itemprop="author"]'
                            '|.//video|.//audio|.//iframe|.//object')
            or ''.join(figure.xpath('.//text()[not(ancestor::figcaption)]')).strip()):
        return None
    image, = figure.xpath('.//img')
    chain = [image, *image.iterancestors()]
    for node in chain[:chain.index(figure) + 1]:
        style = node.get('style', '')
        sized_image = node is image and all(re.fullmatch(
            r'\s*(?:max-width|width|height)\s*:\s*(?:[1-9][0-9]*(?:px|%)|auto)\s*',
            value, re.I) for value in style.split(';') if value.strip())
        if (not safe(node) or node.get('hidden') is not None
                or node.get('aria-hidden', '').lower() == 'true'
                or style and not sized_image):
            return None
    value = ' '.join(caption.text_content().split())
    match = AUTHOR.fullmatch(value)
    if match is not None:
        # «Автор:» без совпавшей подписи фотографии может быть атрибуцией речи.
        if canonical(value) not in {canonical(image.get(k, '')) for k in ('alt', 'title')}:
            return None
    else:
        match = SOURCE.fullmatch(value)
    if match is None or not owner(match[3]) or service_credit(match[1]):
        return None
    return value, match[1], match[2]


def media_group(node):
    """Только видимая группа изображений без дополнительной прозы."""
    if (node is None or not isinstance(node.tag, str) or not node.xpath('.//img')
            or node.text_content().strip()):
        return None
    if any(n.tag not in {'div', 'p', 'a', 'img', 'picture', 'source'} or not safe(n)
           or n.get('style') and not (n.tag == 'div' and BOTTOM_SPACE.fullmatch(n.get('style')))
           or n.get('hidden') is not None
           or n.get('aria-hidden', '').lower() == 'true' for n in node.iter()):
        return None
    return node.xpath('.//img')


def substantive_link(node, main, host):
    if host != 'xakep.ru' or node.tag != 'p' or not visible(node, main) or not image_link(node, host):
        return None
    label = ' '.join(node.text_content().split())
    target = urlsplit(node[0].get('href', ''))
    if (not label or UI_LABEL.fullmatch(label) or service_credit(label)
            or label == target.path.rsplit('/', 1)[-1]
            or label == target.path or label.startswith(('http://', 'https://', '//'))):
        return None
    return label


def preserved(before, after, metadata, fresh):
    flags = {k for d in (metadata, fresh) for k in d if k.startswith('unresolved_')}
    return (after.code_blocks == before.code_blocks
            and all(fresh.get(k) == metadata.get(k) for k in PROTECTED)
            and all(fresh.get(k) == metadata.get(k) for k in flags
                    if k not in COUNTERS))


def recover(content, url, before, metadata, *, extractor):
    """Два доказанных прохода: сначала вычитание кредитов, затем прибавка подписей."""
    if metadata.get('clean_version') != VERSION:
        raise ValueError('Нативные подписи требуют кандидата v58')
    counts = dict.fromkeys(COUNTERS, 0)
    if metadata.get('unresolved_norm_extraction'):
        return before, metadata | counts
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    tree = html.fromstring(repair_markup(decode(content))[0])
    main, method = primary_scope(tree, url)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts
    initial, initial_meta = before, metadata

    def fail():
        return initial, initial_meta | dict.fromkeys(COUNTERS, 0) | dict(unresolved_native_caption_repairs=1)

    removed = []
    original = ' '.join(before.raw.split())
    for node in main.xpath('.//figcaption'):
        selected = mixed_credit(node, main)
        if selected is None or selected[0] not in original:
            continue
        _, keep, cut = selected
        for child in list(node):
            node.remove(child)
        node.text = keep
        removed.append(cut)
    if removed:
        after, fresh = extractor(html.tostring(tree, encoding='unicode'), url)
        if (not preserved(before, after, metadata, fresh)
                or not only_removed(before.raw, after.raw, removed)
                or not only_removed(before.norm, after.norm,
                                    [typography(v).replace('\u00ad', '') for v in removed])):
            return fail()
        before, metadata = after, fresh
        counts['separated_native_caption_credits'] = len(removed)

    added = []
    original = canonical(before.raw)
    for node in main.xpath('.//p'):
        label = ' '.join(node.text_content().split())
        if (host == 'texterra.ru' and 'text_under_video' in node.get('class', '').split()
                and visible(node, main) and label and not service_credit(label)):
            images = media_group(node.getprevious())
            if (images and canonical(label) not in original
                    and all(canonical(label) in {canonical(image.get(k, '')) for k in ('alt', 'title')}
                            for image in images)):
                classes = [c for c in node.get('class', '').split() if c != 'text_under_video']
                if classes:
                    node.set('class', ' '.join(classes))
                else:
                    node.attrib.pop('class', None)
                added.append(label)
                counts['restored_native_image_captions'] += 1
        elif substantive_link(node, main, host) is not None and canonical(label) not in original:
            # Слова ссылки — содержательное описание иллюстрации; URL в текст не добавляется.
            node[0].tag = 'span'
            node[0].attrib.clear()
            added.append(label)
            counts['restored_native_image_links'] += 1
    if added:
        after, fresh = extractor(html.tostring(tree, encoding='unicode'), url)
        if (not preserved(before, after, metadata, fresh)
                or not only_added_captions(before.raw, after.raw, added)
                or not only_added_captions(before.norm, after.norm,
                                          [typography(v).replace('\u00ad', '') for v in added])):
            return fail()
        before, metadata = after, fresh
    return before, metadata | counts
