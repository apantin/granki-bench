"""Исправления нативных ролей после полного разбора статей; неизменная v59."""
import re
from urllib.parse import urlsplit

from lxml import html

from . import native_body_repairs as parent
from .article_captions import only_added_captions
from .caption_credits import only_removed, owner, separate
from .caption_tables import primary_scope
from .keyboard_chords import repair_markup
from .native_caption_repairs import visible
from .native_service_repairs import own, simple, destination, INLINE
from .quoted_captions import visible_inline, QUOTED
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import decode, render
from ..quotation_policy import quote_figure

VERSION = 'clean-v60-reviewed-body-repairs-candidate'
RECOVERY_FLAGS = (*parent.RECOVERY_FLAGS, 'unresolved_reviewed_body_repairs')
COUNTERS = ('restored_reviewed_media_captions', 'restored_reviewed_blog_captions',
            'trimmed_reviewed_caption_credits', 'removed_reviewed_updater_lines',
            'removed_reviewed_service_offers', 'removed_reviewed_video_cards',
            'removed_reviewed_embed_navigation', 'resolved_reviewed_widget_diagnostics')
PERSON = r'[А-ЯЁA-Z][\w-]*(?:\s+[А-ЯЁA-Z][\w-]*){1,3}'
UPDATER = re.compile(r'Обновил[а]?\s+' + PERSON + r'\.?')
SCREEN_SOURCE = re.compile(
    r'Скриншот с сайта\s+[A-Za-z0-9][A-Za-z0-9._-]*'
    r'(?:\s+«[^«»\n]+»)?\.?')
NAVIGATION = 'Посмотреть эту публикацию в Instagram'


def credit_parts(value):
    """Только отдельный хвост кредита; описание предмета остаётся буквальным."""
    known = separate(value)
    if known is not None:
        return None if QUOTED.fullmatch(known[0].rstrip('.!?').strip()) else known
    for match in re.finditer(r'Автор фото:\s*|Источник:\s*|Скриншот с сайта\s+', value):
        prefix = value[:match.start()].rstrip()
        if prefix and prefix[-1] not in '.!?':
            continue
        suffix = value[match.end():].strip().rstrip('.')
        marker = match.group()
        if marker.startswith('Автор фото:'):
            accepted = owner(suffix)
        elif marker.startswith('Источник:'):
            accepted = bool(re.fullmatch(r'«[^«»\n]+»', suffix))
        else:
            accepted = bool(SCREEN_SOURCE.fullmatch(value[match.start():]))
        if accepted and not QUOTED.fullmatch(prefix.rstrip('.!?').strip()):
            return prefix, value[len(prefix):]
    return None


def service_offer(node, main, url):
    incut = node.tag == 'div' and node.get('class', '').split() == ['incut']
    final = node.tag == 'p' and node.getparent() is main
    if not (incut or final) or not own(node, main) or not simple(node, INLINE | {'p'}):
        return False
    links = node.xpath('.//a[@href]')
    targets = [destination(n.get('href'), url) for n in links]
    if not links or any(t is None for t in targets):
        return False
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    services = all(t.hostname.removeprefix('www.') == host
                   and t.path.startswith('/services/') for t in targets)
    course = all(t.hostname.removeprefix('www.') == 'teachline.ru'
                 and t.path.startswith('/courses/') for t in targets)
    label = parent.canonical(node.text_content())
    # Маркер примера/цитаты сохраняет текст даже при рекламной лексике.
    if re.search(r'\b(?:пример|образец|цитата|цитируем|написали|сказали)\b', label, re.I):
        return False
    if final:
        return bool(services and re.fullmatch(
            r'Вам нужны\s+[^?]+\?\s*Обращайтесь\s+за\s+услугами\s+[^.!?]+[.!]?', label, re.I))
    return bool((services and re.search(r'\bобратитесь\s+в\s+TexTerra\b|'
                                         r'\bобращайтесь\s+в\s+«Текстерру»', label, re.I))
                or (course and re.search(r'\bспециалисты\s+TexTerra\s+учат\s+на\s+онлайн-курсе\b',
                                         label, re.I)))


def related_video(node, main):
    return (node.tag == 'div' and set(node.get('class', '').split()) == {'readblogmore', 'video'}
            and own(node, main) and simple(node) and len(node) == 1
            and node[0].tag == 'a' and not (node.text or '').strip()
            and not (node[0].tail or '').strip()
            and bool(parent.canonical(node[0].text_content())))


def blog_caption(table, main):
    """Одна фотография/подпись Blogger, обычный CSS шрифта и интервалов."""
    if (table.tag != 'table' or 'tr-caption-container' not in table.get('class', '').split()
            or len(table.xpath('.//img')) != 1 or table.xpath('.//table')):
        return None
    captions = table.xpath('.//td[contains(concat(" ",normalize-space(@class)," ")," tr-caption ")]')
    if len(captions) != 1:
        return None
    value = ' '.join(captions[0].text_content().split())
    if not parent.substantive(value) or parent.canonical(table.text_content()) != parent.canonical(value):
        return None
    chain = [table, *table.iterancestors()]
    if main not in chain:
        return None
    chain = chain[:chain.index(main) + 1]
    if any(n.tag in {'blockquote', 'q', 'cite', 'pre', 'code', 'aside', 'nav', 'footer', 'form'}
           for n in chain):
        return None
    allowed = {'table', 'tbody', 'tr', 'td', 'div', 'a', 'img', 'span', 'b', 'strong', 'i', 'em'}
    if any(n.tag not in allowed for n in table.iter()):
        return None
    for n in [*table.iter(), *chain[1:]]:
        if not safe(n) or n.get('hidden') is not None or n.get('aria-hidden', '').lower() == 'true':
            return None
        clone = html.Element(n.tag)
        keep = []
        for rule in n.get('style', '').split(';'):
            key, _, val = rule.partition(':')
            if (n.tag == 'span' and key.strip().lower() == 'background-color'
                    and re.fullmatch(r'(?:white|#[fF]{3}(?:[fF]{3})?)', val.strip())):
                continue
            if (n.tag == 'span' and key.strip().lower() == 'line-height'
                    and re.fullmatch(r'(?:[1-9][0-9]*(?:\.[0-9]+)?)(?:px|pt|em|%)', val.strip())):
                continue
            keep.append(rule)
        clone.set('style', ';'.join(keep))
        if not parent.caption_style(clone):
            return None
    return value


def recover(content, url, before, metadata):
    """Кэш v59 проверяет вызывающий; каждая фаза доказывает точную дельту."""
    if metadata.get('clean_version') != parent.VERSION:
        raise ValueError('Ремонт проверенных ролей требует результата v59')
    counts = dict.fromkeys(COUNTERS, 0) | dict(clean_version=VERSION, unresolved_reviewed_body_repairs=0)
    original, original_meta = before, metadata

    def fail():
        return original, original_meta | dict.fromkeys(COUNTERS, 0) | dict(
            clean_version=VERSION, unresolved_reviewed_body_repairs=1)

    if any(metadata.get(k) for k in parent.RECOVERY_FLAGS):
        return before, metadata | counts
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host not in {'texterra.ru', 'journal.tinkoff.ru'} and not host.endswith('.blogspot.com'):
        return before, metadata | counts
    tree = html.fromstring(repair_markup(decode(content))[0])
    main, method = primary_scope(tree, url)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts
    removed = []

    def drop(node, counter):
        label = render(node).strip()
        if label and parent.canonical(label) in parent.canonical(before.raw):
            removed.append(label)
            node.drop_tree()
            counts[counter] += 1

    if host == 'texterra.ru':
        first = next((p for p in main.xpath('./p') if p.text_content().strip()), None)
        if (first is not None and len(first) == 1 and first[0].tag == 'em'
                and own(first, main) and simple(first)
                and UPDATER.fullmatch(parent.canonical(first.text_content()))):
            drop(first, 'removed_reviewed_updater_lines')
        for node in list(main.xpath('.//div|.//p')):
            if node.getparent() is None:
                continue
            if service_offer(node, main, url):
                drop(node, 'removed_reviewed_service_offers')
            elif related_video(node, main):
                drop(node, 'removed_reviewed_video_cards')
        for quote in main.xpath('.//blockquote[contains(concat(" ",normalize-space(@class)," ")," instagram-media ")]'):
            target = destination(quote.get('data-instgrm-permalink', ''), url)
            if (target is None or target.hostname.removeprefix('www.') != 'instagram.com'
                    or not target.path.startswith('/p/')):
                continue
            for link in list(quote.xpath('.//a[@href]')):
                href = destination(link.get('href'), url)
                if (href is not None and (href.hostname, href.path) == (target.hostname, target.path)
                        and parent.canonical(link.text_content()) == NAVIGATION):
                    drop(link, 'removed_reviewed_embed_navigation')

    handled = set()
    for node in list(main.xpath('.//figcaption|.//img')):
        if node.tag == 'figcaption':
            figure = node.getparent()
            if (figure is None or figure.tag != 'figure' or quote_figure(figure)
                    or len(figure.xpath('.//img')) != 1 or figure.xpath('.//blockquote|.//q|.//cite')
                    or not visible(node, main)):
                continue
            value = ' '.join(node.text_content().split())
        else:
            if not own(node, main) or node.get('alt') != node.get('title'):
                continue
            value = ' '.join(node.get('alt', '').split())
        parts = credit_parts(value)
        if parts is None:
            continue
        keep, cut = parts
        if node.tag == 'img':
            node.set('alt', keep)
            node.set('title', keep)
        else:
            for child in list(node):
                node.remove(child)
            node.text = keep
        if value not in handled and parent.canonical(value) in parent.canonical(before.raw):
            removed.append(cut)
            counts['trimmed_reviewed_caption_credits'] += 1
            handled.add(value)

    if removed:
        after, fresh = parent.extract(html.tostring(tree, encoding='unicode'), url)
        expected = metadata
        old_count, new_count = (metadata.get('unresolved_related_widgets'),
                                fresh.get('unresolved_related_widgets'))
        if old_count != new_count:
            # Старый диагностический счётчик относился к этой же карточке.
            # Разрешено только точное уменьшение на число доказанно удалённых
            # readblogmore/video; прочие поля и реальные запреты неизменны.
            if (type(old_count) is not int or type(new_count) is not int or new_count < 0
                    or old_count - new_count != counts['removed_reviewed_video_cards']
                    or not counts['removed_reviewed_video_cards']):
                return fail()
            expected = metadata | dict(unresolved_related_widgets=new_count)
            counts['resolved_reviewed_widget_diagnostics'] = old_count - new_count
        if (not parent.preserved(before, after, expected, fresh)
                or not only_removed(before.raw, after.raw, removed)
                or not only_removed(before.norm, after.norm,
                                    [typography(v).replace('\u00ad', '') for v in removed])):
            return fail()
        before, metadata = after, fresh

    added = []
    seen = parent.canonical(before.raw)
    if host == 'texterra.ru':
        for node in main.xpath('.//p'):
            label = ' '.join(node.text_content().split())
            if ('text_under_video' in node.get('class', '').split() and own(node, main)
                    and visible_inline(node, main) and parent.substantive(label)
                    and parent.canonical(label) not in seen):
                node.attrib.pop('class', None)
                added.append(label)
                seen += '\n' + parent.canonical(label)
                counts['restored_reviewed_media_captions'] += 1
    elif host.endswith('.blogspot.com'):
        for table in list(main.xpath('.//table')):
            label = blog_caption(table, main)
            if label and parent.canonical(label) not in seen:
                paragraph = html.Element('p')
                paragraph.text = label
                tail, table.tail = table.tail, None
                table.addnext(paragraph)
                paragraph.tail = tail
                added.append(label)
                seen += '\n' + parent.canonical(label)
                counts['restored_reviewed_blog_captions'] += 1
    if added:
        after, fresh = parent.extract(html.tostring(tree, encoding='unicode'), url)
        if (not parent.preserved(before, after, metadata, fresh)
                or not only_added_captions(before.raw, after.raw, added)
                or not only_added_captions(before.norm, after.norm,
                                           [typography(v).replace('\u00ad', '') for v in added])):
            return fail()
        before, metadata = after, fresh
    return before, metadata | counts


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *parent.extract(content, url))
