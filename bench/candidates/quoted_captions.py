"""Явные цитаты в подписях поверх неизменной v46; не автоматический допуск."""
from collections import Counter
import re
from urllib.parse import urlsplit

from lxml import html

from .article_quotations import extract as previous
from .blog_residue import only_removed_labels
from .keyboard_chords import repair_markup
from .text_tables import safe
from ..html_structure import choose_editorial_main, choose_main, decode
from ..publication_body import bind
from ..quotation_policy import quote_figure

VERSION = 'clean-v47-quoted-captions-candidate'
INLINE = {'a', 'span', 'em', 'i', 'strong', 'b', 'u', 'small', 'abbr'}
EXCLUDED = {'nav', 'aside', 'footer', 'form', 'button', 'pre', 'code',
            'table', 'script', 'style', 'noscript', 'template'}
QUOTED = re.compile(r'(?:«[^«»]+»|“[^“”]+”|„[^„“]+“|"[^"]+")'
                    r'\s*(?:\([cс]\)|©)?', re.I)
OPENERS = '«“„"'


def visible_inline(node, main):
    chain = [node, *node.iterancestors()]
    chain = chain[:chain.index(main) + 1]
    return (all(n.tag not in EXCLUDED and safe(n) and not n.get('style')
                and n.get('hidden') is None and n.get('aria-hidden') != 'true'
                for n in chain)
            and all(n.tag in INLINE and safe(n) and not n.get('style')
                    and n.get('hidden') is None and n.get('aria-hidden') != 'true'
                    for n in node.iterdescendants()))


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    counts = dict(preserved_quotation_captions=0, quotation_caption_layout_notes=0,
                  unresolved_quotation_caption_recovery=0, clean_version=VERSION)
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
        return before, metadata | counts | dict(quotation_caption_layout_notes=int(
            any(' '.join(n.text_content().split()).startswith(tuple(OPENERS))
                for n in tree.xpath('//figcaption'))))
    restored = []
    for node in main.xpath('.//figcaption'):
        # Подпись внутри обычной цитатной figure уже сохраняется в v46.
        if node.getparent() is not None and quote_figure(node.getparent()):
            continue
        value = ' '.join(node.text_content().split())
        if not value.startswith(tuple(OPENERS)):
            continue
        if not QUOTED.fullmatch(value) or not visible_inline(node, main):
            counts['quotation_caption_layout_notes'] += 1
            continue
        # Это предложение сохранения цитаты, а не доказательство её роли.
        # Семантику подписи и весь контекст проверяют при разборе статьи.
        node.tag = 'blockquote'
        restored.append(value)
    if not restored:
        return before, metadata | counts
    after, new_metadata = previous(html.tostring(tree, encoding='unicode'), url)
    before_lines = Counter(' '.join(line.split()) for line in before.raw.splitlines())
    after_lines = Counter(' '.join(line.split()) for line in after.raw.splitlines())
    # Соседние подписи могут образовать один добавленный диапазон diff.
    labels = [*restored, ' '.join(restored)]
    if (after.code_blocks != before.code_blocks
            or any(after_lines[label] - before_lines[label] != count
                   for label, count in Counter(restored).items())
            or not only_removed_labels(after.raw, before.raw, labels)
            or not only_removed_labels(after.norm, before.norm, labels)
            or any(new_metadata.get(k) != metadata.get(k)
                   for k in ['author', 'author_method', 'title', 'date', 'extraction_method'])):
        return before, metadata | counts | dict(
            unresolved_quotation_caption_recovery=len(restored))
    new_metadata['recovered_keyboard_chord_markup'] = chords
    return after, new_metadata | counts | dict(preserved_quotation_captions=len(restored))
