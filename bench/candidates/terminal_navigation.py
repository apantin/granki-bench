"""Конечная типизированная навигация издателя поверх неизменной v39."""
import re
from urllib.parse import urlsplit

from lxml import html

from .comment_results import extract as previous
from .keyboard_chords import repair_markup
from .navigation import destination, tracking_only
from .text_tables import safe
from ..html_structure import SKIP, choose_main, choose_editorial_main, decode
from ..publication_body import bind, has

VERSION = 'clean-v40-terminal-navigation-candidate'
COUNTERS = ('removed_terminal_community_buttons', 'unresolved_terminal_community_buttons')


def community_button(node, main, url):
    if (node.getparent() is not main or node.getnext() is not None
            or (node.tail or '').strip() or (node.text or '').strip()
            or set(node.attrib) != {'class'} or set(node.get('class', '').split()) != {'but_pod'}
            or len(node) != 1):
        return False
    link = node[0]
    if (link.tag != 'a' or len(link) or (link.tail or '').strip()
            or not link.text_content().strip() or not safe(link)
            or set(link.get('class', '').split()) != {'btn_share'}
            or set(link.attrib) - {'class', 'href', 'target', 'rel'}):
        return False
    value = destination(link, url)
    return bool(value is not None and value.hostname.removeprefix('www.') == 'vk.com'
                and re.fullmatch(r'/[A-Za-z0-9_]+/?', value.path) and tracking_only(value))


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    counts = dict.fromkeys(COUNTERS, 0)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host != 'texterra.ru':
        return before, metadata | counts | dict(clean_version=VERSION)
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    bound = bind(tree, host)
    if bound is not None:
        main, method = bound['main'], bound['method']
    else:
        main, method = choose_main(tree, host)
        if main is None:
            main, method = choose_editorial_main(tree, host)
    if (main is None or method != metadata.get('extraction_method')
            or not has(main, 'article-content')
            or any(n.tag in SKIP | {'pre', 'code', 'q'} or not safe(n) or n.get('style')
                   or n.get('hidden') is not None or n.get('aria-hidden') == 'true'
                   for n in [main, *main.iterancestors()])):
        return before, metadata | counts | dict(clean_version=VERSION)
    for node in list(main.xpath('./div')):
        if not has(node, 'but_pod'):
            continue
        if community_button(node, main, url):
            node.drop_tree()
            counts['removed_terminal_community_buttons'] += 1
        else:
            counts['unresolved_terminal_community_buttons'] += 1
    if not counts['removed_terminal_community_buttons']:
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    if after.get('extraction_method') != method or clean.code_blocks != before.code_blocks:
        return before, metadata | dict.fromkeys(COUNTERS, 0) | dict(
            unresolved_terminal_community_buttons=1, clean_version=VERSION)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
