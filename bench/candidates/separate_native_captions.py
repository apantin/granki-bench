"""Текстовые подписи в самостоятельном нативном figure поверх неизменной v64."""
from dataclasses import replace
from urllib.parse import urlsplit

from lxml import html

from . import terminal_feedback as parent
from .article_captions import only_added_captions, service_credit
from .caption_tables import primary_scope
from .figure_caption_normalization import PROTECTED
from .keyboard_chords import repair_markup
from .native_caption_repairs import canonical
from .quoted_captions import INLINE, EXCLUDED
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import decode, render

VERSION = 'clean-v65-separate-native-captions-candidate'
RECOVERY_FLAGS = (*parent.RECOVERY_FLAGS, 'unresolved_separate_native_captions')
COUNTERS = ('restored_separate_native_captions',)
TITLE = 'content-image-caption__title'
CREDIT = 'content-image-caption__author'


def classes(node):
    return set(node.get('class', '').split())


def description(node, main):
    chain = [node, *node.iterancestors()]
    if main not in chain:
        return None
    ancestors = chain[:chain.index(main) + 1]
    if any(n.tag in EXCLUDED | {'blockquote', 'q', 'cite'} or not safe(n)
           or n.get('style') or n.get('hidden') is not None
           or n.get('aria-hidden', '').lower() == 'true' for n in ancestors):
        return None
    if any(n.tag not in INLINE | {'p', 'br'} or not safe(n)
           or n.get('style') or n.get('hidden') is not None
           or n.get('aria-hidden', '').lower() == 'true' for n in node.iterdescendants()):
        return None
    return ' '.join(render(node).split())


def caption_parts(node, main):
    """Описание и фотокредит принадлежат собственным, различным ролям издателя."""
    figures = node.xpath('ancestor::figure[1]')
    if len(figures) != 1:
        return None
    figure = figures[0]
    chain = [node, *node.iterancestors()]
    if main not in chain or any(n.tag in {'blockquote', 'q', 'cite', 'pre', 'code'}
                               for n in chain[:chain.index(main) + 1]):
        return None
    titles = [n for n in node if n.tag == 'span' and classes(n) == {TITLE}]
    credits = [n for n in node if n.tag == 'span' and classes(n) == {CREDIT}]
    if (len(titles) != 1 or len(credits) > 1 or len(node) != len(titles) + len(credits)
            or (node.text or '').strip() or any((n.tail or '').strip() for n in node)
            or description(titles[0], main) is None
            or figure.xpath('.//figcaption') != [node]
            or canonical(figure.text_content()) != canonical(node.text_content())
            or any(n.tag not in {'figure', 'div', 'figcaption', 'span', 'p', 'br', 'svg', 'use'} | INLINE
                   for n in figure.iter())):
        return None
    for n in figure.iter():
        if n in credits:
            continue
        # Оформление пустого соседнего медиаконтейнера не скрывает подпись.
        # Все предки текстового описания уже проверены через description.
        if (not safe(n) or n.get('style') and n.text_content().strip()
                or n.get('hidden') is not None
                or n.get('aria-hidden', '').lower() == 'true'):
            return None
    # В кредитном span разрешена только сама нативная роль; скрытие, обработчики,
    # новые атрибуции и произвольная вложенная разметка по-прежнему запрещены.
    for credit in credits:
        clone = html.fromstring(html.tostring(credit, encoding='unicode'))
        clone.attrib.pop('class', None)
        if (not safe(clone) or clone.get('style') or clone.get('hidden') is not None
                or clone.get('aria-hidden', '').lower() == 'true'
                or any(n.tag not in INLINE | {'p', 'br'} or not safe(n) or n.get('style')
                       or n.get('hidden') is not None or n.get('aria-hidden', '').lower() == 'true'
                       for n in credit.iterdescendants())):
            return None
    value = description(titles[0], main)
    if not value or service_credit(value):
        return None
    return figure, value


def recover(content, url, before, metadata, *, normalize_label=None):
    if metadata.get('clean_version') != parent.VERSION:
        raise ValueError('Самостоятельные нативные подписи требуют результата v64')
    # Новые версии могут согласовать описание с прежним отделением кредитов.
    # Без явного параметра историческая v65 сохраняет точное поведение.
    if normalize_label is None:
        normalize_label = lambda value: value
    counts = dict(clean_version=VERSION, restored_separate_native_captions=0,
                  unresolved_separate_native_captions=0)
    if ((urlsplit(url).hostname or '').removeprefix('www.') != 'vc.ru'
            or any(metadata.get(k) for k in parent.RECOVERY_FLAGS)):
        return before, metadata | counts
    tree = html.fromstring(repair_markup(decode(content))[0])
    main, method = primary_scope(tree, url)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts
    original = canonical(before.raw); selected = []; ambiguous = False
    for node in main.xpath('.//figcaption'):
        if 'content-image-caption' not in classes(node):
            continue
        titles = node.xpath('./span[contains(concat(" ",normalize-space(@class)," "),'
                            '" content-image-caption__title ")]')
        if not titles or all(canonical(normalize_label(render(n))) in original for n in titles):
            continue
        # Издатель иногда кладёт явный источник фотографии в поле title.
        # Это уже известная служебная роль, а не утрата описания.
        if len(titles) == 1 and service_credit(render(titles[0])):
            continue
        parts = caption_parts(node, main)
        if parts is None:
            ambiguous = True
        else:
            figure, value = parts
            value = normalize_label(value)
            if value:
                selected.append((figure, value))
    if ambiguous:
        return before, metadata | counts | dict(unresolved_separate_native_captions=1)
    if not selected:
        return before, metadata | counts
    labels = []
    for figure, value in selected:
        paragraph = html.Element('p'); paragraph.text = value; paragraph.tail = figure.tail
        figure.getparent().replace(figure, paragraph); labels.append(value)
    after, fresh = parent.extract(html.tostring(tree, encoding='unicode'), url)
    if (before.code_blocks != after.code_blocks
            or any(metadata.get(k) != fresh.get(k) for k in PROTECTED)
            or not only_added_captions(before.raw, after.raw, labels)
            or not only_added_captions(before.norm, after.norm,
                                       [typography(v).replace('\u00ad', '') for v in labels])):
        return before, metadata | counts | dict(unresolved_separate_native_captions=1)
    # Удержания относятся к исходному HTML и уже проверены до преобразования.
    # Повторный запуск на искусственном DOM может менять старые эвристические
    # счётчики; результат принимается только по строгой прибавке нативных слов
    # и сохранности атрибуции/кода. Все исходные флаги остаются прежними.
    return replace(before, raw=after.raw, norm=after.norm), metadata | counts | dict(
        restored_separate_native_captions=len(labels))


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *parent.extract(content, url))
