"""Самостоятельные legacy-листинги Habr с безопасным inline-оформлением."""
import re
from urllib.parse import urlsplit

from lxml import html

from .code_boundaries import extract as previous, prose_group
from .keyboard_chords import repair_markup
from ..habr_body import safe
from ..html_structure import choose_main, choose_editorial_main, decode

VERSION = 'clean-v25-formatted-code-candidate'
FORMATTING = {'br', 'span', 'strong', 'b', 'em', 'i', 'nobr', 'a'}
PROMPT = re.compile(r'^[A-Za-z_][A-Za-z0-9_.@-]*[>#]\s+\S')
ASSIGNMENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_.-]*\s*=')
FIELD = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*:\s*')
COMMENT = re.compile(r'^(?://|#|/\*|\*|\*/)')


def render(node):
    if node.tag == 'br':
        return '\n'
    return (node.text or '') + ''.join(render(child) + (child.tail or '') for child in node)


def simple_markup(node):
    for child in node.iterdescendants():
        if child.tag not in FORMATTING:
            return False
        if child.tag == 'a':
            if (set(child.attrib) - {'href', 'id', 'name'} or len(child)
                    or child.text_content().strip()):
                return False
        elif child.attrib or child.tag == 'br' and (len(child) or child.text):
            return False
    return True


def prose(value):
    # Имя секции остаётся частью инструкции, не превращает её в программу.
    return prose_group(re.sub(r'\[[A-Za-z_][A-Za-z0-9_]*\]', ' ', value))


def program_lines(value):
    return [line.strip() for line in value.splitlines() if line.strip()]


def is_program(value, context):
    lines = program_lines(value)
    return bool(lines and context and all(
        PROMPT.match(line) or ASSIGNMENT.match(line) or FIELD.match(line)
        or COMMENT.match(line) or re.fullmatch(r'[{}();,\s]+', line) for line in lines))


def repair(main, host):
    counts = dict(masked_formatted_code_blocks=0, preserved_formatted_code_prose_groups=0,
                  formatted_code_prose_review_required=0, unresolved_formatted_code_blocks=0)
    if main is None or host != 'habr.com':
        return counts
    for node in list(main.xpath('.//code')):
        before, after = node.getprevious(), node.getnext()
        if (node.getparent() is not main or node.attrib or not safe(node)
                or before is None or after is None or before.tag != 'br' or after.tag != 'br'
                or (before.tail or '').strip() or (node.tail or '').strip()
                or not any(n.tag not in {'br', 'span'} for n in node.iterdescendants())):
            continue
        if not simple_markup(node):
            counts['unresolved_formatted_code_blocks'] += 1
            continue
        value = render(node)
        groups = [part.strip() for part in re.split(r'\n\s*\n', value) if part.strip()]
        kinds = [prose(part) for part in groups]
        context = any(PROMPT.match(line) or ASSIGNMENT.match(line)
                      or FIELD.match(line) and '_' in line.split(':', 1)[0]
                      for line in program_lines(value))
        if (not groups or all(kinds)
                or any(not own and (any(prose(line) for line in program_lines(part))
                                    or not is_program(part, context)) for part, own in zip(groups, kinds))):
            counts['unresolved_formatted_code_blocks'] += 1
            continue
        node.tag = 'div'
        node.text = None
        node[:] = []
        for part, own in zip(groups, kinds):
            if not own and len(node) and node[-1].tag == 'pre':
                node[-1].text += '\n\n' + part
                continue
            child = html.Element('p' if own else 'pre')
            child.text = part
            node.append(child)
        counts['masked_formatted_code_blocks'] += 1
        counts['preserved_formatted_code_prose_groups'] += sum(kinds)
    counts['formatted_code_prose_review_required'] = counts['preserved_formatted_code_prose_groups']
    return counts


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    counts = repair(None, host)
    if host != 'habr.com':
        return before, metadata | counts | dict(clean_version=VERSION)
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    main, _ = choose_main(tree, host)
    if main is None:
        main, _ = choose_editorial_main(tree, host)
    counts = repair(main, host)
    if not counts['masked_formatted_code_blocks']:
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    after.update({key: metadata[key] for key in ['author', 'author_method', 'title', 'date'] if key in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
