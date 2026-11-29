"""Явные навигационные и рекламные блоки; собственная проза не обрезается."""
import re
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from lxml import html

from .contextual_blocks import empty
from .contextual_blocks import extract as previous
from .keyboard_chords import repair_markup
from .publication_cleanup import normalized
from ..html_structure import choose_editorial_main, choose_main, decode
from ..publication_body import has

VERSION = 'clean-v30-navigation-candidate'
BODY_CLASSES = {'texterra.ru': 'article-content', 'kontur.ru': 'text',
                'selectel.ru': 'entry-content', 'blog.selectel.ru': 'entry-content',
                'netology.ru': 'entry-content'}
COURSE_LABELS = {'бесплатный курс', 'программа обучения', 'офлайн-курс'}


def destination(link, url):
    try:
        value = urlsplit(urljoin(url, link.get('href', '').strip()))
        if (value.scheme not in {'http', 'https'} or not value.hostname
                or value.username is not None or value.password is not None
                or value.port is not None or value.fragment):
            return None
        return value
    except ValueError:
        return None


def plain_link(node):
    return (node.tag == 'a' and len(node) == 0 and bool(node.text_content().strip())
            and not (node.tail or '').strip())


def tracking_only(value):
    return all(k.startswith('utm_') for k in parse_qs(value.query, keep_blank_values=True))


def embedded_card(node, main, url):
    if (node.tag != 'div' or node.getparent() is not main or not node.get('data-img')
            or (node.text or '').strip()):
        return None
    if has(node, 'readblogmore') and main.get('itemprop') != 'articleBody':
        # В старом itemprop-контейнере эту форму уже обрабатывает v21.
        if len(node) != 1 or not plain_link(node[0]):
            return None
        link = node[0]; kind = 'removed_embedded_recommendations'
        route = r'/blog/[^/]+\.html'
    elif has(node, 'bytheway'):
        if (len(node) != 2 or node[0].tag != 'span' or len(node[0])
                or not node[0].text_content().strip() or (node[0].tail or '').strip()
                or not plain_link(node[1]) or not has(node[1], 'btwred')
                or normalized(node[1].text_content()) not in {'подробнее', 'узнать больше'}):
            return None
        link = node[1]; kind = 'removed_embedded_promos'; route = r'/services/[^?#]+'
    else:
        return None
    value = destination(link, url)
    if (value is None or value.hostname.removeprefix('www.') != 'texterra.ru'
            or not re.fullmatch(route, value.path) or not tracking_only(value)
            or value.path.rstrip('/') == urlsplit(url).path.rstrip('/')):
        return None
    return kind


def internal_toc(listing, main, tree):
    if (listing.tag not in {'ul', 'ol'} or listing.getparent() is not main or len(listing) < 2
            or (listing.text or '').strip() or (listing.tail or '').strip()):
        return False
    order = {node: i for i, node in enumerate(tree.iter())}; destinations = set()
    last = max(order[n] for n in listing.iter())
    for item in listing:
        if (item.tag != 'li' or len(item) != 1 or (item.text or '').strip()
                or (item.tail or '').strip() or not plain_link(item[0])):
            return False
        link = item[0]; href = link.get('href', '').strip()
        if not href.startswith('#') or len(href) == 1:
            return False
        identifier = unquote(href[1:]); targets = tree.xpath('//*[@id=$identifier]', identifier=identifier)
        if len(targets) != 1 or identifier in destinations:
            return False
        target = targets[0]
        parent = target.getparent()
        while parent is not None and parent is not main and parent.tag in {'div', 'section'}:
            parent = parent.getparent()
        if (target.tag not in {'h2', 'h3', 'h4', 'h5', 'h6'} or parent is not main
                or order[target] <= last or normalized(target.text_content()) != normalized(link.text_content())):
            return False
        destinations.add(identifier)
    return True


def footer_label(node):
    if (node.tag not in {'p', 'h2', 'h3', 'h4'} or (node.tail or '').strip()
            or any(n.tag not in {'em', 'i', 'b', 'strong', 'span'} for n in node.iterdescendants())):
        return None
    return normalized(node.text_content()).rstrip(':')


def footer_list(listing, kind, url):
    if (listing.tag not in {'ul', 'ol'} or not len(listing)
            or (listing.text or '').strip() or (listing.tail or '').strip()):
        return False
    for item in listing:
        if item.tag != 'li' or len(item) != 1 or not plain_link(item[0]) or (item.tail or '').strip():
            return False
        label_prefix = normalized(item.text or '')
        if kind == 'courses' and label_prefix not in COURSE_LABELS or kind != 'courses' and label_prefix:
            return False
        value = destination(item[0], url)
        if value is None or value.path.rstrip('/') == urlsplit(url).path.rstrip('/'):
            return False
        host = value.hostname.removeprefix('www.'); query = parse_qs(value.query)
        if kind == 'selectel':
            route = value.path.startswith('/blog/') if host == 'selectel.ru' else bool(re.fullmatch(r'/[^/]+/?', value.path))
            if host not in {'selectel.ru', 'blog.selectel.ru'} or not route or query.get('utm_medium') != ['inner_referral'] or not tracking_only(value):
                return False
        else:
            route_prefix = '/programs/' if kind == 'courses' else '/blog/'
            if (host != 'netology.ru' or not value.path.startswith(route_prefix) or len(value.path) <= len(route_prefix)
                    or set(query) != {'blog_read'} or len(query['blog_read']) != 1 or not query['blog_read'][0]
                    or kind == 'courses' and query['blog_read'] != ['sale']):
                return False
    return True


def ignorable_suffix(node, host):
    if (node.tail or '').strip():
        return False
    if not isinstance(node.tag, str) or node.tag in {'script', 'style', 'noscript'} or empty(node):
        return True
    # Типизированная вставка плагина после содержимого; изображение не читается и не удаляется.
    return (host == 'netology.ru' and node.tag == 'div'
            and 'netol-после-контента' in {unquote(t) for t in node.get('class', '').split()}
            and not node.text_content().strip() and len(node) == 1 and node[0].tag == 'a'
            and len(node[0]) == 1 and node[0][0].tag == 'img')


def terminal_sections(main, start, host, url):
    children = list(main); groups = []; index = start
    while index < len(children):
        node = children[index]
        if ignorable_suffix(node, host):
            index += 1; continue
        label = footer_label(node); kind = None
        if host in {'selectel.ru', 'blog.selectel.ru'} and label == 'полезные статьи и материалы по теме':
            kind = 'selectel'
        elif host == 'netology.ru':
            if label in {'читать еще', 'читать ещё', 'читать также'}:
                kind = 'related'
            elif label == 'обучение':
                kind = 'courses'
        if kind is None or index + 1 >= len(children) or not footer_list(children[index + 1], kind, url):
            return []
        groups.append((node, children[index + 1])); index += 2
    return groups


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    counts = dict(removed_internal_toc_lists=0, removed_embedded_recommendations=0,
                  removed_embedded_promos=0, removed_terminal_link_sections=0)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host not in BODY_CLASSES:
        return before, metadata | counts | dict(clean_version=VERSION)
    fixed, chords = repair_markup(decode(content)); tree = html.fromstring(fixed)
    main, _ = choose_main(tree, host)
    if main is None:
        main, _ = choose_editorial_main(tree, host)
    if (main is None or not has(main, BODY_CLASSES[host])
            or any(n.tag in {'blockquote', 'pre', 'code', 'table', 'aside', 'nav', 'footer'} for n in main.iterancestors())):
        return before, metadata | counts | dict(clean_version=VERSION)
    for node in list(main):
        kind = embedded_card(node, main, url) if host == 'texterra.ru' else None
        if kind:
            node.drop_tree(); counts[kind] += 1
        elif host == 'kontur.ru' and internal_toc(node, main, tree):
            node.drop_tree(); counts['removed_internal_toc_lists'] += 1
    if host in {'selectel.ru', 'blog.selectel.ru', 'netology.ru'}:
        for index in range(len(main)):
            groups = terminal_sections(main, index, host, url)
            if groups:
                for label, listing in groups:
                    listing.drop_tree(); label.drop_tree()
                counts['removed_terminal_link_sections'] += len(groups)
                break
    if not any(counts.values()):
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
