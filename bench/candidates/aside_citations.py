"""Нормативные ссылки во врезках статьи; служебное соседство не переносится."""
from copy import deepcopy
import re
from urllib.parse import urlsplit

from lxml import html

from .caption_credits import extract as previous, VERSION as PARENT
from .article_captions import only_added_captions
from .keyboard_chords import repair_markup
from .quoted_captions import INLINE
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import choose_editorial_main, choose_main, decode
from ..publication_body import bind
from ..publisher_roles import repair as publisher_repair

VERSION = 'clean-v50-aside-citations-candidate'
MARKER = re.compile(
    r'(?<!\w)(?:ст\.|стать[яи]|ч\.|п\.)\s*\d|'
    r'(?<!\w)(?:НК|ГК|ТК|СК|УК|КоАП|АПК|ГПК|ЖК|БК)\s+РФ(?!\w)', re.I)
EXCLUDED = {'nav', 'footer', 'header', 'form', 'button', 'pre', 'code',
            'table', 'script', 'style', 'noscript', 'template'}
SERVICE = {'advertisement', 'advert', 'promo', 'subscription', 'related',
           'inline-level', 'tile', 'button_plashka'}
ACTION = re.compile(r'\b(?:подпишитесь|подписаться|купите|промокод|'
                    r'закажите|зарегистрируйтесь)\b|^\s*читайте\s+также\b', re.I)


def visible(node, main):
    chain = [node, *node.iterancestors()]
    chain = chain[:chain.index(main) + 1]
    return (all(n.tag not in EXCLUDED and safe(n) and not n.get('style')
                and n.get('hidden') is None and n.get('aria-hidden') != 'true'
                and not SERVICE.intersection(n.get('class', '').split())
                and not n.get('data-component-name')
                and n.get('role') != 'navigation'
                for n in chain)
            and all(n.tag in INLINE | {'sup', 'sub', 'br'} and safe(n)
                    and not n.get('style') and n.get('hidden') is None
                    and n.get('aria-hidden') != 'true' for n in node.iterdescendants()))


def recover(content, url, before, metadata):
    """Вызвавший обязан связать кэш v49 с тем же исходником и окружением."""
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Восстановление боковых ссылок требует результата v49')
    counts = dict(clean_version=VERSION, preserved_aside_citations=0,
                  aside_citation_layout_notes=0, unresolved_aside_citation_recovery=0)
    if any(metadata.get(k) for k in ['unresolved_article_caption_recovery',
                                     'unresolved_quotation_caption_recovery',
                                     'unresolved_caption_credit_cleanup']):
        return before, metadata | counts
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host != 'journal.tinkoff.ru':
        return before, metadata | counts
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    bound = bind(tree, host)
    if bound is not None:
        main, method = bound['main'], bound['method']
    else:
        main, method = choose_main(tree, host)
        if main is None:
            main, method = choose_editorial_main(tree, host)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts | dict(aside_citation_layout_notes=int(
            any(MARKER.search(n.text_content()) for n in tree.xpath('//aside//p'))))
    restored = []
    retained = {}
    for node in main.xpath('.//p'):
        chain = list(node.iterancestors())
        chain = chain[:chain.index(main)]
        asides = [n for n in chain if n.tag == 'aside']
        value = ' '.join(node.text_content().split())
        if not asides or not MARKER.search(value):
            continue
        outer = asides[-1]
        if outer not in retained:
            shadow = html.Element('div')
            shadow.append(deepcopy(outer))
            retained[outer] = bool(publisher_repair(shadow, host)['restored_publisher_asides'])
        # Старый путь уже сохраняет простую одноабзацную врезку без ссылок.
        if retained[outer]:
            continue
        if not visible(node, main) or ACTION.search(value):
            counts['aside_citation_layout_notes'] += 1
            continue
        paragraph = html.Element('p')
        paragraph.text = value
        outer.addprevious(paragraph)
        restored.append(value)
    if not restored:
        return before, metadata | counts
    after, new_metadata = previous(html.tostring(tree, encoding='unicode'), url)
    if (after.code_blocks != before.code_blocks
            or not only_added_captions(before.raw, after.raw, restored)
            or not only_added_captions(before.norm, after.norm, [typography(v) for v in restored])
            or any(new_metadata.get(k) != metadata.get(k)
                   for k in ['author', 'author_method', 'title', 'date', 'extraction_method'])):
        return before, metadata | counts | dict(unresolved_aside_citation_recovery=len(restored))
    new_metadata['recovered_keyboard_chord_markup'] = chords
    return after, new_metadata | counts | dict(preserved_aside_citations=len(restored))


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *previous(content, url))
