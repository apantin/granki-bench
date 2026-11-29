"""Издательское представление и конечная навигация, отдельно от авторской прозы."""
import re
from collections import Counter
from urllib.parse import urlsplit

from lxml import html

from .command_reference import extract as previous
from .keyboard_chords import repair_markup
from .publication_cleanup import local_path, normalized
from ..html_structure import choose_main, choose_editorial_main, decode
from ..liveinternet_body import bind as liveinternet_bind, terminal
from ..publication_body import has

VERSION = 'clean-v27-publisher-roles-candidate'
JOBS = r'(?:директор|руководитель|контент-маркетолог|редактор|эксперт|специалист|аналитик|аудитор|основатель|менеджер)'
INLINE = {'span', 'em', 'strong', 'b', 'i', 'a', 'u', 'small'}


def plain(node):
    return all(n.tag in INLINE for n in node.iterdescendants())


def introduction(main, author, counts):
    if not author or (main.text or '').strip():
        return
    blocks = [n for n in main.iterdescendants()
              if n.tag in {'p', 'h1', 'h2', 'h3', 'h4', 'blockquote', 'pre', 'table', 'ul', 'ol'}
              and n.text_content().strip()]
    if not blocks or blocks[0].tag != 'p':
        return
    node = blocks[0]; text = normalized(node.text_content()); name = normalized(author)
    marker = re.search(r'\b(?:рассказал[аи]?|написал[аи]?|составил[аи]?)\b', text)
    if marker is None or not re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text[:marker.start()]):
        return
    prefix = text[:marker.start()].strip()
    named_job = (re.match(JOBS + r'\b', prefix) is not None
                 or prefix.startswith(name + ',') and re.search(JOBS + r'\b', prefix[len(name):]))
    valid = (plain(node) and named_job and not any(n.tag in {'blockquote', 'pre', 'table'} for n in node.iterancestors() if n is not main)
             and not re.search(r'[.!?]\s+[А-ЯЁA-Z]', ' '.join(node.text_content().split()).rstrip('.!?'))
             and (text[marker.start():].startswith('рассказал') or 'нетологи' in text))
    if valid:
        node.drop_tree(); counts['removed_publisher_introductions'] += 1
    else:
        counts['unresolved_publisher_introductions'] += 1


def lead_credit(tree, main, counts):
    headers = [n for n in tree.xpath('//div') if has(n, 'content-block_article-announce')]
    titles = tree.xpath('//h1'); bodies = tree.xpath('//*[@id="ArticleItem"]')
    if (len(headers) != 1 or len(titles) != 1 or len(bodies) != 1
            or headers[0] not in titles[0].iterancestors()
            or main is not bodies[0] and bodies[0] not in main.iterancestors()
            or headers[0] is bodies[0] or headers[0] in bodies[0].iterancestors()
            or bodies[0] in headers[0].iterancestors()):
        return
    paragraphs = [n for n in headers[0].xpath('.//p')
                  if any(has(a, 'article-announce__text') for a in n.iterancestors())]
    if len(paragraphs) != 1:
        return
    node = paragraphs[0]; text = ' '.join(node.text_content().split())
    match = re.search(r'(?:(?:Об этих и других (?:ситуациях|вопросах))\s+)?рассказывает\s+', text)
    if match is None:
        return
    credit = text[match.end():].rstrip('.'); prefix = text[:match.start()].rstrip(' ,')
    # Кредит заканчивается полным именем, а не собственной последующей фразой.
    valid = (plain(node) and bool(prefix) and re.search(JOBS + r'\b', credit, re.I)
             and re.search(r'\b[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+$', credit)
             and not re.search(r'[!?]|\.\s+[А-ЯЁA-Z]', credit))
    if valid:
        node.text = prefix + ('?' if prefix.startswith(('Как ', 'Какие ', 'Что ')) and not prefix.endswith(('?', '.', '!')) else '')
        for child in list(node):
            node.remove(child)
        counts['removed_lead_credit_clauses'] += 1
    else:
        counts['unresolved_lead_credit_clauses'] += 1


def li_series(main, title, owner, counts):
    for node in list(main.xpath('./blockquote')):
        if not node.xpath('./b') or not normalized(node[0].text_content()).startswith('серия сообщений '):
            continue
        heading = node[0]; labels = heading.xpath('./a')
        fragments = [heading.tail or '']; descriptions = []
        for child in list(node)[1:]:
            if child.tag == 'blockquote':
                descriptions.append(child)
            elif child.tag == 'br':
                fragments.append('\n')
            else:
                fragments.append(child.text_content())
            fragments.append(child.tail or '')
        lines = [line.strip() for line in ''.join(fragments).splitlines() if line.strip()]
        parts = [re.fullmatch(r'Часть\s+(\d+)\s*-\s*(.+)', line) for line in lines]
        links = node.xpath('.//a'); post_links = [a for a in links if a not in labels]
        valid = (node[0].tag == 'b' and len(labels) == 1 and terminal(main, node)
                 and not (node.text or '').strip()
                 and re.fullmatch(r'серия сообщений ["«].+["»]:', normalized(heading.text_content()))
                 and len(descriptions) <= 1 and all(not len(n) and n is node[1] for n in descriptions)
                 and re.fullmatch(re.escape(owner) + r'/rubric/\d+/?', local_path(labels[0].get('href', ''), 'liveinternet.ru') or '')
                 and len(parts) >= 2 and all(parts) and len(parts) == len(post_links) + 1
                 and len({p[1] for p in parts}) == len(parts)
                 and Counter(normalized(p[2]) for p in parts) == Counter([normalized(title or '')] + [normalized(a.text_content()) for a in post_links])
                 and all(re.fullmatch(re.escape(owner) + r'/post\d+/?', local_path(a.get('href', ''), 'liveinternet.ru') or '') for a in post_links)
                 and all(n.tag in {'b', 'a', 'br', 'blockquote'} for n in node.iterdescendants())
                 and all(not len(a) and (a.text or '').strip() for a in links))
        if valid:
            node.drop_tree(); counts['removed_blog_navigation'] += 1
        else:
            counts['unresolved_blog_navigation'] += 1


def lj_series(main, counts):
    for label in list(main.xpath('./b')):
        if not re.fullmatch(r'другие посты(?: из [^:]+)?:', normalized(label.text_content())):
            continue
        rest = list(label.itersiblings()); links = [n for n in rest if n.tag == 'a' and n.get('href')]
        valid = not len(label) and not (label.tail or '').strip() and len(links) >= 2
        hosts = set()
        for node in rest:
            valid = valid and not (node.tail or '').strip() and not len(node)
            if node in links:
                try:
                    host = urlsplit(node.get('href')).hostname or ''
                except ValueError:
                    valid = False
                    continue
                valid = (valid and host.endswith('.livejournal.com') and bool(node.text_content().strip())
                         and re.fullmatch(r'/\d+\.html', local_path(node.get('href'), host) or '') is not None)
                hosts.add(host)
            else:
                valid = (valid and not (node.text or '').strip()
                         and (node.tag == 'br' or node.tag == 'a' and re.fullmatch(r'cutid\d+-end', node.get('name', ''))))
        if valid and len(hosts) == 1:
            label.drop_tree()
            for node in rest:
                node.drop_tree()
            counts['removed_blog_navigation'] += 1
        else:
            counts['unresolved_blog_navigation'] += 1


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    roles = ['publisher_introductions', 'lead_credit_clauses', 'blog_navigation']
    counts = {prefix + role: 0 for role in roles for prefix in ['removed_', 'unresolved_']}
    if host not in {'netology.ru', 'kontur.ru', 'liveinternet.ru'} and not host.endswith('.livejournal.com'):
        return before, metadata | counts | dict(clean_version=VERSION)
    fixed, chords = repair_markup(decode(content)); tree = html.fromstring(fixed)
    binding = liveinternet_bind(tree, host, url)
    if binding is not None:
        li_series(binding['main'], metadata.get('title'), binding['owner_path'], counts)
    else:
        main, method = choose_main(tree, host)
        if main is None:
            main, method = choose_editorial_main(tree, host)
        if main is not None:
            if host == 'netology.ru' and method == 'class:entry-content':
                introduction(main, metadata.get('author'), counts)
            elif host == 'kontur.ru' and method == 'profile:ArticleItem-text':
                lead_credit(tree, main, counts)
            elif host.endswith('.livejournal.com') and has(main, 'entry-content'):
                lj_series(main, counts)
    if not any(v for k, v in counts.items() if k.startswith('removed_')):
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
