"""Содержательный медиатекст и отдельные служебные узлы поверх неизменной v58."""
import re
from urllib.parse import urlsplit

from lxml import html

from . import norm_extraction as parent
from .article_captions import only_added_captions, service_credit, EMBEDDED_CREDIT
from .caption_credits import only_removed
from .caption_tables import primary_scope
from .figure_caption_normalization import PROTECTED
from .keyboard_chords import repair_markup
from .native_caption_repairs import canonical, media_group, UI_LABEL
from .native_service_repairs import own, simple, destination
from .quoted_captions import visible_inline
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import decode, render

VERSION = 'clean-v59-native-body-repairs-candidate'
RECOVERY_FLAGS = (*parent.RECOVERY_FLAGS, 'unresolved_native_body_repairs')
COUNTERS = ('restored_native_alt_captions', 'restored_native_embed_captions',
            'restored_blogspot_captions', 'removed_native_service_incuts',
            'removed_native_view_counters')
LAYOUT = re.compile(r'\s*(?:text-align|margin-(?:left|right|top|bottom)|width|height|'
                    r'max-width|padding|border)\s*:\s*(?:center|left|right|auto|'
                    r'[0-9]+(?:\.[0-9]+)?(?:px|pt|%)?)\s*', re.I)


def preserved(before, after, metadata, fresh):
    flags = {k for data in (metadata, fresh) for k in data if k.startswith('unresolved_')}
    return (before.code_blocks == after.code_blocks
            and all(metadata.get(k) == fresh.get(k) for k in PROTECTED)
            and all(metadata.get(k) == fresh.get(k) for k in flags))


def substantive(value):
    """Текстовая подпись: не явный кредит, команда интерфейса или имя файла."""
    return (bool(value) and bool(re.search(r'[А-Яа-яЁё]', value))
            and len(re.findall(r'[A-Za-zА-Яа-яЁё]+', value)) >= 2
            and not service_credit(value) and not EMBEDDED_CREDIT.search(value)
            and not UI_LABEL.fullmatch(value)
            and not value.startswith(('http://', 'https://', '//'))
            and not re.search(r'\.(?:png|jpe?g|gif|webp|svg)(?:\s|$)', value, re.I))


def embed_group(node):
    if node is None or node.text_content().strip() or not (
            node.tag in {'video', 'iframe'} or node.xpath('.//video|.//iframe')):
        return False
    allowed = {'div', 'p', 'a', 'iframe', 'video', 'source', 'picture', 'img'}
    return all(isinstance(n.tag, str) and n.tag in allowed and safe(n)
               and not n.get('style') and n.get('hidden') is None
               and n.get('aria-hidden', '').lower() != 'true' for n in node.iter())


def service_incut(node, main, url):
    """Отдельное предложение своей услуги; рассказ/цитата о ней не режется."""
    if (node.tag != 'div' or node.get('class', '').split() != ['incut']
            or not own(node, main) or not simple(node)
            or len(node.xpath('.//a[@href]')) != 1):
        return False
    link, = node.xpath('.//a[@href]')
    target = destination(link.get('href'), url)
    if (target is None or target.hostname.removeprefix('www.') != 'texterra.ru'
            or not target.path.startswith('/services/') or len(link)):
        return False
    text = canonical(node.text_content())
    # Это речевые формы самостоятельной продажи услуги. Пример, объяснение
    # выбора подрядчика и цитата с той же ссылкой не считаются рекламной ролью.
    direct_offer = re.search(r'\bпомогут\s+в\s+TexTerra\b', text, re.I)
    specialists = (re.match(r'^Кстати, специалисты\s+TexTerra\b', text, re.I)
                   and re.search(r'\bпоэтому\b.*\bдля\b', text, re.I))
    return bool(direct_offer or specialists) and not re.search(
        r'\b(?:пример|образец|цитата|цитируем|написали|сказали)\b|[«»“”]',
        canonical(' '.join([node.text or '', link.tail or ''])).split('Среди наших клиентов', 1)[0], re.I)


def view_counter(node, main):
    if (node.tag != 'div' or not own(node, main) or node.getparent().tag != 'section'
            or node.attrib or (node.text or '').strip() or len(node) != 2
            or any(n.tag != 'span' or n.attrib or len(n) for n in node)
            or any((n.tail or '').strip() for n in node)):
        return False
    section = node.getparent()
    # Счётчик принадлежит скопированной шапке с time, не произвольному
    # числовому примеру в авторской прозе.
    return (canonical(node[0].text_content()) == 'Просмотры:'
            and re.fullmatch(r'[0-9]+', canonical(node[1].text_content())) is not None
            and bool(section.xpath('.//time')))


def caption_style(node):
    """Обычные отступы и типографика подписи, без скрытия и CSS-функций."""
    for value in node.get('style', '').split(';'):
        if not value.strip() or LAYOUT.fullmatch(value):
            continue
        key, separator, label = value.partition(':')
        key, label = key.strip().lower(), label.strip()
        if not separator or node.tag not in {'span', 'td', 'a'}:
            return False
        if key == 'font-family' and re.fullmatch(r'''[A-Za-z ,"'-]+''', label):
            continue
        if key == 'font-size' and re.fullmatch(
                r'(?:xx-small|x-small|small|medium|large|x-large|xx-large|smaller|larger)'
                r'|(?:[1-9][0-9]*(?:\.[0-9]+)?)(?:px|pt|em|%)', label, re.I):
            continue
        if key == 'color' and label.lower() != 'transparent' and re.fullmatch(
                r'[A-Za-z]+|#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?', label):
            continue
        return False
    return True


def blogspot_caption(table, main):
    if (table.tag != 'table' or 'tr-caption-container' not in table.get('class', '').split()
            or len(table.xpath('.//img')) != 1 or table.xpath('.//table')):
        return None
    captions = table.xpath('.//td[contains(concat(" ",normalize-space(@class)," ")," tr-caption ")]')
    if len(captions) != 1:
        return None
    caption, = captions
    value = ' '.join(caption.text_content().split())
    if not substantive(value) or canonical(table.text_content()) != canonical(value):
        return None
    chain = [table, *table.iterancestors()]
    if main not in chain or any(n.tag in {'blockquote', 'q', 'cite', 'pre', 'code',
                                          'aside', 'nav', 'footer', 'form'}
                                for n in chain[:chain.index(main) + 1]):
        return None
    allowed = {'table', 'tbody', 'tr', 'td', 'div', 'a', 'img', 'span', 'b', 'strong', 'i', 'em'}
    for node in [*table.iter(), *chain[1:chain.index(main) + 1]]:
        if (not safe(node) or node.get('hidden') is not None
                or node.get('aria-hidden', '').lower() == 'true'
                or not caption_style(node)):
            return None
    if any(n.tag not in allowed for n in table.iter()):
        return None
    return value


def recover(content, url, before, metadata):
    """Кэш v58 обязан быть привязан к исходнику вызывающей подготовкой."""
    if metadata.get('clean_version') != parent.VERSION:
        raise ValueError('Нативный ремонт требует результата v58')
    counts = dict.fromkeys(COUNTERS, 0)
    counts.update(clean_version=VERSION, unresolved_native_body_repairs=0)
    initial, initial_meta = before, metadata

    def fail():
        return initial, initial_meta | dict.fromkeys(COUNTERS, 0) | dict(
            clean_version=VERSION, unresolved_native_body_repairs=1)

    if any(metadata.get(k) for k in parent.RECOVERY_FLAGS):
        return before, metadata | counts
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host not in {'texterra.ru', 'liveinternet.ru'} and not host.endswith('.blogspot.com'):
        return before, metadata | counts
    tree = html.fromstring(repair_markup(decode(content))[0])
    main, method = primary_scope(tree, url)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts

    removed = []
    for node in list(main.xpath('.//div')):
        selected = ((host == 'texterra.ru' and service_incut(node, main, url))
                    or (host == 'liveinternet.ru' and view_counter(node, main)))
        label = render(node).strip()
        if selected and label and canonical(label) in canonical(before.raw):
            removed.append(label)
            node.drop_tree()
            counts['removed_native_service_incuts' if host == 'texterra.ru'
                   else 'removed_native_view_counters'] += 1
    if removed:
        after, fresh = parent.extract(html.tostring(tree, encoding='unicode'), url)
        if (not preserved(before, after, metadata, fresh)
                or not only_removed(before.raw, after.raw, removed)
                or not only_removed(before.norm, after.norm,
                                    [typography(v).replace('\u00ad', '') for v in removed])):
            return fail()
        before, metadata = after, fresh

    added = []
    seen = canonical(before.raw)

    def append_after(node, label, counter):
        nonlocal seen
        if canonical(label) in seen:
            return
        paragraph = html.Element('p')
        paragraph.text = label
        tail, node.tail = node.tail, None
        node.addnext(paragraph)
        paragraph.tail = tail
        added.append(label)
        seen += '\n' + canonical(label)
        counts[counter] += 1

    if host == 'texterra.ru':
        for node in list(main.xpath('.//p')):
            label = ' '.join(node.text_content().split())
            if ('text_under_video' in node.get('class', '').split()
                    and own(node, main) and visible_inline(node, main)
                    and substantive(label) and canonical(label) not in seen
                    and embed_group(node.getprevious())):
                node.attrib.pop('class', None)
                added.append(label)
                seen += '\n' + canonical(label)
                counts['restored_native_embed_captions'] += 1
        groups = set()
        for image in list(main.xpath('.//img')):
            if not own(image, main):
                continue
            group = image
            while group.getparent() is not main and media_group(group.getparent()):
                group = group.getparent()
            if group in groups:
                continue
            groups.add(group)
            images = group.xpath('.//img') if group is not image else [image]
            labels = {canonical(n.get('alt', '')) for n in images}
            if (len(labels) != 1 or not all(canonical(n.get('alt', '')) == canonical(n.get('title', ''))
                                          for n in images)):
                continue
            label = ' '.join(images[0].get('alt', '').split())
            if substantive(label):
                append_after(group, label, 'restored_native_alt_captions')
    elif host.endswith('.blogspot.com'):
        for table in list(main.xpath('.//table')):
            label = blogspot_caption(table, main)
            if label:
                append_after(table, label, 'restored_blogspot_captions')

    if added:
        after, fresh = parent.extract(html.tostring(tree, encoding='unicode'), url)
        if (not preserved(before, after, metadata, fresh)
                or not only_added_captions(before.raw, after.raw, added)
                or not only_added_captions(before.norm, after.norm,
                                          [typography(v).replace('\u00ad', '') for v in added])):
            return fail()
        before, metadata = after, fresh
    return before, metadata | counts


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *parent.extract(content, url))
