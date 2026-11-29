"""Явные первичные карточки Netology; остальные роли сохраняют политику v1."""
import re
from urllib.parse import urlsplit

from lxml import html

from .author_roles import BLOCKED, result, review as previous
from .html_structure import choose_main, decode
from .publication_body import has

POLICY = 'explicit-author-roles-v2'


def signature(value):
    # Две device-копии одной подписи; это не сопоставление реальных людей.
    return ' '.join(value.casefold().replace('ё', 'е').split())


def netology(tree):
    unresolved = result('review-required', 'unbound-netology-primary-author')
    selector = './/*[contains(concat(" ",normalize-space(@class)," ")," ntlgy-author ")]'
    if not tree.xpath('descendant-or-self::*[contains(concat(" ",normalize-space(@class)," ")," ntlgy-author ")]'):
        return result('consistent-roles', 'no-explicit-netology-author-card')
    main, method = choose_main(tree, 'netology.ru')
    if main is None or method != 'class:entry-content':
        return unresolved
    articles = [n for n in main.iterancestors() if n.tag == 'article']
    if (len(articles) != 1 or not has(articles[0], 'hentry')
            or not re.fullmatch(r'post-[0-9]+', articles[0].get('id', ''))
            or not has(articles[0], articles[0].get('id')) or len(articles[0].xpath('.//h1')) != 1):
        return unresolved
    cards = main.xpath(selector)
    if not 1 <= len(cards) <= 2:
        return unresolved
    devices = set(); names = []; jobs = []
    for card in cards:
        label = card.get('data-container-name')
        device = {'Автор (десктоп)': 'stk-mobile-hidden', 'Автор (мобильный)': 'stk-desktop-hidden'}.get(label)
        other = {'stk-mobile-hidden': 'stk-desktop-hidden', 'stk-desktop-hidden': 'stk-mobile-hidden'}.get(device)
        if (card.tag != 'div' or not has(card, 'stk-container') or device is None
                or label in devices or not has(card, device) or has(card, other)
                or any(n.tag in BLOCKED for n in card.iterancestors() if n is not main and main in n.iterancestors())):
            return unresolved
        paragraphs = card.xpath('./p')
        if (len(paragraphs) != 2 or len(card.xpath('.//p')) != 2
                or (card.text or '').strip() or any(n.tag not in {'figure', 'p'} or (n.tail or '').strip() for n in card)
                or len(card.xpath('./figure')) > 1):
            return unresolved
        first, second = paragraphs
        if (len(first) != 1 or first[0].tag != 'strong' or len(first[0])
                or (first.text or '').strip() or (first[0].tail or '').strip() or len(second)):
            return unresolved
        name = ' '.join((first[0].text or '').split()); job = ' '.join((second.text or '').split())
        if not name or not job:
            return unresolved
        names.append(name); jobs.append(job); devices.add(label)
    if len({signature(n) for n in names}) != 1 or len({signature(j) for j in jobs}) != 1:
        return unresolved
    return result('consistent-roles', 'bound-netology-primary-author', authors=[names[0]])


def review(content: bytes | str, url: str, *, metadata: dict, extracted_raw: str | None = None):
    try:
        target = urlsplit(url); host = (target.hostname or '').removeprefix('www.')
        if host != 'netology.ru':
            return previous(content, url, metadata=metadata, extracted_raw=extracted_raw)
        if target.scheme not in {'http', 'https'} or target.username is not None or target.password is not None or target.port is not None:
            return result('review-required', 'invalid-netology-source-url')
    except ValueError:
        return result('review-required', 'invalid-source-url')
    source = decode(content)
    if not source.strip():
        return result('review-required', 'empty-source')
    return netology(html.fromstring(source))
