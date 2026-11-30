"""Структурные контрпримеры; никаких материалов рабочего корпуса."""
import unittest
from lxml import html

from bench.candidates.text_tables import VERSION, extract, normalize
from bench.candidates.navigation import extract as previous
from bench.html_structure import table_grid
import test_cc_clean_version as build_tests


def page(body):
    return ('<html><head><meta name="author" content="Анна Примерова"></head><body>'
            '<article id="ArticleItem"><h1>Учебный разбор</h1><div class="text">'
            '<p>Вводное собственное условие.</p>' + body + '<p>Собственное заключение.</p>'
            '</div></article></body></html>')


def lists():
    return ('<table><tr><th>Первый вариант</th><th>Второй вариант</th></tr><tr>'
            '<td><p>Условие первой ячейки.</p><ul><li>Один <b>пункт</b>.</li><li>Другой пункт.</li></ul></td>'
            '<td><ul><li>Отдельное пояснение.</li></ul></td></tr></table>')


def grouped(tag='th'):
    return ('<table><tr><'+tag+' rowspan="2"></'+tag+'><'+tag+' colspan="2">'
            '<b>Общая группа</b></'+tag+'></tr><tr><'+tag+'><b>План А</b></'+tag+'>'
            '<'+tag+'><b>План Б</b></'+tag+'></tr><tr><td>Объём</td><td><ul><li>7 единиц</li>'
            '</ul></td><td><ul><li>11 единиц</li></ul></td></tr></table>')


class TextTablesTest(unittest.TestCase):
    url = 'https://kontur.ru/articles/example'

    def check_unchanged(self, body):
        source = page(body)
        before, _ = previous(source, self.url)
        after, _ = extract(source, self.url)
        self.assertEqual(after, before)

    def test_lists_preserve_each_cell_and_own_tail_without_changing_previous(self):
        source = page(lists() + 'Собственный хвост таблицы.')
        before, old = previous(source, self.url)
        clean, meta = extract(source, self.url)
        self.assertNotIn('Условие первой ячейки.', before.raw)
        self.assertIn('| Условие первой ячейки. - Один пункт. - Другой пункт. | - Отдельное пояснение. |', clean.raw)
        for value in ['Вводное собственное условие.', 'Собственный хвост таблицы.', 'Собственное заключение.']:
            self.assertEqual(clean.raw.count(value), 1)
        self.assertEqual(meta['preserved_list_cell_tables'], 1)
        self.assertEqual(meta['text_table_review_required'], 1)
        self.assertEqual(meta['unresolved_data_tables'], 0)
        self.assertEqual(meta['clean_version'], VERSION)
        for key in ['author', 'author_method', 'title', 'date']:
            self.assertEqual(meta.get(key), old.get(key))

    def test_native_th_or_wholly_bold_td_header_keeps_group_and_child_relations(self):
        for tag in ['th', 'td']:
            with self.subTest(tag=tag):
                clean, meta = extract(page(grouped(tag)), self.url)
                self.assertIn('|  | Общая группа / План А | Общая группа / План Б |', clean.raw)
                self.assertIn('| Объём | - 7 единиц | - 11 единиц |', clean.raw)
                self.assertEqual(meta['preserved_grouped_text_tables'], 1)
                self.assertEqual(meta['repeated_table_header_labels'], 1)
                self.assertEqual(clean.raw.count('7 единиц'), 1)
                self.assertEqual(clean.raw.count('11 единиц'), 1)

    def test_thead_is_a_native_header_role_without_inferring_bold_text(self):
        source = grouped('td').replace('<table>', '<table><thead>').replace('<tr><td>Объём', '</thead><tbody><tr><td>Объём').replace('</table>', '</tbody></table>')
        source = source.replace('<b>', '').replace('</b>', '')
        clean, _ = extract(page(source), self.url)
        self.assertIn('Общая группа / План А', clean.raw)

    def test_nonempty_rowspan_header_is_not_repeated_down_its_own_path(self):
        source = grouped().replace('rowspan="2"></th>', 'rowspan="2">Условие</th>')
        clean, _ = extract(page(source), self.url)
        self.assertIn('| Условие | Общая группа / План А', clean.raw)
        self.assertEqual(clean.raw.count('Условие'), 1)

    def test_bold_data_row_is_not_absorbed_into_header(self):
        source = grouped('td').replace('<tr><td>Объём',
            '<tr><td><b>Показатель</b></td><td><b>7</b></td><td><b>11</b></td></tr><tr><td>Объём')
        clean, _ = extract(page(source), self.url)
        self.assertIn('| Показатель | 7 | 11 |', clean.raw)
        self.assertIn('|  | Общая группа / План А | Общая группа / План Б |', clean.raw)

    def test_code_table_is_left_to_existing_code_handlers(self):
        source = page('<table class="code"><tr><td><pre>call()</pre></td></tr></table>')
        before, _ = previous(source, self.url)
        clean, meta = extract(source, self.url)
        self.assertEqual(clean, before)
        self.assertEqual(clean.code_blocks, 1)
        self.assertEqual(meta['unresolved_text_tables'], 0)

    def test_original_dom_and_supported_rectangular_tables_stay_unchanged(self):
        node = html.fromstring(lists())
        before = html.tostring(node)
        result, _ = normalize(node)
        self.assertIsNotNone(table_grid(result))
        self.assertEqual(html.tostring(node), before)
        ordinary = lists().replace('<ul>', '<p>').replace('</ul>', '</p>').replace('<li>', '').replace('</li>', '')
        self.check_unchanged(ordinary)

    def test_nested_ordered_and_custom_numbered_lists_are_not_flattened(self):
        for source in [lists().replace('<ul>', '<ol>').replace('</ul>', '</ol>'),
                       lists().replace('Один <b>пункт</b>.', 'Один<ul><li>Вложенный пункт.</li></ul>'),
                       lists().replace('<li>', '<li value="5">', 1),
                       lists().replace('<ul>', '<ul reversed>', 1)]:
            with self.subTest(source=source):
                self.check_unchanged(source)

    def test_body_spans_invalid_headers_and_holes_are_not_guessed(self):
        variants = [grouped().replace('<td>Объём', '<td rowspan="2">Объём'),
                    grouped().replace('colspan="2"', 'colspan="3"'),
                    grouped().replace('colspan="2"', 'colspan="0"'),
                    grouped().replace('rowspan="2"', 'rowspan="3"'),
                    grouped().replace('<th><b>План Б</b></th>', ''),
                    grouped().replace('<th><b>План Б</b></th>', '<th rowspan="2">План Б</th>'),
                    grouped('td').replace('<b>', '').replace('</b>', ''),
                    grouped().replace('colspan="2"', 'colspan="99999999999999999999999999999"')]
        for source in variants:
            with self.subTest(source=source):
                self.assertIsNone(normalize(html.fromstring(source)))
                self.check_unchanged(source)

    def test_cells_with_opaque_roles_media_or_code_are_not_restored(self):
        for contents in ['<img src="example.png">', '<pre>call()</pre>', '<code>call()</code>',
                         '<blockquote>Чужой текст.</blockquote>', '<table><tr><td>Вложено.</td></tr></table>',
                         '<script>call()</script>', '<span itemprop="author">Иное имя</span>']:
            source = lists().replace('Условие первой ячейки.', contents)
            with self.subTest(contents=contents):
                self.assertIsNone(normalize(html.fromstring(source)))

    def test_foreign_attribution_active_markup_and_opaque_ancestors_keep_previous(self):
        for source in [lists().replace('<table>', '<table cite="https://example.test/source">'),
                       lists().replace('<td>', '<td class="quote__author">', 1),
                       lists().replace('<td>', '<td onclick="run()">', 1),
                       '<blockquote>' + lists() + '</blockquote>',
                       '<figure>' + lists() + '</figure>',
                       '<div cite="https://example.test/source">' + lists() + '</div>']:
            with self.subTest(source=source):
                self.check_unchanged(source)

    def test_caption_text_pipes_and_slashes_are_not_lost_or_double_escaped(self):
        source = lists().replace('<table>', '<table><caption>Подпись данных</caption>').replace('Условие первой ячейки.', r'Значение A|B и C\D.')
        clean, _ = extract(page(source), self.url)
        self.assertEqual(clean.raw.count('Подпись данных'), 1)
        self.assertIn(r'Значение A\|B и C\\D.', clean.raw)

    def test_stray_intercell_or_interrow_text_is_not_silently_discarded(self):
        for source in [lists().replace('</td>', '</td>Своя проза между ячейками.', 1),
                       lists().replace('</tr>', '</tr>Своя проза между строками.', 1)]:
            with self.subTest(source=source):
                self.assertIsNone(normalize(html.fromstring(source)))

    def test_keyboard_markup_code_count_and_earlier_ui_rule_survive(self):
        toc = ('<ul><li><a href="#one">Первый раздел</a></li><li><a href="#two">Второй раздел</a></li></ul>'
               '<h2 id="one">Первый раздел</h2><h2 id="two">Второй раздел</h2>')
        source = page('<p>Нажмите <Alt + Tab>.</p><pre>call()</pre>' + lists() + toc)
        before, _ = previous(source, self.url)
        clean, meta = extract(source, self.url)
        self.assertEqual(clean.code_blocks, before.code_blocks)
        self.assertIn('<Alt + Tab>', clean.raw)
        self.assertEqual(meta['recovered_keyboard_chord_markup'], 1)
        self.assertEqual(meta['removed_internal_toc_lists'], 1)
        self.assertEqual(clean.raw.count('Первый раздел'), 1)

    def test_real_builder_dispatches_v31_with_completeness_guard(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='kontur.ru', source=page(grouped()),
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertIn('Общая группа / План А', raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['preserved_grouped_text_tables'], 1)
        self.assertEqual(summary['clean_version'], VERSION)


if __name__ == '__main__':
    unittest.main()
