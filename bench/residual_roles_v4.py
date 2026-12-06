"""Подписанный новостной датлайн, сохранившийся в основном тексте."""
import re
from urllib.parse import urlsplit

from lxml import html

from .html_structure import choose_editorial_main, choose_main, decode
from .publication_body import bind
from .residual_roles import normalized
from .residual_roles_v2 import SIMULATED, paragraphs
from .residual_roles_v3 import review as previous

POLICY = 'explicit-residual-roles-v4'
MONTH = (r'января|февраля|марта|апреля|мая|июня|июля|августа|'
         r'сентября|октября|ноября|декабря')
DATELINE = re.compile(
    r'^(?P<city>[А-ЯЁ][А-ЯЁа-яё-]*(?:\s+[А-ЯЁ][А-ЯЁа-яё-]*){0,3}),\s*'
    r'\d{1,2}\s+(?:' + MONTH + r'),?\s+\d{4}\s*'
    r'/(?P<credit>[A-Za-zА-ЯЁа-яё][A-Za-zА-ЯЁа-яё0-9 .&«»"-]{0,99})/\s*'
    r'(?:--|[—–])(?=\s|$)'
)


def news_findings(content, url, *, extracted_raw, author=''):
    """Только роль в сохранившемся основном DOM; не приёмка и не удаление."""
    decoded = decode(content)
    if not decoded.strip():
        return []
    tree = html.fromstring(decoded)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    publication = bind(tree, host)
    if publication is not None:
        main = publication['main']
    else:
        main, _ = choose_main(tree, host)
        if main is None:
            main, _ = choose_editorial_main(tree, host)
    if main is None:
        return []
    blocks = paragraphs(main)
    source = ' ' + normalized(' '.join(blocks)) + ' '
    raw = ' ' + normalized(extracted_raw) + ' '
    path = tree.getroottree().getpath(main)
    findings = []
    for index, block in enumerate(blocks):
        match = DATELINE.match(block)
        if not match or SIMULATED.search(block) or index and SIMULATED.search(blocks[index-1]):
            continue
        signature = ' ' + normalized(match[0]) + ' '
        if signature not in raw or source.count(signature) != 1:
            continue
        credit = re.sub(r'^инфолента\s+', '', match['credit'], flags=re.I).strip(' «»"')
        if any(normalized(credit) == normalized(value.strip()) for value in author.split(';') if value.strip()):
            continue
        # Совпадение имени издания с собственным хостом не доказывает вставку.
        slug = re.sub(r'[^a-zа-яё0-9]', '', credit.casefold())
        if slug and slug in host.split('.'):
            continue
        findings.append(dict(role='credited-news-dateline', source_xpath=path,
                             paragraph=index, signature_start=match.start(),
                             signature_end=match.end(), decision='hold'))
    return findings


def review(content, url, *, extracted_raw, author=''):
    result = previous(content, url, extracted_raw=extracted_raw, author=author) | dict(policy=POLICY)
    extra = news_findings(content, url, extracted_raw=extracted_raw, author=author)
    if not extra:
        return result
    return result | dict(findings=result['findings'] + extra,
                         status='explicit-residue' if result['status'] == 'explicit-residue' else 'review-required')
