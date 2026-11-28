import unittest

from bench.candidates.blogspot_uniform import extract as previous
from bench.candidates.code_boundaries import VERSION, extract


URL = 'https://habr.com/example-mixed-code/'


def page(body):
    return ('<html><head><title>Разбор настройки</title></head><body>'
            '<h1>Разбор настройки</h1><div id="post-content-body" '
            'class="post__text post__text-html post__text_v1">' + body + '</div></body></html>')


class CodeBoundariesTest(unittest.TestCase):
    def test_command_and_separate_prose_survive_in_their_original_order(self):
        source = page('<p>Начало.</p><br><code>client&gt; SET mode = 1;<br><br>'
                      'Затем перенесите файл на другой узел.</code><br><p>Конец.</p>')
        old, _ = previous(source, URL)
        self.assertNotIn('Затем перенесите', old.raw)
        clean, meta = extract(source, URL)
        self.assertIn('[КОД]\n\nЗатем перенесите файл на другой узел.', clean.raw)
        self.assertLess(clean.raw.index('Начало.'), clean.raw.index('[КОД]'))
        self.assertLess(clean.raw.index('другой узел.'), clean.raw.index('Конец.'))
        self.assertEqual(clean.code_blocks, 1)
        self.assertEqual(meta['code_prose_review_required'], 1)

    def test_instructions_before_between_and_after_commands_preserve_all_segments(self):
        source = page('<br><code>Сначала сохраните данные:<br><br>client&gt; SAVE;<br><br>'
                      'Важно: каждый файл проверяется отдельно.<br><br>client&gt; CHECK;'
                      '<br><br>Теперь можно продолжить работу.</code><br>')
        clean, meta = extract(source, URL)
        self.assertEqual(clean.raw.count('[КОД]'), 2)
        self.assertEqual(clean.code_blocks, 2)
        self.assertEqual(meta['recovered_code_prose_groups'], 3)
        self.assertIn('Сначала сохраните данные:', clean.raw)
        self.assertIn('Важно: каждый файл проверяется отдельно.', clean.raw)
        self.assertIn('Теперь можно продолжить работу.', clean.raw)

    def test_typed_code_comments_literals_and_inline_code_keep_previous_bytes(self):
        values = [
            '<br><code class="language-sql">x = 1;<br><br>Обычная фраза.</code><br>',
            '<br><code data-language="sql">x = 1;<br><br>Обычная фраза.</code><br>',
            '<br><code>x = 1;<br><br>// Русский комментарий.</code><br>',
            '<br><code>x = 1;<br><br>"Русская строка."</code><br>',
            '<br><code>x = 1;<br><br><span class="comment">Русская строка.</span></code><br>',
            '<p>Встроенный <code>x = 1;<br><br>Обычная фраза.</code> пример.</p>',
            '<br><code>Первое предложение.<br><br>Второе предложение.</code><br>',
        ]
        for body in values:
            with self.subTest(body=body):
                old, _ = previous(page(body), URL)
                clean, meta = extract(page(body), URL)
                self.assertEqual(clean, old)
                self.assertEqual(meta['recovered_code_prose_groups'], 0)

    def test_blank_lines_within_code_do_not_create_extra_placeholders(self):
        source = page('<br><code>x = 1;<br><br>y = 2;<br><br>'
                      'Затем проверьте результат.</code><br>')
        clean, _ = extract(source, URL)
        self.assertEqual(clean.raw.count('[КОД]'), 1)
        self.assertEqual(clean.code_blocks, 1)
        self.assertIn('Затем проверьте результат.', clean.raw)

    def test_single_cell_code_layout_gets_a_placeholder_and_correct_count(self):
        source = page('<p>Перед примером.</p><table border="1"><tbody><tr><td>'
                      '<pre>int main() { return 0; }</pre><br></td></tr></tbody></table>'
                      '<p>После примера.</p>')
        old, _ = previous(source, URL)
        self.assertNotIn('[КОД]', old.raw)
        clean, meta = extract(source, URL)
        self.assertIn('Перед примером.\n\n[КОД]\n\nПосле примера.', clean.raw)
        self.assertEqual(clean.code_blocks, 1)
        self.assertEqual(meta['recovered_single_cell_code_tables'], 1)

    def test_multiple_code_blocks_and_keyboard_chords_are_not_lost(self):
        source = page('<p>Нажмите <Alt + Tab>.</p><table><tr><td><pre>one()</pre>'
                      '<br><pre>two()</pre></td></tr></table>')
        clean, meta = extract(source, URL)
        self.assertIn('<Alt + Tab>', clean.raw)
        self.assertEqual(clean.raw.count('[КОД]'), 2)
        self.assertEqual(clean.code_blocks, 2)
        self.assertEqual(meta['recovered_keyboard_chord_markup'], 1)

    def test_data_prose_captions_nested_tables_and_attributions_are_not_code_layouts(self):
        values = [
            '<table><tr><td>Не теряйте условие.<pre>run()</pre></td></tr></table>',
            '<table><tr><td>Название</td><td><pre>run()</pre></td></tr></table>',
            '<table><caption>Условие</caption><tr><td><pre>run()</pre></td></tr></table>',
            '<table><tr><td rowspan="2"><pre>run()</pre></td></tr></table>',
            '<table><tr><td><table><tr><td><pre>run()</pre></td></tr></table></td></tr></table>',
            '<table cite="https://example.org/source"><tr><td><pre>run()</pre></td></tr></table>',
        ]
        for body in values:
            with self.subTest(body=body):
                old, _ = previous(page(body), URL)
                clean, meta = extract(page(body), URL)
                self.assertEqual(clean, old)
                self.assertEqual(meta['recovered_single_cell_code_tables'], 0)

    def test_quoted_or_non_primary_blocks_do_not_promote_foreign_prose(self):
        source = page('<blockquote cite="https://example.org/source"><br><code>x = 1;'
                      '<br><br>Чужое предложение.</code><br><table><tr><td><pre>run()</pre>'
                      '</td></tr></table></blockquote><p>Собственный вывод.</p>')
        clean, meta = extract(source, URL)
        self.assertNotIn('Чужое предложение.', clean.raw)
        self.assertEqual(meta['recovered_code_prose_groups'], 0)
        self.assertEqual(meta['recovered_single_cell_code_tables'], 0)

    def test_no_change_retains_all_previous_bytes_and_diagnostics(self):
        source = page('<p>Обычная проза.</p><pre>run()</pre>')
        old, oldmeta = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertEqual(clean, old)
        extra = {'clean_version', 'recovered_code_prose_groups', 'code_prose_review_required',
                 'recovered_single_cell_code_tables'}
        self.assertEqual({k: v for k, v in meta.items() if k not in extra},
                         {k: v for k, v in oldmeta.items() if k != 'clean_version'})
        self.assertEqual(meta['clean_version'], VERSION)


class CodeBoundariesBuildTest(unittest.TestCase):
    def test_real_builder_dispatches_v24_with_completeness_policy(self):
        from test_cc_clean_version import CleanVersionBuildTest
        source = page('<p>Сначала проверим обе конструкции и сохраним объяснение.</p>'
                      '<br><code>x = 1;<br><br>Затем проверьте результат.</code><br>'
                      '<table><tr><td><pre>run()</pre></td></tr></table>')
        selected, summary, raw, _, _ = CleanVersionBuildTest().run_build(
            VERSION, host='habr.com', source=source,
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertIn('Затем проверьте результат.', raw[0])
        self.assertEqual(raw[0].count('[КОД]'), 2)
        self.assertEqual(summary['clean_version'], VERSION)
        self.assertEqual(selected[0]['extraction_metadata']['code_prose_review_required'], 1)

    def test_new_version_keeps_blogspot_binding_guard(self):
        from test_blogspot_post import page as blog_page
        from test_cc_clean_version import CleanVersionBuildTest
        selected, summary, _, _, _ = CleanVersionBuildTest().run_build(
            VERSION, host='example.blogspot.com',
            source=blog_page(title='<h3>Неопределённая шапка</h3>'))
        self.assertEqual(selected, [])
        self.assertEqual(summary['blogspot_unbound_primary_post'], 1)


if __name__ == '__main__':
    unittest.main()
