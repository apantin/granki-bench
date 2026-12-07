"""Однозначная ссылка-источник в хвосте подписи к иллюстрации поверх v52."""
import re
from urllib.parse import urljoin, urlsplit

from lxml import html

from .publisher_promotions import extract as previous, VERSION as PARENT, visible, RECOVERY_FLAGS as PARENT_FLAGS
from .caption_credits import only_removed
from .keyboard_chords import repair_markup
from ..cleaning import typography
from ..html_structure import choose_main, choose_editorial_main, decode
from ..publication_body import bind

VERSION = 'clean-v53-linked-caption-credits-candidate'
SOURCE = re.compile(r'(?<!\w)Источник:\s*', re.I)
NAME = re.compile(r'[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*')
RECOVERY_FLAGS = (*PARENT_FLAGS, 'unresolved_publisher_promotion_cleanup')


def linked_tail(node, main, url):
    """Только подпись изображения, явный хвост и совпавшие имя/домен ссылки."""
    chain = [node, *node.iterancestors()]
    chain = chain[:chain.index(main) + 1]
    figure = next((n for n in chain if n.tag == 'figure'), None)
    if (node.tag != 'figcaption' or figure is None
            or not figure.xpath('.//img|.//svg|.//picture')
            or figure.xpath('.//blockquote|.//cite|.//q|.//*[@itemprop="author"]')
            or any(n.tag in {'blockquote', 'cite', 'q'} or n.get('itemprop') == 'author'
                   for n in chain)):
        return None
    value = ' '.join(node.text_content().split())
    for match in SOURCE.finditer(value):
        keep = value[:match.start()].rstrip()
        if not keep or keep[-1] not in '.!?':
            continue
        # Ссылка должна быть именно последним дочерним элементом после
        # маркера, а не одноимённой ссылкой из содержательного описания.
        if not len(node):
            continue
        link = node[-1]
        lead = link.getprevious().tail if link.getprevious() is not None else node.text
        if (link.tag != 'a' or not link.get('href')
                or not re.search(r'(?<!\w)Источник:\s*$', lead or '', re.I)
                or not re.fullmatch(r'\s*\.?\s*', link.tail or '')):
            continue
        name = ' '.join(link.text_content().split())
        if not NAME.fullmatch(name) or not re.fullmatch(re.escape(name) + r'\.?', value[match.end():]):
            continue
        try:
            target = urlsplit(urljoin(url, link.get('href')))
            target.port
            host = (target.hostname or '').removeprefix('www.')
            own_host = (urlsplit(url).hostname or '').removeprefix('www.')
            if (target.scheme in {'http', 'https'} and not target.username and not target.password
                    and '.' in host and host != own_host and host.split('.')[0] == name.lower()):
                return value, keep, value[len(keep):]
        except ValueError:
            continue
    return None


def recover(content, url, before, metadata):
    """Кэш v52 и исходник до вызова удостоверяет вызывающий код."""
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Связанный источник подписи требует результата v52')
    counts = dict(clean_version=VERSION, separated_linked_caption_credits=0,
                  linked_caption_credit_layout_notes=0, unresolved_linked_caption_credit_cleanup=0)
    if any(metadata.get(k) for k in RECOVERY_FLAGS):
        return before, metadata | counts
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    bound = bind(tree, host)
    if bound is not None:
        main, method = bound['main'], bound['method']
    else:
        main, method = choose_main(tree, host)
        if main is None:
            main, method = choose_editorial_main(tree, host)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts
    original = ' '.join(before.raw.split())
    removed = []
    for node in main.xpath('.//figcaption'):
        selected = linked_tail(node, main, url)
        if selected is None or selected[0] not in original:
            continue
        if not visible(node, main):
            counts['linked_caption_credit_layout_notes'] += 1
            continue
        _, keep, cut = selected
        for child in list(node):
            node.remove(child)
        node.text = keep
        removed.append(cut)
    if not removed:
        return before, metadata | counts
    after, fresh = previous(html.tostring(tree, encoding='unicode'), url)
    if (after.code_blocks != before.code_blocks
            or any(fresh.get(k) for k in RECOVERY_FLAGS)
            or not only_removed(before.raw, after.raw, removed)
            or not only_removed(before.norm, after.norm, [typography(v) for v in removed])
            or any(fresh.get(k) != metadata.get(k)
                   for k in ['author', 'author_method', 'title', 'date', 'extraction_method'])):
        return before, metadata | counts | dict(unresolved_linked_caption_credit_cleanup=len(removed))
    return after, metadata | counts | dict(separated_linked_caption_credits=len(removed),
                                          recovered_keyboard_chord_markup=chords)


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *previous(content, url))
