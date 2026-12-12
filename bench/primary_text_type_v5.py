"""Явный книжный источник в собственной издательской аннотации для нормы."""
import re
from urllib.parse import urlsplit

from lxml import html

from .html_structure import decode
from .primary_text_type import FOREIGN_SCOPES
from .primary_text_type_v3 import own
from .primary_text_type_v4 import REJECT_STATUSES as PREVIOUS_REJECT_STATUSES, review as previous
from .publication_body import bind

POLICY = 'explicit-primary-text-v5'
REJECT_STATUSES = PREVIOUS_REJECT_STATUSES | {'explicit-primary-book-excerpt'}
BOOK_SOURCE = re.compile(
    r'^(?:из|(?:отрывок|фрагмент)\s+из)\s+(?:новой\s+)?книги\s+'
    r'(?P<source_name>[^"«»“”„\n]+?)\s+(?:"[^"\n]+"|«[^«»\n]+»|“[^“”\n]+”|„[^„“\n]+“)$',
    re.I)
NAME_PART = r"[A-ZА-ЯЁ][a-zа-яё]*(?:[-'][A-ZА-ЯЁ]?[a-zа-яё]+)?\.?"
SOURCE_NAME = re.compile(rf'{NAME_PART}(?:\s+(?:(?:де|ван|фон|да|ибн)\s+)?{NAME_PART})*')


def visible_text(node):
    values = []
    for value in node.xpath('.//text()'):
        owner = value.getparent()
        if value.is_tail:
            owner = owner.getparent()
        if owner is None or not own(owner):
            continue
        if any(n.tag in {'script', 'style', 'template'} for n in [owner, *owner.iterancestors()]):
            continue
        values.append(str(value))
    return ' '.join(' '.join(values).split())


def review(content, url):
    result = previous(content, url) | dict(policy=POLICY)
    if result['status'] not in {'not-applicable', 'no-explicit-marker'}:
        return result
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host != 'zavtra.ru':
        return result
    decoded = decode(content)
    if not decoded.strip():
        return result
    tree = html.fromstring(decoded)
    publication = bind(tree, host)
    if publication is None or publication['lead'] is None:
        return result
    lead = publication['lead']
    source = BOOK_SOURCE.fullmatch(visible_text(lead))
    if (not all(own(publication[k]) for k in ['main', 'title', 'lead'])
            or any(n.tag in FOREIGN_SCOPES for n in lead.iterdescendants())
            or source is None or not SOURCE_NAME.fullmatch(source['source_name'])):
        return result
    root = tree.getroottree()
    return result | dict(status='explicit-primary-book-excerpt',
                         markers=['bound-primary-book-source-subtitle'],
                         evidence_xpath=root.getpath(lead),
                         title_xpath=root.getpath(publication['title']))
