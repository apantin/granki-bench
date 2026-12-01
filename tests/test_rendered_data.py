"""Синтетика: диагностический вывод не программа, мобильная копия не новый текст."""
import unittest
from unittest.mock import patch

from bench.candidates.rendered_data import VERSION, extract, hook_output
from bench.candidates.mixed_blocks import extract as previous
from test_navigation_cleaning import page
import test_cc_clean_version as build_tests

SDT = ('SDT entry 2 (ExampleOpen) hooked A1234567 \\SystemRoot\\drivers\\example.sys!\n'
       '...\n...\n'
       'SDT entry 8 (ExampleClose) hooked B2345678 \\SystemRoot\\drivers\\example.sys!')
SHADOW = ('Shadow SDT: C3456789, limit 42\n'
          'sample_sdt[2] (ExampleRead) hooked, addr D4567890 \\SystemRoot\\drivers\\example.sys\n'
          '...\n'
          'sample_sdt[7] (ExampleWrite) hooked, addr E5678901 \\SystemRoot\\drivers\\example.sys')
JUMP = ('.text C:\\Example Files\\sample.exe[123] example.dll!ExampleOpen '
        'ABC1234 6 Bytes JMP F1234567 C:\\Example Files\\sample.dll')
TABLE = ('<div class="hidemobile-and-tablet"><h3>Варианты обработки</h3>'
         '<table class="desktop-table" style="width:100%;table-layout:fixed">'
         '<thead><tr><th>Локально</th><th>Удалённо</th></tr></thead><tbody>'
         '<tr><td>Быстрый режим</td><td>Полный режим</td></tr>'
         '<tr><td>Тихий режим</td><td></td></tr></tbody></table></div>')
MOBILE = ('<div class="showmobile-and-tablet"><strong class="bold">Локально:</strong>'
          '<ol class="list" data-sc="layout"><li>Быстрый режим</li><li>Тихий режим</li></ol>'
          '<strong class="bold">Удалённо:</strong><ol class="list"><li>Полный режим</li></ol></div>')


class RenderedDataTest(unittest.TestCase):
    url = 'https://selectel.ru/blog/example/'

    def source(self, body):
        return page('<p>Авторское объяснение до примера.</p>' + body +
                    '<p>Самостоятельный вывод после примера.</p>', 'selectel.ru', itemprop=True)

    def unchanged(self, body):
        source = self.source(body)
        self.assertEqual(extract(source, self.url)[0], previous(source, self.url)[0])

    def test_all_three_reports_preserve_addresses_functions_and_original_line_order(self):
        for value, records in [(SDT, 2), (SHADOW, 2), (JUMP, 1)]:
            with self.subTest(value=value):
                source = self.source('<pre class="prettyprint"><code>' + value + '</code></pre>Продолжение.')
                clean, meta = extract(source, self.url)
                for line in value.splitlines():
                    self.assertIn(line, clean.raw)
                self.assertNotIn('[КОД]', clean.raw)
                self.assertIn('Продолжение.', clean.raw)
                self.assertEqual(clean.code_blocks, 0)
                self.assertEqual(meta['recovered_hook_output_blocks'], 1)
                self.assertEqual(meta['preserved_hook_output_records'], records)

    def test_tabs_and_indentation_do_not_change_report_data(self):
        value = SDT.replace(' hooked ', '\t hooked   ')
        clean, meta = extract(self.source('<pre>' + value + '</pre>'), self.url)
        self.assertIn('A1234567', clean.raw)
        self.assertIn('B2345678', clean.raw)
        self.assertEqual(meta['preserved_hook_output_records'], 2)

    def test_command_program_literal_and_unknown_tail_are_not_unmasked(self):
        for value in [SDT + '\nrun_next();', 'print("' + SDT + '");',
                      '$ inspect\n' + SDT, SDT + '\nUnknown diagnostic condition',
                      '...\n' + SDT, SDT + '\n...', 'Shadow SDT: A1234567, limit 42',
                      SHADOW + '\n' + JUMP, SDT + '\n' + JUMP]:
            with self.subTest(value=value):
                self.assertIsNone(hook_output(value))
                self.unchanged('<pre>' + value + '</pre>')

    def test_typed_language_foreign_hidden_or_decorated_reports_are_not_reclassified(self):
        block = '<pre class="prettyprint"><code>' + SDT + '</code></pre>'
        for body in ['<blockquote>' + block + '</blockquote>', '<q>' + block + '</q>',
                     '<aside>' + block + '</aside>', '<div hidden>' + block + '</div>',
                     '<div aria-hidden="true">' + block + '</div>',
                     block.replace('prettyprint', 'language-python'),
                     block.replace('<code>', '<code class="language-javascript">'),
                     block.replace('<code>', '<code style="display:none">'),
                     block.replace('ExampleOpen', '<span class="string">ExampleOpen</span>')]:
            with self.subTest(body=body): self.unchanged(body)

    def test_code_table_wrapper_preserves_output_and_tail(self):
        body = '<table class="code"><tr><td><pre>' + SDT + '</pre></td></tr></table>Хвост оболочки.'
        clean, meta = extract(self.source(body), self.url)
        self.assertIn('ExampleClose', clean.raw)
        self.assertIn('Хвост оболочки.', clean.raw)
        self.assertEqual(meta['recovered_hook_output_blocks'], 1)

    def test_only_exact_adjacent_mobile_column_copy_is_removed(self):
        source = self.source(TABLE + MOBILE + 'Продолжение таблицы.')
        clean, meta = extract(source, self.url)
        self.assertIn('| Быстрый режим | Полный режим |', clean.raw)
        self.assertEqual(clean.raw.count('Быстрый режим'), 1)
        self.assertEqual(clean.raw.count('Тихий режим'), 1)
        self.assertEqual(clean.raw.count('Полный режим'), 1)
        self.assertIn('Варианты обработки', clean.raw)
        self.assertIn('Продолжение таблицы.', clean.raw)
        self.assertEqual(meta['removed_responsive_table_copies'], 1)
        self.assertEqual(meta['removed_responsive_table_items'], 3)

    def test_changed_value_header_order_or_extra_note_preserves_whole_mobile_block(self):
        for mobile in [MOBILE.replace('Тихий режим', 'Другой режим'),
                       MOBILE.replace('Локально:', 'В другом месте:'),
                       MOBILE.replace('<li>Быстрый режим</li><li>Тихий режим</li>', '<li>Тихий режим</li><li>Быстрый режим</li>'),
                       MOBILE.replace('<li>Полный режим</li>', '<li>Полный режим</li><li>Новый режим</li>'),
                       MOBILE.replace('</div>', '<p>Важное отдельное условие.</p></div>'),
                       MOBILE.replace('<strong', 'Важное условие.<strong', 1),
                       MOBILE.replace('<ol class="list"', '<ol start="4" class="list"', 1)]:
            with self.subTest(mobile=mobile): self.unchanged(TABLE + mobile)

    def test_fixed_table_and_cell_widths_do_not_change_equivalence(self):
        table = TABLE.replace('width:100%;table-layout:fixed', 'width:900px!important;')
        table = table.replace('<th>Локально', '<th style="width:500px;">Локально')
        table = table.replace('<th>Удалённо', '<th style="width:400px;">Удалённо')
        clean, meta = extract(self.source(table + MOBILE), self.url)
        self.assertEqual(clean.raw.count('Быстрый режим'), 1)
        self.assertEqual(meta['removed_responsive_table_copies'], 1)
        self.unchanged(table.replace('width:500px;', 'visibility:hidden!important;') + MOBILE)
        self.unchanged(table.replace('width:500px;', 'width:calc(100% - 5px);') + MOBILE)

    def test_nonadjacent_untyped_foreign_or_invisible_pair_is_not_removed(self):
        for body in [TABLE + '<p>Отдельное пояснение.</p>' + MOBILE,
                     TABLE + MOBILE.replace('showmobile-and-tablet', 'other-layout'),
                     '<blockquote>' + TABLE + MOBILE + '</blockquote>',
                     '<aside>' + TABLE + MOBILE + '</aside>',
                     '<div style="display:none">' + TABLE + MOBILE + '</div>',
                     TABLE.replace('width:100%;table-layout:fixed', 'display:none') + MOBILE,
                     TABLE + MOBILE.replace('<li>', '<li cite="https://example.org/source">', 1),
                     TABLE + MOBILE.replace('Тихий режим', '<img alt="Тихий режим" src="example.png">')]:
            with self.subTest(body=body): self.unchanged(body)

    def test_ordinary_repetition_programs_and_nonmatching_text_remain_unchanged(self):
        for body in ['<p>Обычный повтор.</p><p>Обычный повтор.</p>',
                     '<pre>int result = calculate();\nreturn result;</pre>',
                     TABLE, MOBILE, '<pre>Обычное собственное пояснение.</pre>']:
            with self.subTest(body=body): self.unchanged(body)

    def test_metadata_and_code_count_cover_both_repairs_together(self):
        source = self.source('<pre>' + SDT + '</pre><pre>return value;</pre>' + TABLE + MOBILE)
        old, before = previous(source, self.url)
        clean, after = extract(source, self.url)
        self.assertEqual(clean.code_blocks, old.code_blocks - 1)
        self.assertEqual(clean.raw.count('[КОД]'), 1)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(after.get(key), before.get(key))
        self.assertEqual(after['clean_version'], VERSION)
        self.assertEqual(after['removed_responsive_table_copies'], 1)

    def test_inconsistent_second_extraction_rolls_back_all_changes(self):
        source = self.source('<pre>' + SDT + '</pre>')
        clean, meta = previous(source, self.url)
        for after in [meta, meta | dict(extraction_method='different')]:
            with self.subTest(after=after), patch('bench.candidates.rendered_data.previous',
                                                side_effect=[(clean, meta), (clean, after)]):
                result, diagnostic = extract(source, self.url)
                self.assertEqual(result, clean)
                self.assertEqual(diagnostic['recovered_hook_output_blocks'], 0)
                self.assertEqual(diagnostic['rendered_data_review_required'], 1)

    def test_real_builder_selects_explicit_version_and_completeness_policy(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='selectel.ru', source=self.source('<pre>' + SDT + '</pre>' + TABLE + MOBILE),
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertIn('ExampleOpen', raw[0])
        self.assertEqual(raw[0].count('Быстрый режим'), 1)
        self.assertEqual(summary['clean_version'], VERSION)


if __name__ == '__main__': unittest.main()
