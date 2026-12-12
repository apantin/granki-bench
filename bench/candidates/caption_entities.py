"""Описания галерей с однократным HTML-декодированием поверх неизменной v61."""
import re

from lxml import html

from . import body_completion as parent
from .article_captions import only_added_captions, service_credit, EMBEDDED_CREDIT
from .aside_citations import EXCLUDED, SERVICE
from .caption_tables import primary_scope
from .keyboard_chords import repair_markup
from .native_body_repairs import caption_style, preserved
from .native_caption_repairs import canonical, UI_LABEL
from .reviewed_body_repairs import credit_parts
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import decode

VERSION = 'clean-v63-caption-entities-candidate'
RECOVERY_FLAGS = (*parent.RECOVERY_FLAGS, 'unresolved_fotorama_captions')
COUNTERS = ('restored_fotorama_captions', 'checked_fotorama_galleries',
            'fotorama_caption_layout_notes')
HIDDEN = re.compile(r'(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse))'
                    r'\s*(?:!important)?\s*(?:;|$)', re.I)


def gallery(node):
    return any(c == 'fotorama' or c.startswith(('fotorama--', 'fotorama__', 'fotorama-'))
               for c in node.get('class', '').split())


def active(node, main):
    chain = [node, *node.iterancestors()]
    if main not in chain:
        return False
    return all(n.tag not in (EXCLUDED - {'table'}) and n.get('hidden') is None
               and n.get('aria-hidden', '').lower() != 'true'
               and not HIDDEN.search(n.get('style', ''))
               and not SERVICE.intersection(n.get('class', '').split())
               for n in chain[:chain.index(main) + 1])


def caption_text(value):
    """Только текст и простая типографика в атрибуте; непрозрачные данные не читаются."""
    if not value.strip():
        return canonical(value)
    # Атрибуты виджета содержат HTML-текст даже без вложенных тегов.
    # Один проход парсера раскрывает &nbsp; и числовые ссылки; повторное
    # декодирование превратило бы экранированный буквальный текст в разметку.
    node = html.fragment_fromstring(value, create_parent='div')
    for child in node.iterdescendants():
        if (child.tag not in {'span', 'b', 'strong', 'i', 'em', 'br'}
                or not safe(child) or set(child.attrib) - {'class'}
                or child.get('class') not in {None, 'ruble'}):
            raise ValueError('unsupported-caption-inline-markup')
    return canonical(node.text_content())


def meaningful(value):
    # Короткое название или год тоже могут быть содержательной подписью.
    return (any(c.isalnum() for c in value) and not service_credit(value)
            and not UI_LABEL.fullmatch(value)
            and not value.startswith(('https://', 'http://', '//'))
            and not re.fullmatch(r'\S+\.(?:png|jpe?g|gif|webp|svg)', value, re.I))


def labels(node, main):
    """Разные описательные атрибуты сохраняются; одинаковые не дублируются."""
    result = []
    for image in node.xpath('.//img'):
        if not active(image, main):
            continue
        values = []
        for field in ('alt', 'title', 'data-caption'):
            value = caption_text(image.get(field, ''))
            parts = credit_parts(value)
            if parts is not None:
                value = canonical(parts[0])
            if meaningful(value) and value not in values:
                values.append(value)
        result.extend(values)
    return result


def simple_gallery(node, main):
    chain = [node, *node.iterancestors()]
    if (node.tag != 'div' or 'fotorama' not in node.get('class', '').split()
            or not active(node, main) or not node.xpath('./img')
            or node.text_content().strip()
            or any(n.tag == 'table' for n in chain[:chain.index(main) + 1])
            or any(n.tag not in {'img', 'br'} or len(n) for n in node)):
        return False
    return all(safe(n) and caption_style(n)
               for n in [*chain[:chain.index(main) + 1], *node.iterdescendants()])


def recover(content, url, before, metadata):
    """Только проверенная прибавка подписей; прежние байты и запреты не ослабляются."""
    if metadata.get('clean_version') != parent.VERSION:
        raise ValueError('Подписи галерей требуют результата v61')
    counts = dict.fromkeys(COUNTERS, 0) | dict(clean_version=VERSION,
                                             unresolved_fotorama_captions=0)
    if any(metadata.get(k) for k in parent.RECOVERY_FLAGS):
        return before, metadata | counts
    tree = html.fromstring(repair_markup(decode(content))[0])
    main, method = primary_scope(tree, url)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts
    nodes = [n for n in main.iter() if isinstance(n.tag, str) and gallery(n)]
    candidates = set(nodes)
    roots = [n for n in nodes if not candidates.intersection(n.iterancestors())]
    added, seen = [], canonical(before.raw)

    def fail():
        return before, metadata | counts | dict(
            restored_fotorama_captions=0, clean_version=VERSION,
            unresolved_fotorama_captions=1)

    for node in roots:
        if not active(node, main):
            continue
        try:
            captions = labels(node, main)
        except ValueError:
            return fail()
        if not simple_gallery(node, main):
            counts['fotorama_caption_layout_notes'] += 1
            if any(canonical(label) not in seen for label in captions):
                return fail()
            continue
        counts['checked_fotorama_galleries'] += 1
        for label in captions:
            if canonical(label) in seen:
                continue
            paragraph = html.Element('p')
            paragraph.text = label
            node.addprevious(paragraph)
            added.append(label)
            seen += '\n' + canonical(label)
            counts['restored_fotorama_captions'] += 1
            # Неоднозначный смешанный источник сохраняется целиком, с hold.
            if EMBEDDED_CREDIT.search(label):
                counts['unresolved_fotorama_captions'] = 1
    if not added:
        return before, metadata | counts
    after, fresh = parent.extract(html.tostring(tree, encoding='unicode'), url)
    if (not preserved(before, after, metadata, fresh)
            or not only_added_captions(before.raw, after.raw, added)
            or not only_added_captions(before.norm, after.norm,
                                       [typography(v).replace('\u00ad', '') for v in added])):
        return fail()
    return after, metadata | counts


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *parent.extract(content, url))
