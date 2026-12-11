"""Явные первичные читательские вопросы и номерные FAQ-выпуски."""
import re
from urllib.parse import urlsplit

from lxml import html

from .candidates.publication_context_v2 import publisher_context
from .html_structure import choose_editorial_main, choose_main, decode
from .primary_text_type import FOREIGN_SCOPES
from .primary_text_type_v2 import REJECT_STATUSES as PREVIOUS_REJECT_STATUSES, review as previous
from .publication_body import bind, has, unique

POLICY = 'explicit-primary-text-v3'
REJECT_STATUSES = PREVIOUS_REJECT_STATUSES | {
    'explicit-primary-reader-question', 'explicit-primary-faq',
}
COMMUNITY_QUESTION = re.compile(r'^.+?\bспросил[а]?\s+в\s+Сообществе\s+Т[—–-]Ж(?:\s|$)', re.I)
FAQ = re.compile(r'^FAQ\s*#\s*\d+(?:[.:\s]|$)', re.I)


def own(node):
    for current in [node, *node.iterancestors()]:
        if (current.tag in FOREIGN_SCOPES or 'hidden' in current.attrib
                or current.get('aria-hidden', '').casefold() == 'true'):
            return False
        if any(re.fullmatch(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!important)?',
                            value.strip(), re.I) for value in current.get('style', '').split(';')):
            return False
    return True


def text(node):
    return ' '.join(' '.join(node.itertext()).split())


def scope(tree, host):
    publication = bind(tree, host)
    if publication is not None:
        main, title = publication['main'], publication['title']
        return (main, title) if own(main) and own(title) else (None, None)
    main, _ = choose_main(tree, host)
    if main is None:
        main, _ = choose_editorial_main(tree, host)
    titles = [n for n in tree.xpath('//h1') if own(n)]
    title = unique(titles)
    if main is None or title is None or not own(main):
        return None, None
    if host == 'journal.tinkoff.ru':
        header = title.getparent()
        article = next((n for n in main.iterancestors() if n.tag == 'article'), None)
        if (header is None or header.tag != 'header' or not has(header, 'article-header')
                or header.getparent() is not article or article is None):
            return None, None
    elif not has(title, 'post-title') or not has(title, 'entry-title'):
        return None, None
    return main, title


def reader_question(tree, main, title, url):
    facts = publisher_context(tree, main, title, 'journal.tinkoff.ru')
    if facts.get('primary_document_type') == 'reader-question':
        xpath = facts['primary_document_type_evidence']['xpath']
        node, = tree.xpath(xpath)
        if own(node):
            return xpath, 'bound-reader-question-subtitle'
    if (main.text or '').strip():
        return None
    children = [n for n in main if isinstance(n.tag, str) and n.tag not in {'script', 'style'} and text(n)]
    if not children or not has(children[0], 'highlight') or not own(children[0]):
        return None
    question = children[0]
    labels = [n for n in question.iter() if has(n, 'article-author__text') or has(n, 'with-aside')]
    for node in labels:
        if own(node) and COMMUNITY_QUESTION.match(text(node)):
            return node.getroottree().getpath(node), 'bound-leading-community-question'
    # /ask/ is the publisher's primary question route; a bare question mark
    # elsewhere or a later quoted question cannot supply this role.
    if urlsplit(url).path.startswith('/ask/') and '?' in text(question):
        return question.getroottree().getpath(question), 'bound-ask-route-and-leading-question'
    return None


def review(content, url):
    result = previous(content, url) | dict(policy=POLICY)
    if result['status'] not in {'not-applicable', 'no-explicit-marker'}:
        return result
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host not in {'journal.tinkoff.ru', 'xakep.ru'}:
        return result
    decoded = decode(content)
    if not decoded.strip():
        return result
    tree = html.fromstring(decoded); main, title = scope(tree, host)
    if main is None:
        return result
    if host == 'journal.tinkoff.ru':
        found = reader_question(tree, main, title, url)
        if found is not None:
            xpath, marker = found
            return result | dict(status='explicit-primary-reader-question', markers=[marker], evidence_xpath=xpath,
                                 title_xpath=tree.getroottree().getpath(title))
    elif FAQ.match(text(title)):
        return result | dict(status='explicit-primary-faq', markers=['bound-primary-numbered-faq-title'],
                             evidence_xpath=tree.getroottree().getpath(main), title_xpath=tree.getroottree().getpath(title))
    return result
