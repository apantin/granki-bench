"""Явные приглашения, партнёрские хвосты и старые шапки; v32 неизменна."""
import re
from datetime import date
from urllib.parse import urlsplit

from lxml import html

from .signed_inserts import extract as previous, drop_insertion
from .text_tables import safe
from .navigation import destination, tracking_only
from .keyboard_chords import repair_markup
from .publication_cleanup import normalized
from ..cleaning import CleanText
from ..html_structure import choose_main, choose_editorial_main, decode
from ..publication_body import bind, has

VERSION = 'clean-v33-body-tails-candidate'
INLINE = {'a', 'span', 'b', 'strong', 'em', 'i', 'u', 's', 'small', 'abbr', 'br'}
COUNTERS = ('removed_terminal_service_invitations', 'removed_service_offer_incuts',
            'removed_partner_footers', 'removed_series_footer_links',
            'removed_legacy_issue_headers', 'unresolved_body_tail_cleanup')


def simple_block(node):
    if node.tag not in {'p', 'div'} or not safe(node):
        return False
    allowed = INLINE | ({'p'} if node.tag == 'div' else set())
    paragraphs = node.xpath('.//p')
    if len(paragraphs) > 1:
        return False
    if paragraphs and ((node.text or '').strip()
                       or any(n is not paragraphs[0] for n in node)
                       or (paragraphs[0].tail or '').strip()):
        return False
    return all(n.tag in allowed and safe(n) for n in node.iterdescendants())


def last_block(main):
    for node in reversed(main):
        if (node.tail or '').strip():
            return None
        if not isinstance(node.tag, str):
            continue
        if node.tag == 'br' and not len(node) and not (node.text or '').strip():
            continue
        return node
    return None


def terminal_invitation(node, url):
    if not simple_block(node):
        return False
    links = node.xpath('.//a[@href]')
    if len(links) != 1 or len(links[0]) or destination(links[0], url) is None:
        return False
    value = normalized(node.text_content())
    label = normalized(links[0].text_content())
    # Не раскрываем сокращённые URL и не выводим из них принадлежность сервиса.
    order = (re.fullmatch(r'(?:попробовать|протестировать) [^.!?]+\.', value)
             and 'вы можете' in value
             and re.search(r'доступ(?:ен|на|ны|но) для заказа', value)
             and label in {'в панели управления', 'панель управления'})
    trial = (re.fullmatch(r'хотите [^.!?]+\? [^.!?]+\.', value)
             and re.search(r'уже доступ(?:ен|на|ны|но)\b', value)
             and label.startswith(('в нашей ', 'в нашем ', 'в наших ')))
    return bool(order or trial)


def service_offer(node, main, url):
    if node.tag != 'div' or node.getparent() is not main or not has(node, 'incut'):
        return False
    if not simple_block(node):
        return False
    links = node.xpath('.//a[@href]')
    if len(links) != 1 or len(links[0]):
        return False
    target = destination(links[0], url)
    if (target is None or target.hostname.removeprefix('www.') != 'texterra.ru'
            or not re.fullmatch(r'/services/[^?#]+', target.path)
            or not tracking_only(target)):
        return False
    # Двухфразовая самостоятельная врезка, а не смешанное объяснение услуги.
    return bool(re.fullmatch(r'устали [^.!?]+[.!?] [^.!?]+лучшее решение[^.!?]+\.',
                             normalized(node.text_content())))


def legacy_header(tree, metadata, raw):
    bound = bind(tree, 'zavtra.ru')
    if bound is None or bound['method'] != metadata.get('extraction_method'):
        return False
    main = bound['main']; title = ' '.join(bound['title'].text_content().split())
    lines = raw.splitlines()
    if (len(lines) < 6 or not lines[0].startswith('# ') or lines[1].strip()
            or normalized(lines[0][2:]) != normalized(title)
            or normalized(lines[2]) != normalized(title)):
        return False
    for spacer in main:
        if (spacer.tag != 'div' or not has(spacer, 'ispacer') or len(spacer)
                or not safe(spacer) or (spacer.text or '').strip()
                or normalized(spacer.tail or '') != normalized(title)):
            continue
        index = main.index(spacer); breaks = list(main)[index + 1:index + 4]
        if len(breaks) != 3 or any(n.tag != 'br' or len(n) or not safe(n) for n in breaks):
            continue
        issue = (breaks[0].tail or '').strip(); stamp = (breaks[1].tail or '').strip()
        match = re.fullmatch(r'Date:\s*([0-9]{1,2})-([0-9]{1,2})-([0-9]{4})', stamp)
        if (not re.fullmatch(r'[0-9]+\([0-9]+\)', issue) or match is None
                or lines[3].strip() != issue or lines[4].strip() != stamp
                or not (breaks[2].tail or '').strip()):
            continue
        try:
            date(int(match[3]), int(match[2]), int(match[1]))
        except ValueError:
            continue
        spacer.tail = None; breaks[0].tail = None; breaks[1].tail = None
        return True
    return False


def roman(number):
    result = ''
    for value, label in [(1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'),
                         (100, 'C'), (90, 'XC'), (50, 'L'), (40, 'XL'),
                         (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')]:
        count, number = divmod(number, value); result += label * count
    return result


def series_tail(main, raw, url):
    links = []; target_host = None
    for node in reversed(main):
        if (node.tail or '').strip() or not isinstance(node.tag, str):
            break
        if node.tag == 'br' and not len(node) and not (node.text or '').strip():
            continue
        if (node.tag == 'a' and not node.get('href') and not len(node)
                and re.fullmatch(r'cutid[0-9]+-end', node.get('name', ''))
                and not (node.text or '').strip()):
            continue
        if (node.tag != 'a' or len(node) or not safe(node)
                or not re.fullmatch(r'Part [IVXLCDM]+', node.text_content().strip())):
            break
        target = destination(node, url)
        if (target is None or not target.hostname.endswith('.livejournal.com')
                or not re.fullmatch(r'/[0-9]+\.html', target.path)
                or target.query):
            return raw, 0
        if target_host is not None and target_host != target.hostname:
            return raw, 0
        target_host = target.hostname
        links.append(node.text_content().strip())
    labels = list(reversed(links))
    if len(labels) < 2 or labels != ['Part ' + roman(i + 1) for i in range(len(labels))]:
        return raw, 0
    suffix = '\n'.join(labels) + '\n'
    if not raw.endswith('\n' + suffix):
        return raw, 0
    return raw[:-len(suffix)].rstrip() + '\n', len(labels)


def partner_tail(main, raw):
    lines = raw.splitlines(); start = None
    for index, line in enumerate(lines):
        if re.fullmatch(r'Организаторы(?: проекта [^:]+)?:\s*.+', line):
            start = index
    if start is None:
        return raw, 0
    role = re.compile(r'(?:[А-ЯЁа-яё]+[ -])?партн[её]р(?:ы)?:\s*.+', re.I)
    footer = [line for line in lines[start + 1:] if line.strip()]
    if (sum(bool(role.fullmatch(line)) for line in footer) < 2
            or any(not (role.fullmatch(line) or re.fullmatch(r'При поддержке .+', line))
                   for line in footer)):
        return raw, 0
    # Плоский хвост основного LJ-body; вложенную цитату/врезку не считаем футером.
    headers = [text for text in main.xpath('.//text()') if str(text).strip().startswith('Организаторы')]
    if len(headers) != 1:
        return raw, 0
    header = headers[0]; parent = header.getparent()
    owner = parent.getparent() if header.is_tail else parent
    if owner is not main:
        return raw, 0
    if start and re.fullmatch(r'#[A-Za-zА-Яа-яЁё0-9_]+', lines[start - 1]):
        start -= 1
    return '\n'.join(lines[:start]).rstrip() + '\n', 1


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url); counts = dict.fromkeys(COUNTERS, 0)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    journal = host.endswith('.livejournal.com')
    if host not in {'selectel.ru', 'blog.selectel.ru', 'texterra.ru', 'zavtra.ru'} and not journal:
        return before, metadata | counts | dict(clean_version=VERSION)
    fixed, chords = repair_markup(decode(content)); tree = html.fromstring(fixed)
    main, method = choose_main(tree, host)
    if main is None:
        main, method = choose_editorial_main(tree, host)
    if main is not None and method == metadata.get('extraction_method') and safe(main):
        if host in {'selectel.ru', 'blog.selectel.ru'}:
            node = last_block(main)
            if node is not None and terminal_invitation(node, url):
                drop_insertion(node); counts['removed_terminal_service_invitations'] = 1
        elif host == 'texterra.ru':
            for node in list(main):
                if service_offer(node, main, url):
                    drop_insertion(node); counts['removed_service_offer_incuts'] += 1
    if host == 'zavtra.ru' and legacy_header(tree, metadata, before.raw):
        counts['removed_legacy_issue_headers'] = 1
    dom_changed = any(counts.values())
    clean, after = previous(html.tostring(tree, encoding='unicode'), url) if dom_changed else (before, metadata)
    if (after.get('extraction_method') != metadata.get('extraction_method')
            or clean.code_blocks != before.code_blocks):
        return before, metadata | dict.fromkeys(COUNTERS, 0) | dict(
            unresolved_body_tail_cleanup=1, clean_version=VERSION)
    if dom_changed:
        after.update({key: metadata[key] for key in ['author', 'author_method', 'title', 'date'] if key in metadata})
        after['recovered_keyboard_chord_markup'] = chords
    raw, norm = clean.raw, clean.norm
    if (journal and main is not None and method == metadata.get('extraction_method')
            and main.tag == 'article' and has(main, 'b-singlepost-body') and safe(main)):
        for counter, remove in [
                ('removed_series_footer_links', lambda text: series_tail(main, text, url)),
                ('removed_partner_footers', lambda text: partner_tail(main, text))]:
            candidate_raw, count = remove(raw)
            if not count:
                continue
            candidate_norm, norm_count = remove(norm)
            if norm_count != count:
                counts['unresolved_body_tail_cleanup'] += 1
                continue
            raw, norm = candidate_raw, candidate_norm
            counts[counter] = count
    if (raw, norm) != (clean.raw, clean.norm):
        clean = CleanText(raw, norm, clean.code_blocks)
    return clean, after | counts | dict(clean_version=VERSION)
