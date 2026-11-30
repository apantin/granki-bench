"""Явные первичные регламенты и конкурсные анонсы в связанном Blogspot-посте."""
import re
from urllib.parse import urlsplit

from lxml import html

from .candidates.blogspot_post import bind
from .html_structure import decode
from .primary_text_type import review as previous, text

POLICY = 'explicit-primary-text-v2'
REJECT_STATUSES = frozenset({
    'explicit-translation-credit', 'explicit-webinar-outline',
    'explicit-primary-regulation', 'explicit-promotional-challenge',
})


def own_text(main):
    """Чужие врезки,код и служебные области не определяют тип всей публикации."""
    values = main.xpath('.//text()[not(ancestor::blockquote or ancestor::q '
                        'or ancestor::pre or ancestor::code or ancestor::aside '
                        'or ancestor::nav or ancestor::script or ancestor::style)]')
    return ' '.join(' '.join(values).split())


def regulation(title, body):
    if not re.match(r'^(?:Правила|Порядок)\b', title, re.I):
        return False
    opening = re.match(
        r'^(?:Правила|Порядок)\b[^.!?]*?\s+1[.)]\s*Настоящи[ей]\s+'
        r'(?:Правила|Порядок)\s+(?:определяют|определяет|устанавливают|устанавливает)\b',
        body, re.I)
    return bool(opening and re.search(r'\bфедеральн\w*\s+закон\w*\b', body, re.I)
                and re.search(r'\bнастоящих\s+Правил\b', body, re.I))


def promotional_challenge(title, body):
    if not re.match(r'^(?:анонс\b|(?:тематическое\s+)?задание\b)', title, re.I):
        return False
    promotion = re.search(r'\b(?:размест(?:ите|ить)|опубликуйте)\b[^.!?]*\bбаннер\w*\b', body, re.I)
    promotion = promotion or re.search(r'\bнапишите\b[^.!?]*\bпост\b[^.!?]*\bбаннер\w*\b', body, re.I)
    award = re.search(r'\b(?:приз\w*|розыгрыш\w*|разыгра\w*)\b', body, re.I)
    participants = re.search(r'\bучастник\w*\b', body, re.I)
    return bool(promotion and award and participants)


def review(content, url):
    result = previous(content, url) | dict(policy=POLICY)
    if result['status'] not in {'not-applicable', 'no-explicit-marker'}:
        return result
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if not host.endswith('.blogspot.com'):
        return result
    decoded = decode(content)
    if not decoded.strip():
        return result
    tree = html.fromstring(decoded); scope = bind(tree, host)
    if scope is None:
        return result | dict(status='not-applicable', markers=['unresolved-blogspot-primary-scope'])
    title, main = scope['title'], scope['main']
    heading, body = text(title), own_text(main)
    status = None
    if regulation(heading, body):
        status = 'explicit-primary-regulation'
    elif promotional_challenge(heading, body):
        status = 'explicit-promotional-challenge'
    if status is None:
        return result | dict(status='no-explicit-marker')
    root = tree.getroottree()
    return result | dict(status=status,
                         markers=['bound-blogspot-title-and-primary-text'],
                         evidence_xpath=root.getpath(main), title_xpath=root.getpath(title))
