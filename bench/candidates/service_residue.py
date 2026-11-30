"""Типизированные подписи и пустая нумерация фотографий поверх неизменной v33."""
import re
from urllib.parse import urlsplit

from lxml import html

from .body_tails import extract as previous
from .keyboard_chords import repair_markup
from .publication_cleanup import normalized
from .text_tables import safe
from ..html_structure import choose_main, choose_editorial_main, decode
from ..publication_body import bind, has

VERSION = 'clean-v34-service-residue-candidate'
COUNTERS = ('removed_typed_image_captions', 'removed_terminal_flat_signatures',
            'removed_empty_photo_ordinals', 'unresolved_service_residue')
INLINE = {'a', 'span', 'b', 'strong', 'em', 'i', 'u', 's', 'small', 'abbr'}


def picture(node):
    if not safe(node) or (node.text or '').strip():
        return False
    if node.tag == 'img':
        return not len(node)
    return (node.tag == 'a' and len(node) == 1 and node[0].tag == 'img'
            and picture(node[0]) and not (node[0].tail or '').strip())


def image_captions(main):
    removed = 0
    for caption in list(main.xpath('.//*[@itemprop="caption"]')):
        parent = caption.getparent()
        if (caption.tag not in {'p', 'div', 'span'} or not safe(caption)
                or parent is main or parent.tag != 'div' or not safe(parent)
                or len(parent) != 2 or parent[1] is not caption
                or not picture(parent[0]) or (parent.text or '').strip()
                or (parent[0].tail or '').strip() or (caption.tail or '').strip()
                or any(n.tag not in INLINE or not safe(n) for n in caption.iterdescendants())):
            continue
        parents = []
        for parent_node in caption.iterancestors():
            if parent_node is main:
                break
            parents.append(parent_node)
        if any(n.tag in {'blockquote', 'q', 'pre', 'code', 'table', 'aside'}
               or not safe(n) for n in parents):
            continue
        img = parent[0] if parent[0].tag == 'img' else parent[0][0]
        label = normalized(caption.text_content())
        if not label or label not in {normalized(img.get('alt', '')), normalized(img.get('title', ''))}:
            continue
        caption.drop_tree()
        removed += 1
    return removed


def following_is_empty(node):
    for sibling in node.itersiblings():
        if (sibling.tail or '').strip():
            return False
        if not isinstance(sibling.tag, str) or sibling.tag in {'script', 'style', 'noscript'} or has(sibling, 'zen_inv'):
            continue
        if sibling.tag in {'img', 'pre', 'code', 'table'} or sibling.xpath('.//img|.//pre|.//code|.//table') or sibling.text_content().strip():
            return False
    return True


def flat_signature(main, author):
    if not author:
        return 0
    for node in main.xpath('./br'):
        value = (node.tail or '').strip()
        if (len(node) or (node.text or '').strip() or not safe(node)
                or not re.fullmatch(r'(?:[А-ЯЁ]\.\s*){1,2}[А-ЯЁ][А-Яа-яЁё-]+', value)
                or normalized(value.replace('.', ' ')) != normalized(author.replace('.', ' '))
                or not following_is_empty(node)):
            continue
        node.tail = None
        return 1
    return 0


def next_picture(node):
    for sibling in node.itersiblings():
        if (sibling.tag == 'br' and safe(sibling) and not len(sibling)
                and not (sibling.text or '').strip() and not (sibling.tail or '').strip()):
            continue
        return picture(sibling)
    return False


def empty_photo_ordinals(main):
    labels = []
    for node in main.xpath('./br'):
        match = re.fullmatch(r'([0-9]{1,3})\.(?:\s+(.+))?', (node.tail or '').strip())
        if not match:
            continue
        if len(node) or (node.text or '').strip() or not safe(node):
            return 0
        if not next_picture(node):
            if match[2] is None:
                return 0
            continue  # Собственный номерной абзац, например перед видео, остаётся.
        labels.append((int(match[1]), node, match[2]))
    # Роль задаётся соседством с фотографией, а не правильностью нумерации.
    # Обычный список, одиночное число и неподтверждённые пустые строки остаются.
    numbers = [n for n, _, _ in labels]
    if len(set(numbers)) < 2:
        return 0
    removed = 0
    for _, node, prose in labels:
        if prose is None:
            node.tail = None
            removed += 1
    return removed


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    counts = dict.fromkeys(COUNTERS, 0)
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
    if main is None or method != metadata.get('extraction_method') or not safe(main):
        return before, metadata | counts | dict(clean_version=VERSION)
    counts['removed_typed_image_captions'] = image_captions(main)
    if host == 'zavtra.ru' and bound is not None:
        counts['removed_terminal_flat_signatures'] = flat_signature(main, metadata.get('author'))
    if host.endswith('.livejournal.com') and main.tag == 'article' and has(main, 'b-singlepost-body'):
        counts['removed_empty_photo_ordinals'] = empty_photo_ordinals(main)
    if not any(counts.values()):
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    if after.get('extraction_method') != method or clean.code_blocks != before.code_blocks:
        return before, metadata | dict.fromkeys(COUNTERS, 0) | dict(
            unresolved_service_residue=1, clean_version=VERSION)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
