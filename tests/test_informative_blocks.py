"""Синтетические выходные данные, таблицы и похожие собственные роли."""
import unittest
from unittest.mock import patch

from bench.candidates.informative_blocks import VERSION, extract, help_output, stack_output
from bench.candidates.console_results import extract as previous
from test_navigation_cleaning import page
import test_cc_clean_version as build_tests

STACK = ('PID TID COMM FUNC\n12 14 worker sample\n'
         ' sample+0x01 [kernel]\n parent+0x20 [demo.so]\n [unknown]\n\n'
         '22 24 other sample\n sample+0x02 [kernel]\n second+0x30 [kernel]')
HELP = ('$ formatter --help-format\nSupported formats:\n'
        '- alpha: Plain sample format.\n- beta: Another sample format.')


class InformativeBlocksTest(unittest.TestCase):
    url = 'https://selectel.ru/blog/example/'

    def source(self, body):
        return page('<p>Собственное объяснение до примера.</p>' + body, 'selectel.ru', itemprop=True)

    def unchanged(self, body):
        source = self.source(body)
        self.assertEqual(extract(source, self.url)[0], previous(source, self.url)[0])

    def test_stack_records_frames_unknown_and_command_are_kept_in_their_roles(self):
        source = self.source('<pre>$ tracer sample\n' + STACK + '</pre>'
                             '<p>Собственный вывод.</p><pre>print(42)</pre>Внешний хвост.')
        clean, meta = extract(source, self.url)
        for value in ['sample+0x01', 'parent+0x20', 'second+0x30', '[unknown]',
                      '| 12 | 14 | worker | sample |', '| 22 | 24 | other | sample |',
                      'Собственный вывод.', 'Внешний хвост.']:
            self.assertIn(value, clean.raw)
        self.assertNotIn('tracer sample', clean.raw)
        self.assertNotIn('print(42)', clean.raw)
        self.assertEqual(clean.code_blocks, 2)
        self.assertEqual(meta['preserved_stack_records'], 2)
        self.assertEqual(meta['separated_informative_commands'], 1)

    def test_pure_stack_is_data_and_metadata_does_not_change(self):
        source = self.source('<pre>' + STACK + '</pre>')
        before, metadata = previous(source, self.url)
        clean, meta = extract(source, self.url)
        self.assertEqual(before.code_blocks, 1)
        self.assertEqual(clean.code_blocks, 0)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(meta.get(key), metadata.get(key))
        self.assertEqual(meta['clean_version'], VERSION)

    def test_help_preserves_all_formats_but_not_its_command(self):
        clean, meta = extract(self.source('<pre style="color: #fff; background-color: black;">' + HELP + '</pre>'), self.url)
        self.assertIn('| alpha | Plain sample format. |', clean.raw)
        self.assertIn('| beta | Another sample format. |', clean.raw)
        self.assertNotIn('formatter --help-format', clean.raw)
        self.assertEqual(clean.code_blocks, 1)
        self.assertEqual(meta['preserved_help_formats'], 2)
        self.assertEqual(meta['recovered_help_output_blocks'], 1)

    def test_whole_output_is_rejected_if_any_row_or_frame_is_unknown(self):
        for body in [STACK + '\nprint("mixed")', STACK + '\n99 1 empty sample',
                     STACK.replace('parent+0x20 [demo.so]', 'unknown prose'),
                     '"""\n' + STACK + '\n"""',
                     HELP + '\nunknown option', HELP.replace('- beta:', '- alpha:'),
                     HELP.replace('$ formatter --help-format', '$ echo dangerous | formatter --help-format')]:
            with self.subTest(body=body):
                self.unchanged('<pre>' + body + '</pre>')
        self.assertIsNone(stack_output('PID TID COMM FUNC\n12 14 worker sample'))
        self.assertIsNone(help_output('Supported formats:\n- alpha: A.\n- beta: B.'))

    def test_semantic_code_quotes_unknown_markup_and_hidden_style_stay_unchanged(self):
        bodies = ['<pre class="language-python">' + HELP + '</pre>',
                  '<pre cite="https://source.example/">' + HELP + '</pre>',
                  '<pre onclick="unsafe()">' + HELP + '</pre>',
                  '<pre><span>' + HELP + '</span></pre>']
        bodies += ['<pre style="' + style + '">' + HELP + '</pre>' for style in
                   ['display:none', 'color:transparent;background-color:black',
                    'color:black;background-color:#000', 'color:white;background-color:black;font-size:0',
                    'color:white;color:red;background-color:black']]
        bodies += [a + '<pre>' + STACK + '</pre>' + z for a, z in
                   [('<blockquote>', '</blockquote>'), ('<q>', '</q>'),
                    ('<aside>', '</aside>'), ('<table><tr><td>', '</td></tr></table>')]]
        for body in bodies:
            with self.subTest(body=body): self.unchanged(body)

    def test_ragged_table_preserves_text_positions_and_flags_unseen_images(self):
        source = self.source('<table><tr><td>First</td><td>Second</td><td>Third</td></tr>'
                             '<tr><td><img src="first.png" alt="Icon">Type A (.one)</td>'
                             '<td><img src="second.png" alt="Icon">Type B (.two)</td><td>Type C</td></tr>'
                             '<tr><td>Next A</td><td>Next B</td></tr></table><p>Свой итог.</p>')
        clean, meta = extract(source, self.url)
        for value in ['| Type A (.one) | Type B (.two) | Type C |', '| Next A | Next B |  |', 'Свой итог.']:
            self.assertIn(value, clean.raw)
        self.assertNotIn('Icon', clean.raw)
        self.assertEqual(meta['preserved_informative_text_tables'], 1)
        self.assertEqual(meta['padded_informative_table_cells'], 1)
        self.assertEqual(meta['unseen_informative_table_images'], 2)
        self.assertGreater(meta['informative_blocks_review_required'], 0)

    def test_comments_in_tables_do_not_raise_or_hide_program_roles(self):
        for body in [
            '<table><tr><td>A<!-- note --></td><td>B</td></tr>'
            '<tr><td>One</td><td>Two</td></tr></table>',
            '<table><!-- note --><tr><td class="code">print(42)</td>'
            '<td class="gutter">1</td></tr><tr><td>other()</td><td>2</td></tr></table>',
        ]:
            with self.subTest(body=body): self.unchanged(body)

    def test_explicit_header_cells_outside_a_row_are_wrapped_without_inventing_data(self):
        source = self.source('<table><th>Name</th><th>First</th><th>Second</th>'
                             '<tr><td>Sample</td><td>001</td><td>2.50</td></tr>'
                             '<tr><td>Other</td><td>3</td></tr></table>Хвост таблицы.')
        clean, meta = extract(source, self.url)
        self.assertIn('| Name | First | Second |', clean.raw)
        self.assertIn('| Sample | 001 | 2.50 |', clean.raw)
        self.assertIn('| Other | 3 |  |', clean.raw)
        self.assertIn('Хвост таблицы.', clean.raw)
        self.assertEqual(meta['wrapped_informative_header_rows'], 1)
        self.assertEqual(meta['padded_informative_table_cells'], 1)
        for table in ['<table>Существенный текст вне ячеек.<th>A</th><th>B</th>'
                      '<tr><td>One</td><td>Two</td></tr></table>',
                      '<table><th>A</th><th>B</th><tr><td>One</td><td>Two</td></tr>'
                      '<th>Смешанный заголовок после строки</th></table>']:
            with self.subTest(table=table): self.unchanged(table)

    def test_table_code_image_only_cells_and_foreign_context_are_not_guessed(self):
        for body in ['<table><tr><td>A</td><td>B</td></tr><tr><td><img src="one.png"></td><td>Text</td></tr></table>',
                     '<table><tr><td>A</td><td>B</td></tr><tr><td><pre>print(42)</pre></td></tr></table>',
                     '<blockquote><table><tr><td>A</td><td>B</td></tr><tr><td>C</td></tr></table></blockquote>']:
            with self.subTest(body=body):
                self.unchanged(body)
                self.assertEqual(extract(self.source(body), self.url)[1]['unresolved_informative_blocks'], 0)

    def test_css_typed_program_table_never_becomes_plain_data(self):
        for table_class, cell_class, inner in [('code', '', 'print(42)'),
                ('', 'gutter', 'print(42)'), ('', '', '<span class="language-python">print(42)</span>'),
                ('highlighttable', '', 'print(42)')]:
            body = ('<table class="' + table_class + '"><tr><td>Line</td><td>Program</td></tr>'
                    '<tr><td class="' + cell_class + '">1</td><td>' + inner + '</td></tr>'
                    '<tr><td>2</td></tr></table>')
            with self.subTest(table_class=table_class, cell_class=cell_class, inner=inner):
                source = self.source(body)
                clean, meta = extract(source, self.url)
                self.assertEqual(clean, previous(source, self.url)[0])
                self.assertNotIn('print(42)', clean.raw)
                self.assertEqual(meta['preserved_informative_text_tables'], 0)

    def test_rss_tail_after_br_keeps_the_article_and_empty_clear_container(self):
        source = self.source('<p>Важное условие перед подпиской.</p><br>'
                             'Понравилась публикация! Подпишитесь на <a href="https://example.test/feed.xml">RSS</a>.'
                             '<div></div>')
        clean, meta = extract(source, self.url)
        self.assertIn('Важное условие перед подпиской.', clean.raw)
        self.assertNotIn('RSS', clean.raw)
        self.assertEqual(meta['removed_flat_rss_tails'], 1)

    def test_related_labeled_block_is_removed_but_a_substantive_link_is_kept(self):
        source = self.source('<p>Проверим <a href="https://other.example/reference">моё обоснование</a> и важное условие.</p>'
                             '<div>Вам также может быть интересно: <a href="/other">Другой пример</a></div>')
        clean, meta = extract(source, self.url)
        self.assertIn('моё обоснование', clean.raw)
        self.assertIn('важное условие.', clean.raw)
        self.assertNotIn('Другой пример', clean.raw)
        self.assertEqual(meta['removed_labeled_related_tails'], 1)
        self.unchanged('<a href="https://other.example/reference">Самостоятельный внешний источник</a><p>Свой разбор.</p>')

    def test_forum_postscript_removes_only_the_marker_and_link_not_shared_parent(self):
        source = self.source('<div><p>Вся содержательная инструкция остаётся.</p><pre>print(42)</pre>'
                             '<br>Законченный собственный вывод.<br><b>P.S.</b>'
                             ' Ваши мнения можно обсудить на форуме:<br>\n'
                             '<a href="https://forum.example/discussion">https://forum.example/discussion</a></div>')
        clean, meta = extract(source, self.url)
        self.assertIn('Вся содержательная инструкция остаётся.', clean.raw)
        self.assertIn('Законченный собственный вывод.', clean.raw)
        self.assertEqual(clean.code_blocks, 1)
        self.assertNotIn('форуме', clean.raw)
        self.assertEqual(meta['removed_flat_forum_tails'], 1)

    def test_footer_lookalikes_inside_quotes_mixed_prose_or_before_continuation_are_kept(self):
        tail = '<div>Вам также может быть интересно: <a href="/other">Другой пример</a></div>'
        for body in [tail + '<p>Своё существенное продолжение.</p>', '<blockquote>' + tail + '</blockquote>', '<q>' + tail + '</q>',
                     tail.replace('</div>', ' Собственное существенное условие.</div>'),
                     '<p>Понравилась статья, подпишись на <a href="/feed">RSS</a>, объясняет автор примера.</p>']:
            with self.subTest(body=body): self.unchanged(body)

    def test_whole_transformation_rolls_back_on_changed_method_or_code_count(self):
        source = self.source('<pre>' + STACK + '</pre>')
        clean, meta = previous(source, self.url)
        for after in [meta, meta | dict(extraction_method='different')]:
            with self.subTest(after=after), patch('bench.candidates.informative_blocks.previous',
                                                side_effect=[(clean, meta), (clean, after)]):
                result, diagnostic = extract(source, self.url)
                self.assertEqual(result, clean)
                self.assertEqual(diagnostic['unresolved_informative_blocks'], 1)
                self.assertEqual(diagnostic['preserved_stack_records'], 0)

    def test_old_output_prose_and_histograms_remain_unchanged(self):
        for body in ['<p>Своя обычная проза и «название».</p>', '<pre>print(42)</pre>',
                     '<pre>usecs : count distribution\n0 -> 3 : 17 |****|</pre>']:
            with self.subTest(body=body): self.unchanged(body)

    def test_real_builder_dispatches_and_keeps_diagnostics(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='selectel.ru', source=self.source('<pre>' + STACK + '</pre>'),
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertIn('parent+0x20', raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['preserved_stack_records'], 2)
        self.assertEqual(summary['clean_version'], VERSION)


if __name__ == '__main__': unittest.main()
