"""Старый издательский макет первичного вопроса; правила v3 сохраняются."""
from urllib.parse import urlsplit

from lxml import html

from .html_structure import decode
from .primary_text_type_v3 import REJECT_STATUSES, own, review as previous, scope, text
from .publication_body import has

POLICY = 'explicit-primary-text-v4'


def visible_question(node):
    for value in node.xpath('.//text()'):
        owner = value.getparent()
        if value.is_tail:
            owner = owner.getparent()
        if owner is None or not own(owner):
            continue
        if any(n.tag in {'script', 'style', 'template'} for n in [owner, *owner.iterancestors()]):
            continue
        if '?' in str(value):
            return True
    return False


def review(content, url):
    result = previous(content, url) | dict(policy=POLICY)
    if result['status'] not in {'not-applicable', 'no-explicit-marker'}:
        return result
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host != 'journal.tinkoff.ru':
        return result
    decoded = decode(content)
    if not decoded.strip():
        return result
    tree = html.fromstring(decoded)
    main, title = scope(tree, host)
    if main is None:
        return result
    article = main.getparent()
    if (article is None or article.tag != 'article' or not has(article, 'article--enquery')
            or not own(article) or (main.text or '').strip()):
        return result
    children = [n for n in main if isinstance(n.tag, str) and n.tag not in {'script', 'style'} and text(n)]
    if not children:
        return result
    first = children[0]
    if first.tag != 'div' or not has(first, 'highlight') or not own(first) or not visible_question(first):
        return result
    return result | dict(status='explicit-primary-reader-question',
                         markers=['bound-legacy-enquery-leading-question'],
                         evidence_xpath=tree.getroottree().getpath(first),
                         title_xpath=tree.getroottree().getpath(title))
