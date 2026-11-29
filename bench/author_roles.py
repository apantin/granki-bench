"""Явные роли подписи/соавтора и профильные квоты, без подмены автора догадкой."""
import re
from urllib.parse import urljoin, urlsplit

from lxml import html

from .html_structure import decode
from .kontur_author_origin import kontur_coauthors
from .publication_body import bind, has

POLICY = 'explicit-author-roles-v1'
BLOCKED = {'blockquote', 'q', 'pre', 'code', 'table', 'aside', 'figure', 'figcaption', 'nav', 'footer'}
SIGNED_NAME = re.compile(r'[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?\s+[А-ЯЁ]{2,}(?:-[А-ЯЁ]+)?')
EXPERT = re.compile(r'\b(?i:рассказывает)\s+.*?\b([А-ЯЁ][а-яё]+(?:-[А-ЯЁа-яё]+)?(?:\s+[А-ЯЁ][а-яё]+(?:-[А-ЯЁа-яё]+)?){1,2})\s*\.?$')
PRESENTED = re.compile(r'\b(?i:рассказывает)\s+(?:(?:(?:главный|ведущий|старший|аттестованный)\s+)?(?:эксперт|аналитик|аудитор|директор|руководитель|редактор|специалист|основатель)\b|[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+){1,2}\s*\.?$)')


def normalized(value):
    return ' '.join((value or '').casefold().split())


def result(status, reason, *, authors=None, keys=()):
    return dict(status=status, reason=reason, authors=authors, author_quota_keys=sorted(set(keys)))


def profile_key(href, url):
    if not href or href != href.strip() or re.search(r'\s', href):
        return None
    try:
        target = urlsplit(urljoin(url, href))
        if (target.scheme not in {'http', 'https'} or (target.hostname or '').removeprefix('www.') != 'habr.com'
                or target.username or target.password or target.port or target.query or target.fragment):
            return None
        match = re.fullmatch(r'/(?:ru/)?users/([A-Za-z0-9_-]+)/?', target.path)
        return 'habr-profile:' + match[1].casefold() if match else None
    except ValueError:
        return None


def coauthor_credit(node, main):
    return (normalized(node.text_content()).startswith('статья написана в соавторстве')
            and not any(a.tag in BLOCKED for a in node.iterancestors() if a is not main))


def habr(tree, url, metadata):
    bodies = tree.xpath('//*[@id="post-content-body"]')
    if len(bodies) != 1:
        return result('review-required', 'ambiguous-habr-primary-body')
    main = bodies[0]; articles = [n for n in main.iterancestors() if n.tag == 'article']
    if len(articles) != 1:
        return result('review-required', 'ambiguous-habr-primary-article')
    article = articles[0]
    links = [n for n in article.xpath('.//a[@href]') if main not in n.iterancestors()]
    if has(article, 'tm-article-presenter__content'):
        headers = [n for n in article.xpath('./div') if has(n, 'tm-article-presenter__header')]
        primary = [n for n in links if len(headers) == 1 and headers[0] in n.iterancestors() and has(n, 'tm-user-info__username')]
    elif has(article, 'post') and has(article, 'post_full'):
        wrappers = [n for n in article.xpath('./div') if has(n, 'post__wrapper')]
        if len(wrappers) != 1 or wrappers[0] not in main.iterancestors():
            return result('review-required', 'unbound-habr-legacy-header')
        primary = [n for n in links if has(n, 'post__user-info') and has(n, 'user-info') and wrappers[0] in n.iterancestors()]
    else:
        return result('review-required', 'unsupported-habr-primary-header')
    if len(primary) != 1 or not (primary[0].text_content() or '').strip() or not (key := profile_key(primary[0].get('href'), url)):
        return result('review-required', 'ambiguous-habr-primary-profile')
    keys = {key}; coauthors = set()
    for node in main.xpath('.//p'):
        if not coauthor_credit(node, main):
            continue
        if normalized(node.text or '') != 'статья написана в соавторстве с' or not len(node):
            return result('review-required', 'unparsed-explicit-coauthor-credit', keys=keys)
        for pos, link in enumerate(node):
            account = profile_key(link.get('href', ''), url) if link.tag == 'a' else None
            tail = link.tail or ''
            separator = bool(re.match(r'^\.(?:\s|$)', tail)) if pos == len(node) - 1 else normalized(tail) in {',', 'и', ', и'}
            if (link.tag != 'a' or len(link) or not has(link, 'user_link') or not account or not separator
                    or normalized(link.text or '') != account.split(':', 1)[1] or account == key):
                return result('review-required', 'ambiguous-explicit-coauthor-profile', keys=keys)
            coauthors.add(account)
    if not coauthors:
        return result('consistent-roles', 'bound-habr-primary-profile', keys=keys)
    primary_name = normalized(metadata.get('author')) or normalized(primary[0].text_content())
    names = [primary_name] + [p.split(':', 1)[1] for p in sorted(coauthors)]
    if len(set(names)) != len(names):
        return result('review-required', 'ambiguous-joint-author-labels', keys=keys | coauthors)
    return result('consistent-roles', 'explicit-habr-coauthors', authors=sorted(names), keys=keys | coauthors)


def terminal_signature(node):
    if (node.tail or '').strip():
        return False
    for following in node.itersiblings():
        if (following.tail or '').strip():
            return False
        if not isinstance(following.tag, str) or following.tag in {'script', 'style', 'noscript'} or has(following, 'zen_inv'):
            continue
        if (not following.text_content().strip() and not following.xpath('.//img|.//pre|.//code|.//table')
                and following.tag not in {'img', 'pre', 'code', 'table'}):
            continue
        credit = (following.tag == 'p' and len(following) == 1 and following[0].tag == 'strong' and not len(following[0])
                  and not (following.text or '').strip() and not (following[0].tail or '').strip()
                  and re.fullmatch(r'Илл\.\s+.+\.\s*Художник\s*[—–-]\s*[А-ЯЁ][а-яё]+(?:[-\s][А-ЯЁа-яё]+){1,3}', ' '.join(following.text_content().split())))
        if not credit:
            return False
    return True


def zavtra(tree, metadata, extracted_raw):
    publication = bind(tree, 'zavtra.ru')
    if publication is None:
        return result('review-required', 'unbound-zavtra-primary-components')
    signatures = [n for n in publication['main'].xpath('./h2') if not len(n) and SIGNED_NAME.fullmatch(' '.join((n.text or '').split())) and terminal_signature(n)]
    if not signatures:
        return result('consistent-roles', 'no-explicit-terminal-signed-name')
    if len(signatures) != 1:
        return result('review-required', 'ambiguous-terminal-signed-name')
    name = normalized(signatures[0].text)
    if name != normalized(metadata.get('author')):
        return result('review-required', 'signed-name-differs-from-primary-byline')
    if extracted_raw is not None and any(normalized(line.lstrip('#').strip()) == name for line in extracted_raw.splitlines()):
        return result('review-required', 'retained-terminal-signed-credit')
    return result('consistent-roles', 'matching-terminal-signed-name')


def kontur(tree, url, metadata):
    # Анализируем только типизированный лид, а не упоминания других людей в статье.
    leads = [n for n in tree.xpath('//div') if has(n, 'article-announce__desc')]
    texts = [' '.join(n.text_content().split()) for n in leads]
    potential = [t for t in texts if PRESENTED.search(t)]
    if not potential:
        return result('consistent-roles', 'no-explicit-presented-expert')
    headers = [n for n in tree.xpath('//div') if has(n, 'content-block_article-announce')]
    bodies = tree.xpath('//*[@id="ArticleItem"]'); titles = tree.xpath('//h1')
    if (len(leads) != 1 or len(headers) != 1 or len(bodies) != 1 or len(titles) != 1
            or headers[0] not in leads[0].iterancestors() or headers[0] not in titles[0].iterancestors()
            or headers[0] is bodies[0] or headers[0] in bodies[0].iterancestors() or bodies[0] in headers[0].iterancestors()):
        return result('review-required', 'unbound-presented-expert-lead')
    found = EXPERT.search(texts[0]); primary = normalized(metadata.get('author'))
    if found is None or not primary:
        return result('review-required', 'unparsed-presented-expert-role')
    credit = kontur_coauthors(html.tostring(tree, encoding='unicode'), url)
    members = credit['authors'] if credit['status'] == 'explicit-coauthors' else [primary]
    ending = normalized(texts[0]).rstrip('.')
    if not any(len(normalized(n).split()) >= 2 and ending.endswith(' ' + normalized(n)) for n in members):
        return result('review-required', 'presented-expert-differs-from-declared-authors')
    return result('consistent-roles', 'matching-presented-expert', authors=credit['authors'] if credit['status'] == 'explicit-coauthors' else None)


def review(content: bytes | str, url: str, *, metadata: dict, extracted_raw: str | None = None):
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host not in {'habr.com', 'zavtra.ru', 'kontur.ru'}:
        return result('not-applicable', 'other-host')
    source = decode(content)
    if not source.strip():
        return result('review-required', 'empty-source')
    tree = html.fromstring(source)
    if host == 'habr.com':
        return habr(tree, url, metadata)
    if host == 'zavtra.ru':
        return zavtra(tree, metadata, extracted_raw)
    return kontur(tree, url, metadata)
