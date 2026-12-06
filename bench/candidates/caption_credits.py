"""Явный служебный хвост подписи отделяется без потери её содержания."""
from collections import Counter
import re
import unicodedata
from urllib.parse import urlsplit

from lxml import html

from .article_captions import extract as previous, VERSION as PARENT
from .keyboard_chords import repair_markup
from .quoted_captions import visible_inline
from ..cleaning import typography
from ..html_structure import choose_editorial_main, choose_main, decode
from ..publication_body import bind
from ..quotation_policy import quote_figure

VERSION = 'clean-v49-caption-credits-candidate'
MARKER = re.compile(r'(?<!\w)(?:Фото(?:графия)?|Источник)(?:\s*:\s*|\s+)', re.I)
PERSON = re.compile(r'[A-ZА-ЯЁ][\w.-]*(?:\s+[A-ZА-ЯЁ][\w.-]*){1,4}')
DOMAIN = re.compile(r'(?:https?://)?[A-Za-z0-9][A-Za-z0-9.-]+\.[A-Za-z]{2,}(?:/[\w./-]*)?')
LOGO_SOURCE = re.compile(
    r'(?:Логотип компании|Изображение|Иллюстрация|Фотография)\s*,?\s+'
    r'(?:взят[ао]?|получен[ао]?|скачан[ао]?)\s+с\s+официального\s+сайта\.?', re.I)


def blank(value):
    return all(c.isspace() or unicodedata.category(c) == 'Cf' for c in value)


def owner(value):
    """Именованный credit, не произвольное предложение после слова «Фото»."""
    value = value.strip().rstrip('.')
    if DOMAIN.fullmatch(value) or PERSON.fullmatch(value):
        return True
    name = value.split(' / ', 1)
    if len(name) == 2 and PERSON.fullmatch(name[0]) and (
            DOMAIN.fullmatch(name[1]) or re.fullmatch(r'[A-ZА-ЯЁ][\w.-]*', name[1])):
        return True
    name = value.split(' для ', 1)
    if len(name) == 2 and PERSON.fullmatch(name[0]) and re.fullmatch(r'«[^«»\n]{1,80}»', name[1]):
        return True
    if re.fullmatch(r'архив (?:проекта|фонда)(?: «[^«»\n]{1,80}»)?', value, re.I):
        return True
    # Короткая аббревиатура организации, включая смешанный регистр.
    return bool(re.fullmatch(r'[A-Za-zА-Яа-яЁё]{2,16}', value)
                and sum(c.isupper() for c in value) >= 2)


def separate(value):
    """Возвращает точные сохраняемую и удаляемую части или None.

    Обычная подпись, голое имя, © и атрибуция цитаты не классифицируются
    по одному наличию имени или тега. Применяется только к нативной подписи.
    """
    if value and blank(value):
        return '', value
    visible = value.rstrip(''.join(c for c in value if unicodedata.category(c) == 'Cf')).strip()
    if LOGO_SOURCE.fullmatch(visible):
        return '', value
    for match in MARKER.finditer(value):
        prefix = value[:match.start()].rstrip()
        if prefix and prefix[-1] not in '.!?—–-':
            continue
        if not owner(value[match.end():]):
            continue
        keep = prefix.rstrip('—–-').rstrip()
        return keep, value[len(keep):]
    return None


def only_removed(before, after, removed):
    old = re.findall(r'\w+|[^\w\s]', before)
    new = re.findall(r'\w+|[^\w\s]', after)
    cut = Counter(re.findall(r'\w+|[^\w\s]', ' '.join(removed)))
    if Counter(old) != Counter(new) + cut:
        return False
    iterator = iter(old)
    return all(any(current == expected for current in iterator) for expected in new)


def recover(content, url, before, metadata):
    """Применить к проверенной v48; удостоверение кэша — обязанность вызывающего."""
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Отделение фотокредитов требует результата v48')
    counts = dict(clean_version=VERSION, separated_caption_credits=0,
                  removed_blank_captions=0, caption_credit_layout_notes=0,
                  unresolved_caption_credit_cleanup=0)
    if any(metadata.get(k) for k in ['unresolved_article_caption_recovery',
                                     'unresolved_quotation_caption_recovery']):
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
        return before, metadata | counts | dict(caption_credit_layout_notes=int(bool(tree.xpath('//figcaption'))))
    removed = []
    edits = blanks = 0
    original = ' '.join(before.raw.split())
    for node in main.xpath('.//figcaption'):
        if node.getparent() is not None and quote_figure(node.getparent()):
            continue
        value = ' '.join(node.text_content().split())
        parts = separate(value)
        if parts is None or value not in original:
            continue
        if not visible_inline(node, main):
            counts['caption_credit_layout_notes'] += 1
            continue
        keep, cut = parts
        if keep:
            for child in list(node):
                node.remove(child)
            node.text = keep
        else:
            node.drop_tree()
        removed.append(cut)
        blanks += int(blank(value))
        edits += int(not blank(value))
    if not removed:
        return before, metadata | counts
    after, new_metadata = previous(html.tostring(tree, encoding='unicode'), url)
    if (after.code_blocks != before.code_blocks
            or not only_removed(before.raw, after.raw, removed)
            or not only_removed(before.norm, after.norm, [typography(v) for v in removed])
            or any(new_metadata.get(k) != metadata.get(k)
                   for k in ['author', 'author_method', 'title', 'date', 'extraction_method'])):
        return before, metadata | counts | dict(unresolved_caption_credit_cleanup=len(removed))
    new_metadata['recovered_keyboard_chord_markup'] = chords
    return after, new_metadata | counts | dict(separated_caption_credits=edits,
                                               removed_blank_captions=blanks)


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *previous(content, url))
