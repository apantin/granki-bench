"""Текстовые таблицы со списками и составной шапкой поверх неизменной v30."""
from urllib.parse import urlsplit

from lxml import html, etree

from .navigation import extract as previous
from .keyboard_chords import repair_markup
from ..html_structure import (SKIP, choose_main, choose_editorial_main, decode,
                              render, table_grid)

VERSION = 'clean-v31-text-tables-candidate'
INLINE = {'a', 'span', 'b', 'strong', 'em', 'i', 'u', 's', 'small', 'abbr', 'br'}
ALLOWED = INLINE | {'table', 'tr', 'thead', 'tbody', 'tfoot', 'caption', 'td', 'th', 'p', 'ul', 'li'}


def safe(node):
    if (not isinstance(node.tag, str) or node.get('cite')
            or 'author' in node.get('itemprop', '').split()
            or any(k.lower().startswith('on') for k in node.attrib)
            or any(c.endswith(('__author', '__source', '__credit'))
                   for c in node.get('class', '').split())):
        return False
    return True


def visible(table, main):
    for parent in table.iterancestors():
        if parent is main:
            return safe(parent)
        if parent.tag in SKIP | {'pre', 'code'} or not safe(parent):
            return False
    return False


def span(cell, name, maximum):
    value = cell.get(name, '1')
    if not value.isascii() or not value.isdecimal() or len(value) > 6:
        return None
    number = int(value)
    return number if 1 <= number <= maximum else None


def heading_row(row):
    if row.getparent().tag == 'thead':
        return True
    for cell in row:
        if cell.tag == 'th' or not cell.text_content().strip():
            continue
        if (len(cell) != 1 or cell[0].tag not in {'b', 'strong'}
                or (cell.text or '').strip() or (cell[0].tail or '').strip()
                or any(n.tag not in INLINE for n in cell[0].iterdescendants())):
            return False
    return True


def flat_cell(cell):
    # Отдельные маркеры пунктов сохраняются и внутри текстовой ячейки.
    value = ' '.join(render(cell).split())
    clone = html.Element(cell.tag)
    clone.text = value
    return clone


def normalize(table):
    """Новый DOM либо None; данные не повторяются ради снятия rowspan."""
    if (not safe(table) or table_grid(table) is not None
            or any(n.tag not in ALLOWED or not safe(n) for n in table.iterdescendants())
            or table.xpath('.//table|.//ul//ul')
            or any(n.get('start') or n.get('reversed') is not None or n.get('value')
                   for n in table.xpath('.//ul|.//li'))):
        return None
    rows = table.xpath('./tr|./thead/tr|./tbody/tr|./tfoot/tr')
    if (len(rows) < 2 or any(n.tag not in {'caption', 'tr', 'thead', 'tbody', 'tfoot'} for n in table)
            or any(n.tag != 'tr' for group in table if group.tag in {'thead', 'tbody', 'tfoot'} for n in group)):
        return None
    captions = table.xpath('./caption')
    if len(captions) > 1 or captions and table[0] is not captions[0]:
        return None
    cells = [list(row) for row in rows]
    if any(not row or any(n.tag not in {'td', 'th'} for n in row) for row in cells):
        return None
    expected = captions + [n for row in cells for n in row]
    if ''.join(table.text_content().split()) != ''.join(''.join(n.text_content().split()) for n in expected):
        return None
    # Нумерованные/вложенные списки сюда не попадают; прямые ul состоят из li.
    if any(not len(n) or (n.text or '').strip()
           or any(c.tag != 'li' or (c.tail or '').strip() for c in n) for n in table.xpath('.//ul')):
        return None
    if any(n.getparent().tag != 'ul' for n in table.xpath('.//li')):
        return None
    spans = any(n.get(k, '1') != '1' for row in cells for n in row for k in ['rowspan', 'colspan'])
    result = html.Element('table')
    for caption in captions:
        result.append(flat_cell(caption))
    header_references = 0
    if not spans:
        width = len(cells[0])
        if width < 2 or any(len(row) != width for row in cells):
            return None
        for row in cells:
            target = etree.SubElement(result, 'tr')
            target.extend(flat_cell(n) for n in row)
    else:
        if rows[0].getparent().tag == 'thead':
            header_count = sum(row.getparent() is rows[0].getparent() for row in rows)
        elif any(n.get('rowspan', '1') != '1' for n in cells[0]):
            heights = [span(n, 'rowspan', len(rows)) for n in cells[0]]
            if any(value is None for value in heights):
                return None
            header_count = max(heights)
        else:
            # Без явной высоты жирное оформление не определяет конец шапки.
            header_count = 0
            for row in cells:
                if not all(n.tag == 'th' for n in row):
                    break
                header_count += 1
        if not 0 < header_count < len(rows):
            return None
        if not all(heading_row(row) for row in rows[:header_count]):
            return None
        data = cells[header_count:]
        width = len(data[0])
        if (width < 2 or any(len(row) != width for row in data)
                or any(n.get(k, '1') != '1' for row in data for n in row for k in ['rowspan', 'colspan'])):
            return None
        grid = [[None] * width for _ in range(header_count)]
        for ri, row in enumerate(cells[:header_count]):
            col = 0
            for cell in row:
                while col < width and grid[ri][col] is not None:
                    col += 1
                height = span(cell, 'rowspan', header_count - ri)
                breadth = span(cell, 'colspan', width - col)
                if height is None or breadth is None:
                    return None
                for r in range(ri, ri + height):
                    for c in range(col, col + breadth):
                        if grid[r][c] is not None:
                            return None
                        grid[r][c] = cell
                col += breadth
        if any(n is None for row in grid for n in row):
            return None
        heading = etree.SubElement(result, 'tr')
        for col in range(width):
            path = []
            for ri in range(header_count):
                cell = grid[ri][col]
                if not any(cell is n for n in path):
                    path.append(cell)
            values = [flat_cell(n).text for n in path if n.text_content().strip()]
            etree.SubElement(heading, 'th').text = ' / '.join(values)
            header_references += sum(bool(n.text_content().strip()) for n in path)
        original_headers = sum(bool(n.text_content().strip()) for row in cells[:header_count] for n in row)
        header_references -= original_headers
        for row in data:
            target = etree.SubElement(result, 'tr')
            target.extend(flat_cell(n) for n in row)
    if table_grid(result) is None:
        return None
    return result, dict(grouped_header=spans, repeated_header_labels=header_references,
                        list_cells=sum(bool(n.xpath('.//ul')) for row in cells for n in row))


def extract(content: bytes | str, url: str = ''):
    before, metadata = previous(content, url)
    counts = dict(preserved_list_cell_tables=0, preserved_grouped_text_tables=0,
                  repeated_table_header_labels=0, unresolved_text_tables=0,
                  text_table_review_required=0)
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    main, method = choose_main(tree, host)
    if main is None:
        main, method = choose_editorial_main(tree, host)
    # Не подменяем специальные границы liveinternet/publication-body/fallback.
    if (main is None or metadata.get('extraction_method') != method
            or any(n.tag in SKIP | {'pre', 'code'} for n in main.iterancestors())):
        return before, metadata | counts | dict(clean_version=VERSION)
    changed = 0
    for table in list(main.xpath('.//table')):
        if (not visible(table, main) or table_grid(table) is not None
                or table.xpath('.//pre|.//code')):
            continue
        normalized = normalize(table)
        if normalized is None:
            counts['unresolved_text_tables'] += 1
            continue
        replacement, info = normalized
        replacement.tail = table.tail
        table.getparent().replace(table, replacement)
        counts['preserved_list_cell_tables'] += bool(info['list_cells'])
        counts['preserved_grouped_text_tables'] += info['grouped_header']
        counts['repeated_table_header_labels'] += info['repeated_header_labels']
        changed += 1
    counts['text_table_review_required'] = changed
    if not changed:
        return before, metadata | counts | dict(clean_version=VERSION)
    clean, after = previous(html.tostring(tree, encoding='unicode'), url)
    after.update({k: metadata[k] for k in ['author', 'author_method', 'title', 'date'] if k in metadata})
    after['recovered_keyboard_chord_markup'] = chords
    return clean, after | counts | dict(clean_version=VERSION)
