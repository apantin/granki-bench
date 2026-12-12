"""Недостающие подписи/ссылки и отдельные служебные хвосты поверх неизменной v60."""
import re
from urllib.parse import urlsplit

from lxml import html

from . import reviewed_body_repairs as parent
from .article_captions import only_added_captions, service_credit
from .aside_citations import ACTION, EXCLUDED, SERVICE
from .caption_credits import only_removed
from .caption_tables import primary_scope
from .document_references import reference_links, PHOTO_CREDIT
from .keyboard_chords import repair_markup
from .native_body_repairs import canonical, substantive, preserved, caption_style
from .native_caption_repairs import media_group, mixed_credit
from .linked_caption_credits import linked_tail
from .native_service_repairs import own, simple, destination, INLINE
from .quoted_captions import QUOTED
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import decode, render

VERSION = 'clean-v61-body-completion-candidate'
RECOVERY_FLAGS = (*parent.RECOVERY_FLAGS, 'unresolved_body_completion')
COUNTERS = ('restored_completion_captions', 'restored_completion_references',
            'trimmed_completion_credits', 'removed_completion_service_offers',
            'removed_completion_navigation')
SCREEN_CREDIT = re.compile(r'(.+[.!?])(\s+Скриншоты? пользователя\s+«[^«»\n]+»\.?)')
PAREN_CREDIT = re.compile(r'(.+?)(\s+\(источник\s+([^()\s]+)\))')
EXAMPLE = re.compile(r'\b(?:пример|образец|цитата|цитируем|написали|сказали)\b', re.I)


def visible(node, main, *, aside=False):
    chain = [node, *node.iterancestors()]
    if main not in chain:
        return False
    excluded = EXCLUDED | {'blockquote', 'q', 'cite'}
    if not aside:
        excluded |= {'aside', 'table'}
    for item in chain[:chain.index(main) + 1]:
        if (item.tag in excluded or not safe(item) or item.get('hidden') is not None
                or item.get('aria-hidden', '').lower() == 'true'
                or SERVICE.intersection(item.get('class', '').split())):
            return False
        style = item.get('style', '')
        if style and not (item.tag == 'span' and re.fullmatch(
                r'\s*white-space\s*:\s*nowrap\s*;?\s*', style, re.I)):
            return False
    return True


def figure_owner(node):
    owner = node.getparent()
    if owner is not None and owner.tag == 'figure':
        return owner
    if (owner is not None and owner.tag == 'div'
            and 'l-island-a' in owner.get('class', '').split()
            and 'content-image-caption' in node.get('class', '').split()
            and owner.getparent() is not None and owner.getparent().tag == 'figure'):
        return owner.getparent()
    return None


def figure_caption(node, main):
    figure = figure_owner(node)
    if (figure is None or not visible(node, main)
            or figure.xpath('.//figcaption') != [node]
            or figure.xpath('.//blockquote|.//q|.//cite|.//video|.//audio|.//iframe|.//object')
            or ''.join(figure.xpath('.//text()[not(ancestor::figcaption)]')).strip()):
        return False
    widgets = figure.xpath('.//div[contains(concat(" ",normalize-space(@class)," ")," andropov_image ")]')
    widget = widgets[0] if len(widgets) == 1 else None
    if not figure.xpath('.//img'):
        # Нативный неподвижный image-виджет: медиаданные не исполняются и
        # не превращаются в прозу. Переносится только видимая подпись.
        if (widget is None or not widget.get('data-image-src')
                or widget.text_content().strip()
                or 'content-image-caption' not in node.get('class', '').split()
                or any(n.tag != 'div' for n in widget.iter())):
            return False
    for fallback in figure.xpath('.//noscript'):
        if (fallback.attrib or len(fallback) != 1 or fallback[0].tag != 'img'
                or fallback.text_content().strip()):
            return False
    allowed = (INLINE - {'code'}) | {'figure', 'div', 'picture', 'source', 'img',
                                      'figcaption', 'p', 'noscript'}
    return all(n.tag in allowed and safe(n) and n.get('hidden') is None
               and n.get('aria-hidden', '').lower() != 'true'
               and (caption_style(n) or widget is not None and n in set(widget.iter()))
               for n in figure.iter())


def service_offer(node, main, url):
    if (node.tag != 'div' or node.get('class', '').split() != ['incut']
            or not own(node, main) or not simple(node, INLINE | {'p'})
            or len(node.xpath('.//p')) > 1):
        return False
    links = node.xpath('.//a[@href]')
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    targets = [destination(n.get('href'), url) for n in links]
    if (not targets or any(t is None or t.hostname.removeprefix('www.') != host
                           or not t.path.startswith('/services/') for t in targets)):
        return False
    label = canonical(node.text_content())
    if EXAMPLE.search(label) or re.search(r'[«»“”]', label):
        return False
    return bool(re.fullmatch(r'Нет времени\s+[^?]+\?\s*Привед[её]м\s+[^.!?]+[.!]?', label)
                or re.fullmatch(r'Если\s+[^.!?]+\bможно доверить нам[.!]?', label))


def terminal_navigation(main):
    for head in main.xpath('./h2'):
        lead = head.getnext()
        feature = lead.getnext() if lead is not None else None
        if (not own(head, main) or not re.match(r'^Что ещ[её] почитать\b', canonical(head.text_content()))
                or lead is None or lead.tag != 'p' or not own(lead, main)
                or not simple(lead) or feature is None or feature.tag != 'div'
                or not {'featureContainer', 'js-featureContainer'} <= set(feature.get('class', '').split())
                or not safe(feature) or feature.text_content().strip()):
            continue
        if not re.search(r'\bсобрали\b.*\bкарт[еуы]\b', canonical(lead.text_content()), re.I):
            continue
        if any(isinstance(n.tag, str) and n.tag not in {'script', 'style'}
               for n in feature.itersiblings()):
            continue
        yield head
        yield lead


def caption_credit(node, main):
    if node.tag == 'img':
        if not own(node, main) or node.get('alt') != node.get('title'):
            return None
    elif not figure_caption(node, main):
        return None
    value = ' '.join((node.get('alt', '') if node.tag == 'img' else node.text_content()).split())
    match = SCREEN_CREDIT.fullmatch(value)
    if match is None and node.tag == 'figcaption':
        match = PAREN_CREDIT.fullmatch(value)
        links = node.xpath('.//a[@href]')
        if match is None or len(links) != 1:
            return None
        target = destination(links[0].get('href'), 'https://example.invalid/')
        if (target is None or canonical(links[0].text_content()) != match[3]
                or target.hostname != match[3]
                or not (target.fragment.startswith('/media/')
                        or re.search(r'\.(?:png|jpe?g|gif|webp|svg)$', target.path, re.I))):
            return None
    if match is None or QUOTED.fullmatch(match[1].rstrip('.!?').strip()):
        return None
    return value, match[1], match[2]


def reference(node, main, url):
    chain = list(node.iterancestors())
    if main not in chain:
        return None
    asides = [n for n in chain[:chain.index(main)] if n.tag == 'aside']
    if not asides:
        return None
    outer = asides[-1]
    label = ' '.join(node.text_content().split())
    if (not label or not visible(node, main, aside=True)
            or ACTION.search(label) or PHOTO_CREDIT.search(label)
            or not reference_links(node, outer, url)
            or outer.xpath('.//blockquote|.//q|.//cite|.//aside|.//*[@itemprop="author"]')):
        return None
    for item in node.iterdescendants():
        if item.tag not in INLINE - {'code'} or not visible(item, main, aside=True):
            return None
    return outer, label


def recover(content, url, before, metadata):
    """Точная дельта в два прохода; неудача оставляет старые байты и hold."""
    if metadata.get('clean_version') != parent.VERSION:
        raise ValueError('Завершение очистки требует результата v60')
    counts = dict.fromkeys(COUNTERS, 0) | dict(clean_version=VERSION, unresolved_body_completion=0)
    initial, initial_meta = before, metadata

    def fail():
        return initial, initial_meta | dict.fromkeys(COUNTERS, 0) | dict(
            clean_version=VERSION, unresolved_body_completion=1)

    if any(metadata.get(k) for k in parent.RECOVERY_FLAGS):
        return before, metadata | counts
    tree = html.fromstring(repair_markup(decode(content))[0])
    main, method = primary_scope(tree, url)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    removed = []

    def drop(node, counter):
        label = render(node).strip()
        if label and canonical(label) in canonical(before.raw):
            removed.append(label)
            node.drop_tree()
            counts[counter] += 1

    if host == 'texterra.ru':
        for node in list(main.xpath('.//div')):
            if service_offer(node, main, url):
                drop(node, 'removed_completion_service_offers')
    if host == 'journal.tinkoff.ru':
        for node in list(terminal_navigation(main)):
            drop(node, 'removed_completion_navigation')
    handled = set()
    for node in main.xpath('.//figcaption|.//img'):
        parts = caption_credit(node, main)
        if parts is None:
            continue
        value, keep, cut = parts
        if canonical(value) not in canonical(before.raw):
            continue
        if node.tag == 'img':
            node.set('alt', keep)
            node.set('title', keep)
        else:
            for child in list(node):
                node.remove(child)
            node.text = keep
        if value not in handled:
            removed.append(cut)
            counts['trimmed_completion_credits'] += 1
            handled.add(value)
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

    def append(node, label, counter, *, before_node=False):
        nonlocal seen
        if canonical(label) in seen:
            return
        paragraph = html.Element('p')
        paragraph.text = label
        if before_node:
            node.addprevious(paragraph)
        else:
            tail, node.tail = node.tail, None
            node.addnext(paragraph)
            paragraph.tail = tail
        added.append(label)
        seen += '\n' + canonical(label)
        counts[counter] += 1

    for node in main.xpath('.//figcaption'):
        label = ' '.join(node.text_content().split())
        # Дерево всё ещё содержит кредиты, уже отделённые v60. Их нельзя
        # вернуть вместе с подписью при последующем восстановлении.
        parts = parent.credit_parts(label)
        native = mixed_credit(node, main) or linked_tail(node, main, url)
        if parts is not None:
            label = parts[0]
        elif native is not None:
            label = native[1]
        if figure_caption(node, main) and substantive(label) and not service_credit(label):
            append(figure_owner(node), label, 'restored_completion_captions')
    if host == 'texterra.ru':
        for node in main.xpath('.//img'):
            label = ' '.join(node.get('alt', '').split())
            group = node.getparent()
            if group is not None and group.tag == 'a':
                group = group.getparent()
            if (not node.get('title') and own(node, main) and substantive(label)
                    and media_group(group) == [node]):
                append(group, label, 'restored_completion_captions')
    if host == 'journal.tinkoff.ru':
        for node in main.xpath('.//p'):
            value = reference(node, main, url)
            if value is not None:
                outer, label = value
                append(outer, label, 'restored_completion_references', before_node=True)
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
