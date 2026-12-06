"""Явные контекстные роли врезок; оформление само по себе не основание удаления."""
import re
from ..quotation_policy import retaining_quotations
from urllib.parse import parse_qs, urljoin, urlsplit

from lxml import html

from .author_credits import extract as previous
from .keyboard_chords import repair_markup
from .publication_cleanup import normalized
from ..html_structure import choose_editorial_main, choose_main, decode
from ..publication_body import has

VERSION = 'clean-v29-contextual-blocks-candidate'
LEGAL_HOSTS = {'consultant.ru', 'base.garant.ru', 'pravo.gov.ru'}


def target(link, url):
    try:
        value = urlsplit(urljoin(url, link.get('href', '')))
        if (value.scheme not in {'http', 'https'} or not value.hostname
                or value.username or value.password or value.port or value.fragment):
            return None
        return value
    except ValueError:
        return None


def empty(node):
    return (isinstance(node.tag, str) and not node.text_content().strip()
            and not node.xpath('.//img|.//pre|.//table|.//code')
            and node.tag not in {'img', 'pre', 'table', 'code'}
            and not (node.tail or '').strip())


def terminal(node):
    if (node.tail or '').strip():
        return False
    return all((not isinstance(n.tag, str) and not (n.tail or '').strip())
               or (n.tag in {'script', 'style', 'noscript'} and not (n.tail or '').strip()) or empty(n)
               for n in node.itersiblings())


def formatted_box(node, main):
    """Издательская i/b-врезка; это лишь форма, без решения о владельце."""
    if (node.tag != 'div' or node.getparent() is not main or len(node) != 1
            or 'border-left' not in node.get('style', '').casefold()
            or (node.text or '').strip() or (node[0].tail or '').strip()):
        return None
    italic = node[0]
    if italic.tag not in {'i', 'em'} or len(italic) != 1 or (italic.text or '').strip():
        return None
    bold = italic[0]
    if (bold.tag not in {'b', 'strong'} or (bold.tail or '').strip()
            or any(n.tag not in {'a', 'b', 'strong', 'i', 'em', 'span', 'br'} for n in bold.iterdescendants())):
        return None
    return bold


def previous_paragraph(node):
    for sibling in node.itersiblings(preceding=True):
        if not isinstance(sibling.tag, str):
            if (sibling.tail or '').strip():
                return None
            continue
        if empty(sibling):
            continue
        return sibling if sibling.tag == 'p' else None
    return None


def external_definition(node, bold, url):
    text = bold.text_content().strip()
    if not text.startswith('«') or not text.endswith('»') or bold.xpath('.//a'):
        return False
    paragraph = previous_paragraph(node)
    if paragraph is None or not re.search(
            r'\bв законе (?:есть|содержится|приведено) (?:следующее )?определение[^.!?]*:$',
            normalized(paragraph.text_content())):
        return False
    return any((value := target(link, url)) is not None
               and value.hostname.removeprefix('www.') in LEGAL_HOSTS
               for link in paragraph.xpath('.//a[@href]'))


def first_party_promo(node, bold, url):
    links = bold.xpath('.//a[@href]')
    if len(links) != 1 or not terminal(node):
        return False
    value = target(links[0], url)
    if value is None or value.hostname.removeprefix('www.') not in {'selectel.ru', 'blog.selectel.ru', 'slc.tl'}:
        return False
    prefix = (bold.text or '').strip()
    suffix = (links[0].tail or '').strip()
    # Подтверждённое объявление собственного предложения + отдельный призыв.
    # Врезки с примерами команд или собственной оговоркой сюда не подходят.
    return (len(bold) == 1 and bold[0] is links[0] and not len(links[0])
            and bool(re.fullmatch(r'С радостью сообщаем, что .+ уже доступн[аоы]? .+ в наш(?:ей|ем|их)\s*', prefix))
            and bool(re.fullmatch(r'\.\s*(?:Создайте|Подключите|Закажите|Оформите|Попробуйте)\s+[^.!?]+!', suffix)))


def quoted_speaker(node, main, author):
    if (node.tag != 'div' or node.getparent() is not main or not has(node, 'highlight')
            or not has(node, 'highlight--with-author') or not author
            or (node.text or '').strip() or len(node) != 1
            or node[0].tag != 'div' or not has(node[0], 'with-aside')):
        return False
    wrapper = node[0]
    if (wrapper.tail or '').strip() or (wrapper.text or '').strip():
        return False
    children = list(wrapper)
    if any(not isinstance(n.tag, str) for n in children):
        return False
    if children and children[0].tag == 'h2' and has(children[0], 'heading'):
        heading = children.pop(0)
        if (heading.tail or '').strip():
            return False
    if len(children) < 2:
        return False
    card, *paragraphs = children
    names = card.xpath('.//*[@itemprop="name" and normalize-space()]')
    if (not has(card, 'article-author') or card.get('itemprop') != 'author'
            or card.get('itemtype') not in {'http://schema.org/Person', 'https://schema.org/Person'}
            or len(names) != 1 or not normalized(names[0].text_content())
            or normalized(names[0].text_content()) == normalized(author)
            or (card.tail or '').strip() or card.xpath('.//p|.//blockquote|.//pre|.//table')):
        return False
    return all(p.tag == 'p' and has(p, 'paragraph') and not (p.tail or '').strip()
               and not p.xpath('.//img|.//pre|.//table|.//*[@itemprop="author"]') for p in paragraphs)


def bound_primary_author(main, author):
    # Основная карточка непосредственно в body отличается от карточки внутри
    # чужой врезки. Одной угаданной extractor-метаинформации недостаточно.
    cards = [n for n in main.xpath('./div') if has(n, 'article-author')]
    if len(cards) != 1 or not author:
        return False
    names = cards[0].xpath('.//*[@itemprop="name" and normalize-space()]')
    return len(names) == 1 and normalized(names[0].text_content()) == normalized(author)


def recommendation_links(label, main, url):
    if (label.getparent() is not main or label.tag != 'p' or len(label)
            or not normalized(label.text_content()).endswith('эти статьи:') or (label.tail or '').strip()):
        return None
    listing = label.getnext()
    if (listing is None or listing.tag not in {'ul', 'ol'} or len(listing) < 2
            or (listing.text or '').strip() or not terminal(listing)):
        return None
    for item in listing:
        if (item.tag != 'li' or len(item) != 1 or item[0].tag != 'a' or len(item[0])
                or not item[0].text_content().strip() or (item.text or '').strip()
                or (item[0].tail or '').strip() or (item.tail or '').strip()):
            return None
        value = target(item[0], url)
        if (value is None or value.hostname != 'journal.tinkoff.ru'
                or not re.fullmatch(r'/[a-z0-9-]+/?', value.path)
                or value.path.rstrip('/') == urlsplit(url).path.rstrip('/')
                or parse_qs(value.query).get('utm_medium') != ['recommendation']):
            return None
    return listing


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    counts = dict(removed_contextual_promos=0, removed_contextual_definitions=0,
                  removed_named_speaker_boxes=0, removed_tracked_recommendations=0)
    if host not in {'selectel.ru', 'blog.selectel.ru', 'journal.tinkoff.ru'}:
        return before, metadata | counts | dict(clean_version=VERSION)
    fixed, chords = repair_markup(decode(content)); tree = html.fromstring(fixed)
    main, _ = choose_main(tree, host)
    if main is None:
        main, _ = choose_editorial_main(tree, host)
    if main is None:
        return before, metadata | counts | dict(clean_version=VERSION)
    if host in {'selectel.ru', 'blog.selectel.ru'} and has(main, 'entry-content'):
        for node in list(main):
            bold = formatted_box(node, main)
            if bold is None:
                continue
            if not retaining_quotations() and external_definition(node, bold, url):
                node.drop_tree(); counts['removed_contextual_definitions'] += 1
            elif first_party_promo(node, bold, url):
                node.drop_tree(); counts['removed_contextual_promos'] += 1
    elif host == 'journal.tinkoff.ru' and has(main, 'article-body'):
        primary = bound_primary_author(main, metadata.get('author'))
        for node in list(main):
            if not retaining_quotations() and primary and quoted_speaker(node, main, metadata.get('author')):
                node.drop_tree(); counts['removed_named_speaker_boxes'] += 1
            elif (listing := recommendation_links(node, main, url)) is not None:
                listing.drop_tree(); node.drop_tree(); counts['removed_tracked_recommendations'] += 1
    if not any(counts.values()):
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
