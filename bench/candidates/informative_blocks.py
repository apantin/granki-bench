"""Явный справочный вывод, текстовые таблицы и конечные роли поверх v35."""
from copy import deepcopy
import re
from urllib.parse import urlsplit

from lxml import etree, html

from .console_results import extract as previous, pre_text, PROMPT
from .keyboard_chords import repair_markup
from .text_tables import safe, visible as previous_visible
from .body_tails import simple_block
from .navigation import destination
from ..html_structure import SKIP, choose_main, choose_editorial_main, decode, table_grid
from ..publication_body import bind

VERSION = 'clean-v36-informative-blocks-candidate'
COUNTERS = ('recovered_stack_output_blocks', 'preserved_stack_records',
            'recovered_help_output_blocks', 'preserved_help_formats',
            'separated_informative_commands', 'preserved_informative_text_tables',
            'padded_informative_table_cells', 'wrapped_informative_header_rows',
            'unseen_informative_table_images',
            'removed_flat_rss_tails', 'removed_flat_forum_tails',
            'removed_labeled_related_tails', 'unresolved_informative_blocks',
            'informative_blocks_review_required')
IDENTIFIER = r'[A-Za-z_.$][A-Za-z0-9_.$]*'
RECORD = re.compile(r'(\d+)\s+(\d+)\s+([A-Za-z0-9_./:-]+)\s+(' + IDENTIFIER + ')')
FRAME = re.compile(r'(' + IDENTIFIER + r'\+0x[0-9a-fA-F]+)\s+\[([A-Za-z0-9_.+-]+)\]')
HELP_HEADERS = {'supported formats:', 'список допустимых форматов:'}
HELP_ROW = re.compile(r'-\s+([A-Za-z][A-Za-z0-9_+-]*):\s+(.+)')
TABLE_TAGS = {'tr', 'td', 'th', 'thead', 'tbody', 'tfoot', 'caption', 'p',
              'a', 'span', 'b', 'strong', 'em', 'i', 'u', 's', 'small', 'abbr', 'br', 'img'}
COLORS = {'black': '000000', 'white': 'ffffff', 'red': 'ff0000', 'lime': '00ff00',
          'blue': '0000ff', 'yellow': 'ffff00', 'cyan': '00ffff', 'magenta': 'ff00ff',
          'gray': '808080', 'silver': 'c0c0c0', 'maroon': '800000', 'olive': '808000',
          'green': '008000', 'purple': '800080', 'teal': '008080', 'navy': '000080'}


def visible(node, main):
    if not previous_visible(node, main):
        return False
    for parent in node.iterancestors():
        if parent is main:
            return True
        if parent.tag == 'q':
            return False
    return False


def cosmetic_colors(style):
    """Только две различные непрозрачные краски, без иных CSS-свойств."""
    if not style.strip():
        return True
    values = {}
    for declaration in style.split(';'):
        if not declaration.strip():
            continue
        key, separator, value = declaration.strip().lower().partition(':')
        key, value = key.strip(), value.strip()
        if not separator or key not in {'color', 'background-color'} or key in values:
            return False
        if value in COLORS:
            value = COLORS[value]
        elif re.fullmatch(r'#[0-9a-f]{3}|#[0-9a-f]{6}', value):
            value = value[1:]
            if len(value) == 3:
                value = ''.join(c * 2 for c in value)
        else:
            return False
        values[key] = value
    return len(values) == 2 and values['color'] != values['background-color']


def output_text(node):
    clone = deepcopy(node)
    if 'style' in clone.attrib:
        if not cosmetic_colors(clone.get('style')):
            return None
        del clone.attrib['style']
    return pre_text(clone)


def session(value):
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    command = lines.pop(0) if lines and PROMPT.fullmatch(lines[0]) else None
    return command, lines


def stack_output(value):
    command, lines = session(value)
    if not lines or lines.pop(0).split() != ['PID', 'TID', 'COMM', 'FUNC']:
        return None
    groups = []
    for line in lines:
        row = RECORD.fullmatch(line)
        if row:
            if groups and not groups[-1][1]:
                return None
            groups.append((row.groups(), []))
        elif groups and FRAME.fullmatch(line):
            groups[-1][1].append(FRAME.fullmatch(line).groups())
        elif groups and line == '[unknown]':
            groups[-1][1].append((line, ''))
        else:
            return None
    return (command, groups) if groups and all(frames for _, frames in groups) else None


def help_output(value):
    command, lines = session(value)
    if (not command or not lines or lines.pop(0).casefold() not in HELP_HEADERS
            or not re.search(r'(?:^|\s)--help(?:-format)?(?:\s|$)', command)
            or re.search(r'[;&|<>`$()]', command.split(None, 1)[1])):
        return None
    result = []
    for line in lines:
        row = HELP_ROW.fullmatch(line)
        if not row:
            return None
        result.append(row.groups())
    if len(result) < 2 or len({name for name, _ in result}) != len(result):
        return None
    return command, result


def table(parent, header, rows):
    node = etree.SubElement(parent, 'table')
    for tag, values in [('th', header), *[('td', r) for r in rows]]:
        row = etree.SubElement(node, 'tr')
        for value in values:
            etree.SubElement(row, tag).text = value


def replace_outputs(main, counts):
    for node in list(main.xpath('.//pre')):
        if not visible(node, main):
            continue
        text = output_text(node)
        if text is None:
            if any(marker in node.text_content().casefold() for marker in HELP_HEADERS):
                counts['unresolved_informative_blocks'] += 1
            continue
        stacks, formats = stack_output(text), help_output(text)
        if stacks is None and formats is None:
            if any(line.split() == ['PID', 'TID', 'COMM', 'FUNC'] or line.casefold() in HELP_HEADERS
                   for line in text.splitlines()):
                counts['unresolved_informative_blocks'] += 1
            continue
        replacement = html.Element('div')
        command = stacks[0] if stacks is not None else formats[0]
        if command:
            etree.SubElement(replacement, 'pre').text = command
            counts['separated_informative_commands'] += 1
        if stacks is not None:
            for record, frames in stacks[1]:
                table(replacement, ['PID', 'TID', 'COMM', 'FUNC'], [record])
                table(replacement, ['frame', 'module'], frames)
            counts['recovered_stack_output_blocks'] += 1
            counts['preserved_stack_records'] += len(stacks[1])
        else:
            table(replacement, ['format', 'description'], formats[1])
            counts['recovered_help_output_blocks'] += 1
            counts['preserved_help_formats'] += len(formats[1])
        replacement.tail = node.tail
        node.getparent().replace(node, replacement)


def program_table(node):
    roles = {'code', 'sourcecode', 'syntaxhighlighter', 'highlight', 'highlighttable',
             'codehilite', 'prettyprint', 'hljs', 'gutter', 'linenos', 'linenums'}
    return any(roles.intersection(c.casefold() for c in (element.get('class') or '').split())
               or any(c.casefold().startswith(('language-', 'lang-', 'code-', 'code_', 'hljs-'))
                      for c in (element.get('class') or '').split()) for element in node.iter())


def wrap_explicit_header(node, width):
    children = list(node)
    start = int(bool(children and children[0].tag == 'caption'))
    cells = []
    for child in children[start:]:
        if child.tag != 'th':
            break
        cells.append(child)
    if not cells:
        return 0
    if (len(cells) != width or (node.text or '').strip()
            or any((cell.tail or '').strip() for cell in cells)
            or any(n.tag not in {'tr', 'thead', 'tbody', 'tfoot'} for n in children[start + len(cells):])):
        return None
    row = html.Element('tr')
    node.insert(start, row)
    for cell in cells:
        row.append(cell)
    return 1


def recover_tables(main, counts):
    for node in list(main.xpath('.//table')):
        if not visible(node, main) or table_grid(node) is not None or program_table(node):
            continue
        if (not safe(node) or any(n.tag not in TABLE_TAGS or not safe(n) for n in node.iterdescendants())
                or node.xpath('.//table|.//pre|.//code|.//blockquote|.//q')
                or any(n.get(k, '1') != '1' for n in node.xpath('.//td|.//th') for k in ['rowspan', 'colspan'])):
            continue
        rows = node.xpath('./tr|./thead/tr|./tbody/tr|./tfoot/tr')
        if len(rows) < 2 or any(not len(r) or any(c.tag not in {'td', 'th'} for c in r) for r in rows):
            continue
        width = max(map(len, rows))
        if width < 2:
            continue
        images = node.xpath('.//img')
        if any(len(n) or (n.text or '').strip() for n in images):
            continue
        if any(c.xpath('.//img') and not c.text_content().strip() for r in rows for c in r):
            continue  # Галерея/неизвестная медиа-роль не является попыткой восстановления данных.
        clone = deepcopy(node)
        wrapped = wrap_explicit_header(clone, width)
        if wrapped is None:
            counts['unresolved_informative_blocks'] += 1
            continue
        for image in clone.xpath('.//img'):
            image.drop_tree()
        padded = 0
        for row in clone.xpath('./tr|./thead/tr|./tbody/tr|./tfoot/tr'):
            while len(row) < width:
                etree.SubElement(row, 'td'); padded += 1
        if table_grid(clone) is None:
            counts['unresolved_informative_blocks'] += 1
            continue
        clone.tail = node.tail
        node.getparent().replace(node, clone)
        counts['preserved_informative_text_tables'] += 1
        counts['padded_informative_table_cells'] += padded
        counts['wrapped_informative_header_rows'] += wrapped
        counts['unseen_informative_table_images'] += len(images)


def empty(node):
    if node.tag in {'script', 'style', 'noscript'}:
        return True
    return (isinstance(node.tag, str) and node.tag in {'br', 'div', 'p', 'span'}
            and safe(node) and not node.text_content().strip()
            and all(n.tag in {'br', 'div', 'p', 'span'} and safe(n) for n in node.iterdescendants()))


def terminal(node, main, *, punctuation=False):
    original = node
    while node is not None and node is not main:
        if (node.tail or '').strip() not in ({'', '.'} if punctuation and node is original else {''}):
            return False
        if any((n.tail or '').strip() or not empty(n) for n in node.itersiblings()):
            return False
        node = node.getparent()
    return node is main


def remove_tails(main, url, counts):
    for link in list(main.xpath('.//a[@href]')):
        if (not visible(link, main) or not safe(link) or len(link)
                or destination(link, url) is None):
            continue
        before, parent = link.getprevious(), link.getparent()
        label = ' '.join(link.text_content().split())
        if (label == 'RSS' and before is not None and before.tag == 'br'
                and safe(before) and not len(before) and not (before.text or '').strip()
                and re.fullmatch(r'Понравилась (?:статья|публикация)[,?!]?\s*(?:подпишись|подпишитесь|подписывайтесь) на',
                                 ' '.join((before.tail or '').split()), re.I)
                and terminal(link, main, punctuation=True)):
            before.tail = None; link.tail = None; link.drop_tree()
            counts['removed_flat_rss_tails'] += 1
            continue
        outside = ' '.join(''.join(parent.xpath('.//text()[not(ancestor::a)]')).split())
        if (parent is not main and simple_block(parent) and len(parent.xpath('.//a')) == 1
                and re.fullmatch(r'Вам так\s*же может быть интересно:', outside, re.I)
                and terminal(parent, main)):
            parent.drop_tree(); counts['removed_labeled_related_tails'] += 1
            continue
        marker = before.getprevious() if before is not None else None
        if (label == link.get('href') and terminal(link, main)
                and before is not None and before.tag == 'br' and safe(before)
                and not len(before) and not (before.text or '').strip() and not (before.tail or '').strip()
                and marker is not None and marker.tag in {'b', 'strong'} and safe(marker) and not len(marker)
                and re.fullmatch(r'P\.?\s*S\.?', (marker.text or '').strip(), re.I)
                and re.fullmatch(r'[^.!?\n]*(?:вопросы|мнения)[^.!?\n]*(?:обсудить|обсудим)[^.!?\n]*форуме:',
                                 ' '.join((marker.tail or '').split()), re.I)):
            marker.tail = None; marker.drop_tree(); before.drop_tree(); link.drop_tree()
            counts['removed_flat_forum_tails'] += 1


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    counts = dict.fromkeys(COUNTERS, 0)
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    bound = bind(tree, host)
    if bound is not None:
        main, method = bound['main'], bound['method']
    else:
        main, method = choose_main(tree, host)
        if main is None:
            main, method = choose_editorial_main(tree, host)
    if (main is None or method != metadata.get('extraction_method') or not safe(main)
            or any(n.tag in SKIP | {'pre', 'code', 'q'} or not safe(n) for n in main.iterancestors())):
        return before, metadata | counts | dict(clean_version=VERSION)
    replace_outputs(main, counts)
    recover_tables(main, counts)
    remove_tails(main, url, counts)
    changed = sum(counts[k] for k in ['recovered_stack_output_blocks', 'recovered_help_output_blocks',
                  'preserved_informative_text_tables', 'removed_flat_rss_tails', 'removed_flat_forum_tails',
                  'removed_labeled_related_tails'])
    counts['informative_blocks_review_required'] = changed
    if not changed:
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    expected = before.code_blocks - counts['recovered_stack_output_blocks'] - counts['recovered_help_output_blocks'] + counts['separated_informative_commands']
    if after.get('extraction_method') != method or clean.code_blocks != expected:
        return before, metadata | dict.fromkeys(COUNTERS, 0) | dict(unresolved_informative_blocks=1, clean_version=VERSION)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
