"""Явные русские атрибуции оставшихся цитат и конфликт первичных кредитов."""
import json
import re
from urllib.parse import urlsplit

from lxml import html

from .html_structure import choose_editorial_main, choose_main, decode
from .publication_body import bind
from .residual_roles import normalized, review as previous, same_author as previous_same_author

POLICY = 'explicit-residual-roles-v2'
WORD = r'[А-ЯЁ][а-яё]+(?:-[А-ЯЁ]?[а-яё]+)?'
PERSON = rf'(?:{WORD}\s+{WORD}(?:\s+{WORD})?|(?:[А-ЯЁ]\.\s*){{1,2}}{WORD})\b(?!\s+{WORD})'
VERB = (r'(?i:сказал[аи]?|говорил[аи]?|говорит|говаривал[аи]?|ответил[аи]?|отвечал[аи]?|'
        r'пишет|писал[аи]?|написал[аи]?|заметил[аи]?|отметил[аи]?|подчеркнул[аи]?|'
        r'объяснил[аи]?|рассказал[аи]?|сообщил[аи]?|заявил[аи]?|охарактеризовал[аи]?|вспоминал[аи]?|'
        r'любил[аи]?\s+(?:говорить|отвечать))')
GAP = r'[^.!?«»“”"]*'
DESCRIPTOR = r'(?:(?:[а-яё]+(?:ский|ный|ний)\s+)?(?:писатель|поэт|историк|философ|уч[её]ный)\s+)?'
BEFORE = [re.compile(rf'(?P<name>{PERSON})\s+{VERB}\b(?P<bridge>{GAP})$'),
          re.compile(rf'\b{VERB}\b\s+{DESCRIPTOR}(?P<name>{PERSON})\s*[:,—–-]?\s*$')]
AFTER = re.compile(rf'^[\s,.;:—–-]*{VERB}\b\s+(?P<name>{PERSON})(?=\W|$)')
SPEECH_INTRO = re.compile(r'^\s*(?:(?:так|следующее|словами|фразой|следующими словами)\s*)?[:—–-]?\s*$', re.I)
NAMED_OBJECT = re.compile(r'\b(?:книг[ауие]|роман[аеу]?|повест[ьи]|рассказ|пьес[ауе]|фильм|'
                          r'стать[яюие]|названи[ея]|термин|понятие|слово|кнопк[ауе])\s*$', re.I)
RELATION = re.compile(r'\b(?:мой|моя|наш|наша)\s+(?:руководитель|начальник|наставник|учитель|'
                      r'преподаватель|коллега|друг|подруга|мама|отец)\b', re.I)
QUOTES = re.compile(r'«([^«»]+)»|“([^“”]+)”|"([^"\r\n]+)"')
SIMULATED = re.compile(r'\b(?:представим|вообразим|допустим|предположим|вымышлен\w*|'
                       r'гипотетическ\w*|условн\w*\s+(?:диалог|пример)|мысленн\w*\s+эксперимент)\b', re.I)
SKIP = {'pre', 'code', 'script', 'style', 'aside', 'nav', 'footer', 'form', 'button', 'template'}
BLOCK = {'p', 'div', 'li', 'blockquote', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'table', 'tr', 'section'}
DOCUMENT = re.compile(r'\b(?:суд\w*|кодекс\w*|закон\w*|постановлен\w*|определен\w*)\b', re.I)
DOC_ID = re.compile(r'\b[0-9]{1,2}\.[0-9]{2}\.[0-9]{4}\b|№\s*\S+')
DOC_VERB = re.compile(r'\b(?:следует|указан[оаы]?|установлен[оаы]?|сказан[оаы]?|предусмотрен[оаы]?)\b', re.I)
OWN_SAMPLE = re.compile(r'\b(?:проект|образец|придумал\w*|предлагаю|мой|наш|термин|слово|кнопк\w*|поле|название)\b', re.I)
INFINITIVE = re.compile(r'\b[а-яё]+(?:ть|ти|чь)\b', re.I)
UNASSERTED = re.compile(r'\b(?:не\s+' + VERB + r'|если\s+бы|мог(?:ла)?\s+бы|сказал[аи]?\s+бы)\b', re.I)


def same_author(first, second):
    # Инициалы могут быть как в опубликованной подписи, так и в речевом кредите.
    if previous_same_author(first, second) or previous_same_author(second, first):
        return True
    words = lambda value: re.findall(r'[^\W\d_]+', value.casefold())
    a, b = words(first), words(second)
    # Начальное «Сам/Автор» не превращает точное полное имя в другого человека.
    return (len(a) == 3 and len(b) == 2 and a[-2:] == b
            or len(b) == 3 and len(a) == 2 and b[-2:] == a)


def paragraphs(node):
    def render(n):
        if not isinstance(n.tag, str) or n.tag in SKIP:
            return '\n\n'
        if n.tag == 'br':
            return '\n'
        value = n.text or ''
        for child in n:
            fragment = render(child)
            value += ('\n\n' + fragment + '\n\n' if child.tag in BLOCK else fragment)
            value += child.tail or ''
        return value
    return [' '.join(value.split()) for value in re.split(r'\n\s*\n', render(node)) if value.strip()]


def byline_conflict(tree, main, host, url):
    if host != 'netology.ru':
        return False
    canonical = tree.xpath('/html/head/link[@rel="canonical"]/@href')
    if len(canonical) != 1:
        return False
    target, expected = urlsplit(canonical[0]), urlsplit(url)
    if (target.scheme not in {'http', 'https'} or target.hostname != expected.hostname
            or target.path.rstrip('/') != expected.path.rstrip('/')):
        return False
    visible = set()
    for node in main.xpath('.//div'):
        if ('ntlgy-author' not in node.get('class', '').split()
                or node.get('data-container-name') not in {'Автор (десктоп)', 'Автор (мобильный)'}
                or any(n.tag in SKIP | {'blockquote'} for n in node.iterancestors() if n is not main)):
            continue
        fields = node.xpath('./p')
        if len(fields) == 2 and normalized(fields[1].text_content()) == normalized('Автор Нетологии'):
            visible.add(normalized(fields[0].text_content()))
    articles = []
    for node in tree.xpath('/html/head/script[@type="application/ld+json"]'):
        try:
            value = json.loads(node.text or '')
        except (ValueError, TypeError):
            continue
        for item in value if isinstance(value, list) else [value]:
            if not isinstance(item, dict):
                continue
            entries = item.get('@graph', [item])
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if isinstance(entry, dict) and entry.get('@type') == 'Article':
                    articles.append(entry)
    if len(articles) != 1:
        return False
    article_url = articles[0].get('url')
    if article_url and (not isinstance(article_url, str) or article_url.rstrip('/') != canonical[0].rstrip('/')):
        return False
    author = articles[0].get('author')
    people = author if isinstance(author, list) else [author]
    declared = {normalized(p['name']) for p in people
                if isinstance(p, dict) and p.get('@type') == 'Person'
                and isinstance(p.get('name'), str) and p['name'].strip()}
    return bool(visible and declared and any(not any(same_author(v, d) for d in declared) for v in visible))


def review(content, url, *, extracted_raw, author=''):
    result = previous(content, url, extracted_raw=extracted_raw, author=author) | dict(policy=POLICY)
    decoded = decode(content)
    if not decoded.strip():
        return result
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
        return result
    path = tree.getroottree().getpath(main)
    findings = list(result['findings'])
    if byline_conflict(tree, main, host, url):
        findings.append(dict(role='primary-byline-conflict', source_xpath=path, decision='hold'))
    blocks = paragraphs(main)
    source = normalized(' '.join(blocks))
    raw = ' ' + normalized(extracted_raw) + ' '
    for index, block in enumerate(blocks):
        for match in QUOTES.finditer(block):
            quote = next(v for v in match.groups() if v is not None)
            tokenized = normalized(quote)
            if (not tokenized or (' ' + tokenized + ' ') not in raw
                    or (' ' + source + ' ').count(' ' + tokenized + ' ') != 1):
                continue
            prefix, suffix = block[:match.start()], block[match.end():]
            if NAMED_OBJECT.search(prefix):
                continue
            context = prefix + ' ' + suffix
            if (SIMULATED.search(context) or UNASSERTED.search(context)
                    or index and SIMULATED.search(blocks[index - 1])):
                continue
            credit = None
            for pattern, value in [(p, prefix) for p in BEFORE] + [(AFTER, suffix)]:
                bound = pattern.search(value)
                if bound:
                    bridge = bound.groupdict().get('bridge')
                    if bridge is not None and not (SPEECH_INTRO.fullmatch(bridge)
                                                   or bridge.rstrip().endswith(':') and not re.search(r'[,;]', bridge)):
                        continue
                    credit = bound['name']
                    break
            if credit and same_author(credit, author):
                continue
            # Предыдущие цитаты не дают новому слову в кавычках их речевую роль.
            relation_prefix = QUOTES.sub('', prefix)
            relation = RELATION.search(relation_prefix)
            relational = (relation is not None
                          and re.search(rf'\b{VERB}\b{GAP}$', relation_prefix[relation.end():])
                          and (re.search(r'\b(?:фразой|словами)\s*[:—–-]?\s*$', relation_prefix, re.I)
                               or relation_prefix.rstrip().endswith(':')))
            if credit or relational:
                findings.append(dict(role='attributed-quotation-residue', source_xpath=path,
                                     paragraph=index, quote_start=match.start(), quote_end=match.end(),
                                     decision='reject' if author or relational else 'hold'))
                continue
            cited = (blocks[index - 1] + ' ' if index else '') + context
            if (DOCUMENT.search(cited) and DOC_ID.search(cited) and DOC_VERB.search(cited)
                    and len(re.findall(r'\w+', quote)) > 1 and INFINITIVE.search(quote)
                    and not OWN_SAMPLE.search(context)):
                # Соседняя ссылка на акт не доказывает буквальность: отдельное удержание.
                findings.append(dict(role='cited-document-quotation', source_xpath=path,
                                     paragraph=index, quote_start=match.start(), quote_end=match.end(),
                                     decision='hold'))
    status = ('explicit-residue' if any(f['decision'] == 'reject' for f in findings)
              else 'review-required' if findings else 'no-explicit-residue')
    return result | dict(status=status, findings=findings)
