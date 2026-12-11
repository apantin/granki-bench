"""Отдельные нативные служебные блоки; слова о подписке в прозе не режутся."""
import re
from urllib.parse import urljoin, urlsplit, parse_qs

from lxml import html

from .caption_credits import only_removed
from .caption_tables import primary_scope
from .keyboard_chords import repair_markup
from .native_caption_repairs import preserved, canonical
from .service_residue import picture
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import decode, render
from ..liveinternet_body import bind as bind_post, terminal
from ..publication_body import has

VERSION = 'clean-v58-norm-extraction-candidate'
MAIL = r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'
FEEDBACK = re.compile(r'Обратная связь:\s*' + MAIL + r'\.?', re.I)
PHOTO = re.compile(r'[А-ЯЁA-Z][\w.-]*(?:\s+[А-ЯЁA-Z][\w.-]*)*\s+©\s+'
                   r'[А-ЯЁA-Z][\w.-]*(?:\s+[А-ЯЁA-Z][\w.-]*)+\.?')
INLINE = {'a', 'span', 'b', 'strong', 'em', 'i', 'u', 'small', 'abbr', 'br', 'code'}
EXCLUDED = {'blockquote', 'q', 'cite', 'pre', 'code', 'table', 'figure', 'aside',
            'nav', 'footer', 'form', 'button', 'script', 'style', 'template'}
COUNTERS = ('removed_native_feedback_lines', 'removed_native_course_cards',
            'removed_native_photo_credits', 'removed_native_comment_actions',
            'removed_native_bookmark_actions', 'trimmed_native_course_promotions',
            'removed_native_sponsor_panels', 'removed_native_editorial_calls',
            'unresolved_native_service_repairs')


def own(node, main, *, quote_controls=False):
    chain = [node, *node.iterancestors()]
    if main not in chain:
        return False
    excluded = EXCLUDED - {'blockquote'} if quote_controls else EXCLUDED
    return all(isinstance(n.tag, str) and n.tag not in excluded and safe(n)
               and n.get('hidden') is None and n.get('aria-hidden', '').lower() != 'true'
               and not n.get('style') for n in chain[:chain.index(main) + 1])


def simple(node, allowed=INLINE):
    return all(isinstance(n.tag, str) and n.tag in allowed and safe(n)
               and n.get('hidden') is None and n.get('aria-hidden', '').lower() != 'true'
               and not n.get('style') for n in node.iterdescendants())


def destination(href, url):
    try:
        target = urlsplit(urljoin(url, href));target.port
        if (target.scheme not in {'http', 'https'} or not target.hostname
                or target.username or target.password):
            return None
        return target
    except ValueError:
        return None


def redirected(link, url):
    target = destination(link.get('href', ''), url)
    if target is None:
        return None
    if target.hostname.removeprefix('www.') == 'liveinternet.ru' and target.path == '/journal_proc.php':
        query = parse_qs(target.query)
        if query.get('action') != ['redirect'] or len(query.get('url', [])) != 1:
            return None
        nested = destination(query['url'][0], url)
        if nested is None:
            return None
        return nested if nested.fragment else nested._replace(fragment=target.fragment)
    return target


def course_card(node, main, url):
    if (node.getparent() is not main or not has(node, 'bytheway') or not node.get('data-img')
            or not own(node, main) or not simple(node) or len(node) != 2
            or node[0].tag != 'span' or node[1].tag != 'a'
            or not has(node[1], 'btwred') or canonical(node[1].text_content()) != 'Подробнее'
            or (node.text or '').strip()):
        return False
    target = destination(node[1].get('href', ''), url)
    label = canonical(node[0].text_content())
    return (target is not None and target.hostname == 'edu.texterra.ru'
            and target.path.startswith(('/online/', '/courses/', '/programs/'))
            and re.search(r'обуч|курс|професси', label, re.I)
            and re.search(r'скидк|запис|регистрац', label, re.I))


def photo_line(node, main):
    if (node.getparent() is not main or node.tag != 'i' or not own(node, main)
            or not simple(node) or not PHOTO.fullmatch(' '.join(node.text_content().split()))
            or (node.tail or '').strip() or node.getnext() is None or node.getnext().tag != 'br'):
        return False
    previous = node.getprevious()
    while (previous is not None and previous.tag == 'br' and not len(previous)
           and not (previous.text or '').strip() and not (previous.tail or '').strip()):
        previous = previous.getprevious()
    return previous is not None and picture(previous)


def comment_actions(main, url):
    selected = []
    for box in main.xpath('.//div[@id]'):
        match = re.fullmatch(r'div-comment-([0-9]+)', box.get('id', ''))
        parent = box.getparent()
        if (match is None or parent is None or parent.tag != 'li'
                or parent.get('id') != 'comment-' + match[1]
                or not box.xpath('./div[@id="q-' + match[1] + '"]') or not box.xpath('./div/cite')):
            continue
        for node in box.xpath('./p|./div'):
            links = node.xpath('./a')
            if (len(node) != 1 or len(links) != 1 or (node.text or '').strip()
                    or (links[0].tail or '').strip() or not own(node, main, quote_controls=True)
                    or not simple(node)):
                continue
            link = links[0];label = canonical(link.text_content())
            if (label == '[Цитировать]' and not link.get('href')
                    and link.get('title') == 'Click here or select text to quote comment'):
                selected.append(node)
            elif label == 'Ответить':
                target = redirected(link, url)
                if (target is not None and parse_qs(target.query).get('replytocom') == [match[1]]
                        and target.fragment == 'respond'):
                    selected.append(node)
    return selected


def bookmark_actions(main, url):
    result = []
    for node in main.xpath('.//span[./a]'):
        if (len(node) != 1 or node[0].tag != 'a' or (node.text or '').strip()
                or (node[0].tail or '').strip() or not own(node, main, quote_controls=True)
                or not simple(node) or canonical(node.text_content()) != 'Добавить в закладки'):
            continue
        target = redirected(node[0], url)
        if target is None or parse_qs(target.query).get('wpfpaction') != ['add']:
            continue
        postid = parse_qs(target.query).get('postid', [])
        if not postid:
            # В скопированном redirect внутренний ampersand бывает не закодирован.
            outer = destination(node[0].get('href', ''), url)
            if outer is not None and outer.hostname.removeprefix('www.') == 'liveinternet.ru' and outer.path == '/journal_proc.php':
                postid = parse_qs(outer.query).get('postid', [])
        if len(postid) == 1 and postid[0].isdigit():
            result.append(node)
    return result


def panel_shape(node, main):
    return (has(node, 'panel') and own(node, main)
            and simple(node, INLINE | {'div', 'p', 'h3', 'h4'})
            and not node.xpath('.//pre|.//blockquote|.//cite|.//q|.//*[@itemprop="author"]'))


def course_promotion(panel, main):
    if not has(panel, 'default') or not panel_shape(panel, main):
        return None
    headings = panel.xpath('./h3');paragraphs = [n for n in panel.xpath('./p') if n.text_content().strip()]
    if len(headings) != 1 or len(paragraphs) != 2:
        return None
    first, offer = paragraphs;links = first.xpath('./a')
    if (len(first) != 1 or len(links) != 1 or len(links[0])
            or not re.match(r'^(?:эта\s+)?статья\s+подготовлена\s+по\s+материалам\b', canonical(first.text_content()), re.I)):
        return None
    coupon = canonical(offer.text_content())
    if not (re.search(r'промокод', coupon, re.I) and re.search(r'скидк', coupon, re.I)
            and re.search(r'\d+\s*%', coupon) and re.search(r'(?:код\s+)?действует\s+до\b', coupon, re.I)):
        return None
    tail = links[0].tail or ''
    credit = re.match(r'\.\s+Авторы\s+(?:курса|программы)\b[^.!?]+\.', tail)
    if credit is None or not re.match(r'\s+(?:Все|Всё|Специалисты|Спеши|Запишитесь)\b', tail[credit.end():]):
        return None
    return headings[0], links[0], tail[:credit.end()], tail[credit.end():], offer


def sponsor_panel(panel, main, url):
    if not has(panel, 'info') or not panel_shape(panel, main):
        return False
    if len(panel) != 1 or panel[0].tag != 'div' or not has(panel[0], 'info-inner'):
        return False
    inner = panel[0];headings = inner.xpath('./h4');paragraphs = inner.xpath('./p')
    if len(inner) != 2 or len(headings) != 1 or len(paragraphs) != 1 or canonical(headings[0].text_content()).lower() != 'info':
        return False
    label = canonical(paragraphs[0].text_content())
    links = paragraphs[0].xpath('.//a[@href]');targets = [destination(a.get('href'), url) for a in links]
    return (bool(links) and all(t is not None for t in targets)
            and len({t.hostname for t in targets}) == 1
            and all(a.get('rel') == 'nofollow' for a in links)
            and re.match(r'^Полный текст (?:этой )?статьи доступен без подписки благодаря спонсору\b', label)
            and re.search(r'предлага[её]т', label, re.I))


def editorial_call(panel, main):
    if not has(panel, 'default') or not panel_shape(panel, main) or not terminal(main, panel):
        return False
    headings = panel.xpath('./h4');paragraphs = panel.xpath('./p')
    if len(panel) != 2 or len(headings) != 1 or len(paragraphs) != 1:
        return False
    heading = canonical(headings[0].text_content());text = canonical(paragraphs[0].text_content())
    return (re.search(r'\b(?:шлите|присылайте)\b', heading, re.I)
            and re.search(r'задач|материал', heading, re.I) and re.search(MAIL, text)
            and re.search(r'\bмы\b.*\bпубликуем\b', text, re.I))


def recover(content, url, before, metadata, *, extractor):
    if metadata.get('clean_version') != VERSION:
        raise ValueError('Служебные блоки требуют кандидата v58')
    counts = dict.fromkeys(COUNTERS, 0)
    if any(metadata.get(k) for k in ('unresolved_norm_extraction', 'unresolved_native_caption_repairs', 'unresolved_native_context_repairs')):
        return before, metadata | counts
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host not in {'snob.ru', 'texterra.ru', 'xakep.ru', 'liveinternet.ru'} and not host.endswith('.livejournal.com'):
        return before, metadata | counts
    tree = html.fromstring(repair_markup(decode(content))[0]);main, method = primary_scope(tree, url)
    if host == 'liveinternet.ru' and (post := bind_post(tree, host, url)) is not None:
        if main is not post['main']:method = 'profile:liveinternet-post'
        main = post['main']
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts
    removed = []
    def drop(node, counter):
        removed.append(render(node).strip());node.drop_tree();counts[counter] += 1
    if host == 'snob.ru':
        for node in list(main.xpath('.//p')):
            if (own(node, main) and simple(node) and FEEDBACK.fullmatch(canonical(node.text_content()))
                    and terminal(main, node)):
                previous = node.getprevious()
                while previous is not None and not previous.text_content().strip():previous = previous.getprevious()
                if previous is None or not re.search(r'\b(?:пример|образец|формат|строка)\b', previous.text_content(), re.I):
                    drop(node, 'removed_native_feedback_lines')
    elif host == 'texterra.ru':
        for node in list(main.xpath('./div')):
            if course_card(node, main, url):drop(node, 'removed_native_course_cards')
    elif host.endswith('.livejournal.com') and main.tag == 'article' and has(main, 'b-singlepost-body'):
        for node in list(main.xpath('./i')):
            if photo_line(node, main):drop(node, 'removed_native_photo_credits')
    elif host == 'liveinternet.ru':
        for node in comment_actions(main, url):drop(node, 'removed_native_comment_actions')
        for node in bookmark_actions(main, url):drop(node, 'removed_native_bookmark_actions')
    elif host == 'xakep.ru':
        for node in list(main.xpath('.//div')):
            if node.getparent() is None or not has(node, 'panel'):continue
            if sponsor_panel(node, main, url):drop(node, 'removed_native_sponsor_panels')
            elif editorial_call(node, main):drop(node, 'removed_native_editorial_calls')
            elif (parts := course_promotion(node, main)) is not None:
                heading, link, tail, cut, offer = parts
                removed.extend([render(heading).strip(), cut, render(offer).strip()])
                heading.drop_tree();offer.drop_tree();link.tail = tail;counts['trimmed_native_course_promotions'] += 1
    if not removed:
        return before, metadata | counts
    after, fresh = extractor(html.tostring(tree, encoding='unicode'), url)
    if (not preserved(before, after, metadata, fresh)
            or not only_removed(before.raw, after.raw, removed)
            or not only_removed(before.norm, after.norm,
                                [typography(v).replace('\u00ad', '') for v in removed])):
        return before, metadata | dict.fromkeys(COUNTERS, 0) | dict(unresolved_native_service_repairs=1)
    return after, fresh | counts
