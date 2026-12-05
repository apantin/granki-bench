"""Явный UI LiveJournal и отдельный конечный фотокредит поверх неизменной v40."""
from difflib import SequenceMatcher
import re
from urllib.parse import urlsplit

from lxml import html

from .terminal_navigation import extract as previous
from .keyboard_chords import repair_markup
from .navigation import destination, tracking_only
from .service_residue import following_is_empty
from .text_tables import safe
from ..cleaning import words
from ..html_structure import choose_main, decode
from ..publication_body import has

VERSION = 'clean-v43-blog-residue-candidate'
COUNTERS = ('removed_native_category_panels', 'removed_terminal_photo_credits',
            'unresolved_blog_residue')
PHOTO_CREDIT = re.compile(
    r'(?:Фото|Фотографии)\s*:?\s+[А-ЯЁ][а-яё-]+'
    r'(?:\s+[А-ЯЁ][а-яё-]+){1,2}(?:\s+\([А-ЯЁ][А-Яа-яЁё -]*\))?\.?')


def category_panel(node):
    parent = node.getparent()
    if (node.tag != 'section' or parent is None
            or any(a.tag in {'blockquote', 'q', 'pre', 'code', 'table'}
                   or has(a, 'b-singlepost-body') for a in node.iterancestors())
            or not (has(parent, 'aentry-post') or has(parent, 'b-singlepost-wrapper'))
            or set(node.get('class', '').split()) - {'category-panel', 'category-panel--innner-content'}
            or not has(node, 'category-panel') or node.get('nglj-cat-suggester') != ''
            or node.get('ng-show') != 'catSuggester.isShown()' or node.get('ng-cloak') != ''
            or set(node.attrib) - {'class', 'nglj-cat-suggester', 'ng-show', 'ng-cloak'}
            or (node.text or '').strip() or len(node) != 2):
        return False
    caption, items = node
    if (caption.tag != 'span' or set(caption.get('class', '').split()) != {'category-panel__caption'}
            or set(caption.attrib) != {'class'} or len(caption) or not caption.text_content().strip()
            or (caption.tail or '').strip() or items.tag != 'ul'
            or set(items.get('class', '').split()) != {'category-panel__list'}
            or set(items.attrib) != {'class'} or (items.text or '').strip()
            or (items.tail or '').strip() or not len(items)):
        return False
    for item in items:
        if (item.tag != 'li' or not has(item, 'category-panel__item')
                or set(item.get('class', '').split()) - {'category-panel__item', 'js--cat-item'}
                or set(item.attrib) - {'class', 'ng-show', 'ng-click', 'data-human-name'}
                or (item.text or '').strip() or (item.tail or '').strip() or len(item) != 1):
            return False
        child = item[0]
        if (not safe(child) or (child.tail or '').strip()
                or not child.text_content().strip()):
            return False
        if has(child, 'tag'):
            if (child.tag != 'span' or set(child.attrib) != {'class'}
                    or set(child.get('class', '').split()) != {'tag'} or len(child) != 1
                    or (child.text or '').strip()
                    or not item.get('data-human-name') or item.get('ng-click') is not None
                    or not (item.get('ng-show') or '').startswith('catSuggester.catIsShown(')):
                return False
            link = child[0]
            target = destination(link, 'https://www.livejournal.com/')
            if (link.tag != 'a' or len(link) or (link.tail or '').strip()
                    or not safe(link) or set(link.attrib) != {'class', 'href'}
                    or set(link.get('class', '').split()) != {'tag__link'}
                    or target is None or target.hostname != 'www.livejournal.com'
                    or not re.fullmatch(r'/category/[A-Za-z0-9_-]+/?', target.path)
                    or not tracking_only(target)):
                return False
        elif has(child, 'category-panel__link'):
            if (child.tag != 'a' or len(child) or set(child.attrib) != {'class', 'href'} or child.get('href') != ''
                    or set(child.get('class', '').split()) != {'category-panel__link'}
                    or item.get('ng-show') != 'catSuggester.getCancelledCats().length > 0'
                    or item.get('ng-click') != 'catSuggester.reacceptAll()'
                    or item.get('data-human-name') is not None):
                return False
        else:
            return False
    return True


def only_removed_labels(before, after, labels):
    """Повторное извлечение не вправе добавить или потерять другую прозу."""
    # Пробелы/границы абзацев не дают выровнять одинаковые авторские абзацы
    # через удаляемый UI и ошибочно объявить их потерянными.
    old, new = re.findall(r'\w+|\s+|[^\w\s]', before), re.findall(r'\w+|\s+|[^\w\s]', after)
    allowed = [words(label) for label in labels]
    for op, a, b, c, d in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == 'equal':
            continue
        if op != 'delete' and not all(token.isspace() for token in new[c:d]):
            return False
        fragment = ''.join(old[a:b])
        removed = words(fragment)
        if not removed:
            if fragment.strip() and fragment.strip() not in {'-', '*', '#'} and not any(fragment.strip() in label for label in labels):
                return False
            continue
        if not any(any(tokens[i:i+len(removed)] == removed
                       for i in range(len(tokens)-len(removed)+1)) for tokens in allowed):
            return False
    return True


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    counts = dict.fromkeys(COUNTERS, 0)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if not host.endswith('.livejournal.com'):
        return before, metadata | counts | dict(clean_version=VERSION)
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    labels = []
    for node in list(tree.xpath('//section[contains(concat(" ",normalize-space(@class)," ")," category-panel ")]')):
        if category_panel(node):
            labels.append(' '.join(node.itertext()))
            node.drop_tree()
            counts['removed_native_category_panels'] += 1
        else:
            counts['unresolved_blog_residue'] += 1
    main, method = choose_main(tree, host)
    if (main is not None and method == metadata.get('extraction_method')
            and main.tag == 'article' and has(main, 'b-singlepost-body')
            and safe(main) and main.xpath('.//img')):
        for node in main.xpath('./br'):
            value = (node.tail or '').strip()
            if (not len(node) and safe(node) and not (node.text or '').strip()
                    and PHOTO_CREDIT.fullmatch(value) and following_is_empty(node)):
                labels.append(value)
                node.tail = None
                counts['removed_terminal_photo_credits'] += 1
    if not labels:
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    if (any(after.get(k) != metadata.get(k) for k in ['extraction_method', 'author', 'author_method', 'title', 'date'])
            or clean.code_blocks != before.code_blocks
            or not only_removed_labels(before.raw, clean.raw, labels)):
        return before, metadata | dict.fromkeys(COUNTERS, 0) | dict(
            unresolved_blog_residue=1, clean_version=VERSION)
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
