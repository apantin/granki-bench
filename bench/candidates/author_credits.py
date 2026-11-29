"""Явный авторский кредит убирается отдельно от соседнего содержательного текста."""
from urllib.parse import urlsplit

from lxml import html

from .publisher_roles import extract as previous
from .keyboard_chords import repair_markup
from ..author_roles import review, coauthor_credit, normalized, SIGNED_NAME, terminal_signature
from ..html_structure import decode
from ..publication_body import bind

VERSION = 'clean-v28-author-credits-candidate'


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    counts = dict(removed_explicit_coauthor_credits=0, removed_matching_signed_credits=0)
    if host not in {'habr.com', 'zavtra.ru'}:
        return before, metadata | counts | dict(clean_version=VERSION)
    fixed, chords = repair_markup(decode(content)); tree = html.fromstring(fixed)
    if host == 'habr.com':
        role = review(content, url, metadata=metadata)
        if role['status'] == 'consistent-roles' and role['reason'] == 'explicit-habr-coauthors':
            main, = tree.xpath('//*[@id="post-content-body"]')
            for node in list(main.xpath('.//p')):
                if not coauthor_credit(node, main):
                    continue
                # Парсер роли подтвердил весь список ссылок и конечную точку.
                # После точки остаётся собственный вывод,а внешний p.tail не удаляется.
                following = node[-1].tail[1:].lstrip()
                if following:
                    node.text = following
                    for link in list(node):
                        node.remove(link)
                else:
                    node.drop_tree()
                counts['removed_explicit_coauthor_credits'] += 1
    else:
        publication = bind(tree, host)
        if publication is not None:
            for node in list(publication['main'].xpath('./h2')):
                if (not len(node) and SIGNED_NAME.fullmatch(' '.join((node.text or '').split()))
                        and normalized(node.text) == normalized(metadata.get('author')) and terminal_signature(node)):
                    node.drop_tree(); counts['removed_matching_signed_credits'] += 1
    if not any(counts.values()):
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
