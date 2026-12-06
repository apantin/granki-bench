"""Содержательные подписи поверх v47; один figcaption не доказывает credit."""
from collections import Counter
import re
from urllib.parse import urlsplit

from lxml import html

from .quoted_captions import extract as previous, VERSION as PARENT, QUOTED, visible_inline
from .keyboard_chords import repair_markup
from ..cleaning import typography
from ..html_structure import choose_editorial_main, choose_main, decode
from ..publication_body import bind
from ..quotation_policy import quote_figure

VERSION = 'clean-v48-article-captions-candidate'
MEDIA_CREDIT = re.compile(
    r'^(?:(?:Фото(?:графи[яи])?|Снимок|Илл\.|Иллюстраци[яи]|Изображение|Источник)\s*:'
    r'|Автор\s+(?:фото|фотографии|снимка|иллюстрации|изображения|работы)\s*[:—–-])\s*\S', re.I)
OWNER = r'[A-ZА-ЯЁ0-9][\w.-]*(?:\s+[A-ZА-ЯЁ0-9][\w.-]*)*'
NAMED_CREDIT = re.compile(
    r'(?:Автор (?:фото|фотографии|снимка|иллюстрации|изображения|работы)\s+'
    + OWNER + r'|(?:©|\([cс]\))\s*' + OWNER + r'|'
    + OWNER + r'\s*(?:©|\([cс]\))\s*' + OWNER + r')\.?')
EMBEDDED_CREDIT = re.compile(
    r'\s[—–-]\s*(?:Фото(?:графи[яи])?|Источник|Иллюстраци[яи])\s*:\s*\S', re.I)


def service_credit(value):
    """Только явный фотокредит/источник; «Автор:» и знак © в прозе недостаточны."""
    value = ' '.join(value.split())
    return bool(MEDIA_CREDIT.search(value) or NAMED_CREDIT.fullmatch(value))


def tokens(value):
    return Counter(re.findall(r'\w+|[^\w\s]', value))


def only_added_captions(before, after, labels):
    """Все прежние слова/знаки в прежнем порядке; прибавка ровно из подписей.

    Подпоследовательность не зависит от того, к какому повтору одинакового
    слова diff привяжет соседние подписи. Границы пробельных абзацев незначимы.
    """
    old = re.findall(r'\w+|[^\w\s]', before)
    new = re.findall(r'\w+|[^\w\s]', after)
    if Counter(new) != Counter(old) + tokens(' '.join(labels)):
        return False
    iterator = iter(new)
    return all(any(current == expected for current in iterator) for expected in old)


def recover(content, url, before, metadata):
    """Расширение проверенного v47. Привязку кэша к входам проверяет вызывающий код."""
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Восстановление подписей требует результата v47')
    counts = dict(clean_version=VERSION, preserved_article_captions=0,
                  article_caption_layout_notes=0, unresolved_article_caption_recovery=0)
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
        counts['article_caption_layout_notes'] = int(bool(tree.xpath('//figcaption')))
        return before, metadata | counts
    restored = []
    for node in main.xpath('.//figcaption'):
        if node.getparent() is not None and quote_figure(node.getparent()):
            continue
        value = ' '.join(node.text_content().split())
        if not value or service_credit(value):
            continue
        if not visible_inline(node, main):
            counts['article_caption_layout_notes'] += 1
            continue
        # Успешная v47 уже сохранила все безопасные полные цитатные подписи.
        if QUOTED.fullmatch(value) and metadata.get('preserved_quotation_captions'):
            continue
        node.tag = 'blockquote'
        restored.append(value)
    if not restored:
        return before, metadata | counts
    after, new_metadata = previous(html.tostring(tree, encoding='unicode'), url)
    if (after.code_blocks != before.code_blocks
            or not only_added_captions(before.raw, after.raw, restored)
            or not only_added_captions(before.norm, after.norm, [typography(v) for v in restored])
            or any(new_metadata.get(key) != metadata.get(key)
                   for key in ['author', 'author_method', 'title', 'date', 'extraction_method'])):
        return before, metadata | counts | dict(unresolved_article_caption_recovery=len(restored))
    new_metadata['recovered_keyboard_chord_markup'] = chords
    return after, new_metadata | counts | dict(preserved_article_captions=len(restored))


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    return recover(content, url, before, metadata)
