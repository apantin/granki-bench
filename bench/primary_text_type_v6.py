"""Нативная рамка перепубликации/анонса требует проверки до нормы, не gold-отказа."""
import copy
import re
from urllib.parse import urljoin, urlsplit

from lxml import html

from .candidates.keyboard_chords import repair_markup
from .candidates.native_caption_repairs import canonical
from .candidates.native_service_repairs import FEEDBACK
from .candidates.publication_cleanup import extended_issue
from .html_structure import choose_editorial_main, choose_title, decode, render
from .liveinternet_body import bind as bind_liveinternet
from .livejournal_provenance import account
from .primary_text_type_v3 import own
from .primary_text_type_v5 import REJECT_STATUSES, visible_text, review as previous
from .publication_body import bind, has, issue_widget, unique

POLICY = 'explicit-primary-text-v6'
HOLD_STATUSES = frozenset({'primary-origin-review-required', 'primary-announcement-review-required'})


def publication_scope(tree, url):
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    scope = bind(tree, host)
    if scope is not None:
        return scope['main'], scope['title'], host
    if host == 'liveinternet.ru':
        scope = bind_liveinternet(tree, host, url)
        return (scope['main'], scope['title'], host) if scope is not None else (None, None, host)
    if account(url, 'post') is not None:
        bodies = [n for n in tree.xpath('//article') if has(n, 'b-singlepost-body') and has(n, 'entry-content')]
        main = unique(bodies)
        if main is None:
            return None, None, host
        post = next((n for n in main.iterancestors() if n.tag == 'article' and has(n, 'b-singlepost')), None)
        title = choose_title(tree, main, host)
        if post is None or title is None or post not in title.iterancestors():
            return None, None, host
        return main, title, host
    if host == 'snob.ru':
        main, _ = choose_editorial_main(tree, host)
        match = re.fullmatch(r'/profile/[0-9]+/blog/([0-9]+)/?', urlsplit(url).path)
        post = next((n for n in main.iterancestors() if n.tag == 'article'), None) if main is not None else None
        title = choose_title(tree, main, host) if main is not None else None
        if (match is not None and post is not None and post.get('id') == 'entry_body_' + match[1]
                and title is not None and post in title.iterancestors()):
            return main, title, host
    return None, None, host


def destination(node, url):
    try:
        target = urlsplit(urljoin(url, node.get('href', '')))
        target.port
    except ValueError:
        return None
    if target.scheme not in {'http', 'https'} or not target.hostname or target.username or target.password:
        return None
    return target


def last_visible(main, node):
    for current in [node, *node.iterancestors()]:
        if current is main:
            return True
        if (current.tail or '').strip() or any(visible_text(n).strip() for n in current.itersiblings()):
            return False
    return False


def quotation_post(main, title, url):
    if not re.fullmatch(r'(?:просто\s+)?цитата[.!]?', title, re.I):
        return False
    clone = copy.deepcopy(main)
    for node in list(clone.xpath('./div[contains(concat(" ",normalize-space(@class)," ")," sharer ")]')):
        headings = node.xpath('./h5')
        if len(headings) == 1 and canonical(headings[0].text_content()) == 'Поделиться:':
            node.drop_tree()
    for node in reversed(list(clone.xpath('./p'))):
        if own(node) and FEEDBACK.fullmatch(canonical(node.text_content())) and last_visible(clone, node):
            node.drop_tree()
    credits = []
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    for node in clone.xpath('./p'):
        links = node.xpath('.//a[@href]')
        if len(links) != 1 or not own(node):
            continue
        link = links[0]
        target = destination(link, url)
        if target is None or target.hostname.removeprefix('www.') == host:
            continue
        rest = canonical(visible_text(node)).replace(canonical(visible_text(link)), '', 1).strip()
        prior = node.getprevious()
        same = re.fullmatch(r'(?:Отсюда|Источник|Оригинал)\s*:', rest, re.I)
        separate = (not rest and prior is not None and prior.tag == 'p' and own(prior)
                    and re.fullmatch(r'(?:Отсюда|Источник|Оригинал)\s*:', visible_text(prior), re.I))
        if (same or separate) and last_visible(clone, node):
            credits.append((node, prior if separate else None))
    if len(credits) != 1:
        return False
    node, prior = credits[0]
    node.drop_tree()
    if prior is not None:
        prior.drop_tree()
    value = visible_text(clone).strip()
    return value.startswith('"') and value.endswith('"') and value.count('"') == 2


def publication_frames(main, title, host, url):
    heading = canonical(visible_text(title)) if title is not None and own(title) else ''
    body = canonical(visible_text(main))
    external = [n for n in main.xpath('.//a[@href]') if own(n)
                and (target := destination(n, url)) is not None and target.hostname.removeprefix('www.') != host]
    markers = []
    lines = [line.strip() for line in render(main).splitlines() if line.strip()]
    ps = next((i for i, line in enumerate(lines) if re.match(r'^P\.?\s*S[.:]', line, re.I)), None)
    if (ps and all(line.startswith('>') for line in lines[:ps]) and len(lines[ps:]) == 1
            and re.search(r'письмо\s+(?:пришло|прислали|получил[аи]?)\s+мне', lines[ps], re.I)):
        markers.append('forwarded-letter-frame')
    if (re.search(r'\(\s*ц\s*\)\s*$', heading, re.I)
            and re.search(r'\bдалее\s+(?:часть\s+текста|фрагмент|отрывок)\s+из\s+(?:этой|указанной)\s+книги\b', body, re.I)
            and external):
        markers.append('book-curation-frame')
    agencies = re.findall(r'\b(?:Об этом|Как)\s+(?:стало известно|сообщил[аи]?)\s+([A-Z][A-Z0-9-]+)\b', body)
    if any(last_visible(main, n) and canonical(visible_text(n)).casefold() in {'подробнее здесь', 'подробнее', 'здесь', 'источник', 'оригинал'}
           and any(name.casefold() in destination(n, url).hostname.casefold().split('.') for name in agencies) for n in external):
        markers.append('external-reporting-frame')
    if quotation_post(main, heading, url):
        markers.append('whole-quotation-post-frame')
    return markers


def announcement_frames(main, title, host, url):
    if host != 'xakep.ru' or title is None or not own(title):
        return []
    clone = copy.deepcopy(main)
    for node in list(clone.xpath('.//*[@id="current_issue_box"]')):
        if issue_widget(node, host) or extended_issue(node, host):
            node.drop_tree()
    # Собственное объяснение, код, таблицы или цитируемый чужой анонс
    # не заменяются выводом о типе всей публикации.
    if clone.xpath('.//blockquote|.//q|.//pre|.//code|.//table'):
        return []
    headings = [n for n in clone.xpath('.//h1|.//h2|.//h3|.//h4|.//h5|.//h6') if own(n) and visible_text(n)]
    if any(not re.fullmatch(r'Скидк\w*\s+читател\w*!?', visible_text(n), re.I) for n in headings):
        return []
    heading = canonical(visible_text(title))
    body = canonical(visible_text(clone))
    paragraphs = [n for n in clone.xpath('.//p') if own(n) and visible_text(n)]
    values = [canonical(visible_text(n)) for n in paragraphs]
    external = [n for n in clone.xpath('.//a[@href]') if own(n)
                and (target := destination(n, url)) is not None and target.hostname.removeprefix('www.') != host]
    promise = lambda v: bool(re.search(r'\b(?:расскажут|покажут|объяснят)\b.*\b(?:участник\w*|слушател\w*)\b', v, re.I))
    questions = lambda v: bool(re.search(r'\b(?:ответят|поделятся)\b.*\b(?:вопрос\w*|план\w*)\b', v, re.I))
    registration = lambda v: bool(re.search(r'\bрегистраци\w*\b.*\b(?:участник\w*|участи\w*)\b', v, re.I))
    lists = [n for n in clone.xpath('.//ul|.//ol') if own(n) and visible_text(n)]
    candidates = set(paragraphs + lists)
    selected = [n for n in clone.iter() if n in candidates and not any(a in candidates for a in n.iterancestors())]
    covered = ''.join(''.join(canonical(visible_text(n)).split()) for n in selected)
    # Для программы мероприятия весь текст покрыт неперекрывающимися
    # ролями в исходном порядке; свободная проза вне них не угадывается.
    complete = covered == ''.join(body.split())
    markers = []
    if (re.search(r'\b(?:тур|конференци\w*|семинар\w*|вебинар\w*)\b', heading, re.I)
            and values and promise(values[0]) and registration(values[-1])
            and all(promise(v) or questions(v) or registration(v) for v in values)
            and lists and complete and external):
        markers.append('event-program-registration-frame')
    if (re.match(r'^(?:Новая книга|Вышла книга)\b', heading, re.I)
            and re.search(r'\bпредставля(?:ем|ют)\s+новую\s+книгу\b', body, re.I)
            and re.search(r'\bпрочитав\s+книгу\b.*\bузнаешь\b', body, re.I)
            and re.search(r'\bкнига\s+уже\s+в\s+продаже\b', body, re.I)
            and re.search(r'\bпромокод\w*\b', body, re.I) and external):
        markers.append('book-sale-announcement-frame')
    return markers


def review(content, url):
    result = previous(content, url) | dict(policy=POLICY)
    if result['status'] not in {'not-applicable', 'no-explicit-marker'}:
        return result
    decoded = decode(content)
    if not decoded.strip():
        return result
    tree = html.fromstring(repair_markup(decoded)[0])
    main, title, host = publication_scope(tree, url)
    if main is None or not own(main):
        return result
    origin = publication_frames(main, title, host, url)
    announcements = announcement_frames(main, title, host, url)
    markers = origin + announcements
    if not markers:
        return result
    root = tree.getroottree()
    return result | dict(status='primary-origin-review-required' if origin else 'primary-announcement-review-required',
                         markers=markers, evidence_xpath=root.getpath(main),
                         title_xpath=root.getpath(title) if title is not None else None,
                         requires_review=True, quality_decision=None)
