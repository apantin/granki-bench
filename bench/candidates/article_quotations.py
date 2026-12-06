"""Цитаты с контекстом поверх v45; отдельные конечные credits удаляются."""
import re
from urllib.parse import urlsplit

from lxml import html

from .bound_struck_text import extract as previous
from .blog_residue import only_removed_labels
from .keyboard_chords import repair_markup
from .service_residue import following_is_empty
from .text_tables import safe
from ..html_structure import choose_editorial_main, choose_main, decode
from ..publication_body import bind
from ..quotation_policy import article_quotations

VERSION = 'clean-v46-article-quotations-candidate'
NAME = r'[А-ЯЁ][а-яё]+(?:-[А-ЯЁ]?[а-яё]+)?'
CREDIT = re.compile(r'(?:Фото(?:графия|графии)?\s*:|Илл\.|Иллюстраци[яи]\s*:|Иллюстратор\s*:)\s*'
                    + NAME + r'(?:\s+' + NAME + r'){1,2}'
                    r'(?:\s*/\s*[А-ЯЁA-Z][А-ЯЁA-Z0-9-]{1,39})?\.?')
EXAMPLE = re.compile(r'\b(?:пример|образец|подпис[ьи]|формат|строк[аиу])\b', re.I)


def terminal_credit(node, main):
    if (node.tag != 'p' or node.getparent() is not main or not safe(node)
            or any(n.tag in {'blockquote', 'q', 'pre', 'code'} for n in node.iterancestors())
            or any(not safe(n) or n.tag not in {'span', 'em', 'i', 'strong', 'b', 'a', 'br'}
                   for n in node.iterdescendants())
            or not CREDIT.fullmatch(' '.join(node.text_content().split()))
            or (node.tail or '').strip() or not following_is_empty(node)):
        return False
    previous_node = node.getprevious()
    return previous_node is None or not EXAMPLE.search(previous_node.text_content())


def extract(content: bytes | str, url: str = ''):
    with article_quotations():
        before, metadata = previous(content, url)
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
        extra = dict(clean_version=VERSION, quotation_policy='article-quotations-v1',
                     quotation_scope_review_required=int(bool(metadata.get('unresolved_mixed_figures'))),
                     removed_terminal_article_credits=0, unresolved_terminal_article_credits=0)
        if main is None or method != metadata.get('extraction_method'):
            return before, metadata | extra | dict(quotation_scope_review_required=int(bool(tree.xpath('//blockquote'))))
        removed = []
        for node in list(main.xpath('./p')):
            if terminal_credit(node, main):
                removed.append(' '.join(node.text_content().split()))
                node.drop_tree()
        if not removed:
            return before, metadata | extra
        after, new_metadata = previous(html.tostring(tree, encoding='unicode'), url)
        if (after.code_blocks != before.code_blocks
                or not only_removed_labels(before.raw, after.raw, removed)
                or not only_removed_labels(before.norm, after.norm, removed)
                or any(new_metadata.get(k) != metadata.get(k)
                       for k in ['author', 'author_method', 'title', 'date', 'extraction_method'])):
            return before, metadata | extra | dict(unresolved_terminal_article_credits=len(removed))
        new_metadata['recovered_keyboard_chord_markup'] = chords
        return after, new_metadata | extra | dict(removed_terminal_article_credits=len(removed))
