"""Подписанные CMS-врезки и отдельные предложения услуг; прежняя v31 неизменна."""
import re
from ..quotation_policy import retaining_quotations
from urllib.parse import urlsplit

from lxml import html

from .text_tables import extract as previous, safe
from .navigation import embedded_card, destination, tracking_only
from .keyboard_chords import repair_markup
from .publication_cleanup import normalized
from ..html_structure import SKIP, choose_main, choose_editorial_main, decode
from ..publication_body import has

VERSION = 'clean-v32-signed-inserts-candidate'
SCHEMA = {'http://schema.org/Article', 'https://schema.org/Article'}
PERSON = {'http://schema.org/Person', 'https://schema.org/Person'}
INLINE = {'a', 'span', 'b', 'strong', 'em', 'i', 'u', 's', 'small', 'abbr', 'br'}


def signature(value):
    # Сравнение напечатанных подписей, не установление личности/псевдонима.
    return ' '.join((value or '').casefold().replace('ё', 'е').split()).rstrip(' ,')


def drop_insertion(node):
    # После удаления блочной врезки собственные слова с двух сторон
    # не должны склеиваться, даже если издатель не оставил пробел в tail.
    if node.tail and not node.tail[0].isspace():
        node.tail = '\n\n' + node.tail
    node.drop_tree()


def native_author(main):
    articles = [n for n in main.iterancestors() if n.get('itemtype') in SCHEMA]
    if len(articles) != 1:
        return None
    article = articles[0]
    cards = article.xpath('./*[@itemprop="author"]')
    if len(cards) != 1 or cards[0].get('itemtype') not in PERSON or not safe(article):
        return None
    card = cards[0]
    names = card.xpath('./*[@itemprop="name"]')
    if (len(names) != 1 or len(card) != 1 or len(names[0])
            or (card.text or '').strip() or (names[0].tail or '').strip()
            or not names[0].text_content().strip()):
        return None
    return ' '.join(names[0].text_content().split())


def simple_comment(node, main):
    if (node.tag != 'div' or node.getparent() is not main or len(node) != 1
            or (node.text or '').strip() or node[0].tag != 'div'
            or not has(node[0], 'text') or (node[0].tail or '').strip()
            or not node[0].text_content().strip()):
        return False
    allowed = INLINE | {'div', 'p', 'ul', 'ol', 'li'}
    return all(n.tag in allowed and safe(n) for n in node.iter())


def speaker_facts(main, host):
    """Нейтральные атрибуты исходного DOM; текст/основная подпись не назначаются."""
    if main is None or host != 'texterra.ru':
        return dict(primary_author=None, insertions=[])
    facts = []
    for node in main.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," speccomment ")]'):
        facts.append(dict(xpath=node.getroottree().getpath(node), tag=node.tag,
                          data_name=node.get('data-name'), data_position=node.get('data-pos'),
                          text=' '.join(node.text_content().split()),
                          simple_shape=simple_comment(node, main)))
    return dict(primary_author=native_author(main), insertions=facts)


def service_invitation(node, main, url):
    # Только отдельный абзац-врезка с явной ссылкой-призывом на свою услугу.
    parent = node.getparent()
    if (node.tag != 'p' or not safe(node) or parent is None or parent.tag != 'div'
            or not has(parent, 'incut') or parent.getparent() is not main
            or not safe(parent) or any(n.tag not in INLINE or not safe(n) for n in node.iterdescendants())):
        return False
    links = node.xpath('.//a[@href]')
    if len(links) != 1 or len(links[0]) or normalized(links[0].text_content()) != 'обращайтесь':
        return False
    value = destination(links[0], url)
    if (value is None or value.hostname.removeprefix('www.') != 'texterra.ru'
            or not re.fullmatch(r'/services/[^?#]+', value.path) or not tracking_only(value)):
        return False
    text = ' '.join(node.text_content().split())
    return bool(re.fullmatch(r'Если вы (?:тоже )?хотите [^.!?]+, обращайтесь [^.!?]+\.', text))


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    counts = dict(removed_signed_guest_insertions=0, kept_primary_signed_insertions=0,
                  unresolved_signed_insertions=0, removed_article_body_promos=0,
                  removed_service_invitations=0)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host != 'texterra.ru':
        return before, metadata | counts | dict(clean_version=VERSION)
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    main, method = choose_main(tree, host)
    if main is None:
        main, method = choose_editorial_main(tree, host)
    if (main is None or method != metadata.get('extraction_method')
            or any(n.tag in SKIP | {'pre', 'code'} for n in main.iterancestors())
            or not (has(main, 'article-content') or main.get('itemprop') == 'articleBody')):
        return before, metadata | counts | dict(clean_version=VERSION)
    primary = native_author(main)
    primary_bound = bool(primary and signature(primary) == signature(metadata.get('author')))
    nodes = main.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," speccomment ")]')
    if retaining_quotations():
        counts['preserved_article_guest_insertions'] = len(nodes)
        counts['restored_guest_attributions'] = 0
        for node in nodes:
            name, position = node.get('data-name'), node.get('data-pos')
            if signature(name) and simple_comment(node, main):
                # Подпись опубликована в CMS-атрибутах той же реплики;
                # она не назначается основной подписью всей статьи.
                credit = html.Element('p')
                credit.text = name.strip() + (', ' + position.strip() if position and position.strip() else '')
                node.insert(0, credit)
                counts['restored_guest_attributions'] += 1
        nodes = []
    for node in nodes:
        name = node.get('data-name')
        if not primary_bound or not signature(name) or not simple_comment(node, main):
            counts['unresolved_signed_insertions'] += 1
        elif signature(name) == signature(primary):
            counts['kept_primary_signed_insertions'] += 1
        else:
            drop_insertion(node)
            counts['removed_signed_guest_insertions'] += 1
    for node in list(main):
        if not isinstance(node.tag, str):
            continue
        if (main.get('itemprop') == 'articleBody' and has(node, 'bytheway')
                and embedded_card(node, main, url) == 'removed_embedded_promos'):
            drop_insertion(node)
            counts['removed_article_body_promos'] += 1
        elif has(node, 'incut'):
            for paragraph in list(node):
                if service_invitation(paragraph, main, url):
                    drop_insertion(paragraph)
                    counts['removed_service_invitations'] += 1
    removed = sum(value for key, value in counts.items() if key.startswith('removed_'))
    if not removed and not counts.get('restored_guest_attributions'):
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
