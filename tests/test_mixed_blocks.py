"""Синтетические смешанные блоки; программа не превращается в обычный текст."""
import unittest
from unittest.mock import patch

from bench.candidates.mixed_blocks import VERSION, extract
from bench.candidates.informative_blocks import extract as previous
from test_navigation_cleaning import page
import test_cc_clean_version as build_tests

PROGRAM = 'long *items[9];\nunsigned char bytes = sizeof(items);'
RESULTS = '32-bit system: sizeof(items) = 36\n64-bit system: sizeof(items) = 72'
MATH = ('- Рассчитаем направления от центральной точки:\n'
        'A = Q1 - Q0;\nB = Q2 - Q0;\n'
        '- Найдем среднее двух направлений для оценки:\nC = (A + B) / 2;')


class MixedBlocksTest(unittest.TestCase):
    url = 'https://selectel.ru/blog/example/'

    def source(self, body):
        return page('<p>Собственное объяснение до блока.</p>' + body +
                    '<p>Содержательный вывод после блока.</p>', 'selectel.ru', itemprop=True)

    def unchanged(self, body):
        source = self.source(body)
        self.assertEqual(extract(source, self.url)[0], previous(source, self.url)[0])

    def test_program_is_masked_but_both_architecture_results_are_preserved(self):
        source = self.source('<pre>' + PROGRAM + '\n' + RESULTS + '</pre>Внешний хвост.')
        clean, meta = extract(source, self.url)
        self.assertNotIn('unsigned char bytes', clean.raw)
        self.assertIn('| 32-bit system | sizeof(items) | 36 |', clean.raw)
        self.assertIn('| 64-bit system | sizeof(items) | 72 |', clean.raw)
        self.assertIn('Внешний хвост.', clean.raw)
        self.assertEqual(clean.code_blocks, 1)
        self.assertEqual(meta['preserved_comparison_results'], 2)

    def test_single_cell_code_table_is_unwrapped_without_losing_its_tail(self):
        body = '<table class="code"><tr><td><pre>' + PROGRAM + '\n' + RESULTS + '</pre></td></tr></table>Хвост оболочки.'
        clean, meta = extract(self.source(body), self.url)
        self.assertIn('| 64-bit system | sizeof(items) | 72 |', clean.raw)
        self.assertIn('Хвост оболочки.', clean.raw)
        self.assertEqual(meta['unwrapped_mixed_code_tables'], 1)
        self.assertEqual(clean.code_blocks, 1)

    def test_italic_explanatory_math_preserves_all_steps_and_formulas(self):
        source = self.source('<pre><i>' + MATH + '</i></pre>')
        clean, meta = extract(source, self.url)
        for value in ['Рассчитаем направления', 'A = Q1 − Q0;', 'C = (A + B) / 2;', 'Содержательный вывод']:
            self.assertIn(value, clean.raw)
        self.assertIn('A = Q1 − Q0;', clean.norm)
        self.assertNotIn('A = Q1 — Q0;', clean.norm)
        self.assertEqual(clean.code_blocks, 0)
        self.assertEqual(meta['preserved_explanatory_math_blocks'], 1)

    def test_legacy_keyword_spans_keep_results_but_string_and_comment_roles_do_not(self):
        program = '<span class="KEYWORD">long</span> *items[9];\n<span class="KEYWORD">unsigned</span> char bytes = sizeof(items);'
        block = '<pre>' + program + '\n' + RESULTS + '</pre>'
        source = self.source('<table class="code" width="95%"><tr><td>' + block + '</td></tr></table>')
        clean, meta = extract(source, self.url)
        self.assertIn('| 64-bit system | sizeof(items) | 72 |', clean.raw)
        self.assertNotIn('unsigned char bytes', clean.raw)
        self.assertEqual(clean.code_blocks, 1)
        self.assertEqual(meta['unwrapped_mixed_code_tables'], 1)
        for role in ['STRING', 'COMMENT', 'language-python', 'unknown']:
            with self.subTest(role=role):
                self.unchanged('<pre>' + PROGRAM + '\n<span class="' + role + '">' + RESULTS + '</span></pre>')
        self.unchanged(block.replace('class="KEYWORD"', 'style="display:none"'))

    def test_partial_or_mixed_output_does_not_authorize_program_unmasking(self):
        for value in [PROGRAM + '\n' + RESULTS.splitlines()[0],
                      PROGRAM + '\n' + RESULTS + '\nexecute_next();',
                      PROGRAM + '\n' + RESULTS.replace('64-bit', '32-bit'),
                      'const char *s = "\n' + RESULTS + '\n";',
                      '/*\n' + PROGRAM + '\n' + RESULTS + '\n*/']:
            with self.subTest(value=value): self.unchanged('<pre>' + value + '</pre>')

    def test_math_with_calls_or_unknown_syntax_is_not_guessed(self):
        for body in [MATH.replace('Q1 - Q0', 'calculate(Q1)'), MATH + '\nreturn C;',
                     MATH.replace('- Найдем', '/* Найдем'), MATH.replace('C =', 'if (C) C ='),
                     MATH.replace('Q1 - Q0', 'Q1 /* Q0 */'),
                     MATH.replace('Q1 - Q0', 'Q1++'), MATH.replace('Q1 - Q0', ' ')]:
            with self.subTest(body=body): self.unchanged('<pre>' + body + '</pre>')

    def test_foreign_hidden_or_language_typed_blocks_remain_in_previous_roles(self):
        block = '<pre>' + PROGRAM + '\n' + RESULTS + '</pre>'
        for body in ['<blockquote>' + block + '</blockquote>', '<q>' + block + '</q>',
                     '<aside>' + block + '</aside>', block.replace('<pre>', '<pre class="language-cpp">'),
                     '<div class="language-cpp">' + block + '</div>',
                     '<div class="highlight">' + block + '</div>',
                     block.replace('<pre>', '<pre style="display:none">'),
                     '<div style="display:none">' + block + '</div>',
                     '<table><tr><td>' + block + '</td></tr></table>',
                     '<table class="code"><tr><td>' + block + '</td><td>Существенное условие.</td></tr></table>']:
            with self.subTest(body=body): self.unchanged(body)

    def test_incomplete_comparison_is_reported_without_changing_the_previous_text(self):
        source = self.source('<pre>' + PROGRAM + '\n' + RESULTS.splitlines()[0] + '</pre>')
        clean, meta = extract(source, self.url)
        self.assertEqual(clean, previous(source, self.url)[0])
        self.assertEqual(meta['unresolved_mixed_blocks'], 1)
        self.assertEqual(meta['mixed_blocks_review_required'], 1)

    def test_ordinary_programs_and_prose_keep_the_previous_bytes(self):
        for body in ['<pre>int result = calculate();\nreturn result;</pre>',
                     '<p>Сравним результаты двух испытаний: 12 и 18.</p>',
                     '<pre>#define SAMPLE(x) ((x) + 1)</pre>']:
            with self.subTest(body=body): self.unchanged(body)

    def test_old_metadata_and_program_count_are_preserved(self):
        source = self.source('<pre>' + PROGRAM + '\n' + RESULTS + '</pre>')
        old, before = previous(source, self.url)
        clean, after = extract(source, self.url)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(after.get(key), before.get(key))
        self.assertEqual(old.code_blocks, clean.code_blocks)
        self.assertEqual(after['clean_version'], VERSION)

    def test_inconsistent_method_or_code_count_rolls_back_the_whole_transformation(self):
        source = self.source('<pre><i>' + MATH + '</i></pre>')
        clean, meta = previous(source, self.url)
        for after in [meta, meta | dict(extraction_method='different')]:
            with self.subTest(after=after), patch('bench.candidates.mixed_blocks.previous',
                                                side_effect=[(clean, meta), (clean, after)]):
                result, diagnostic = extract(source, self.url)
                self.assertEqual(result, clean)
                self.assertEqual(diagnostic['unresolved_mixed_blocks'], 1)
                self.assertEqual(diagnostic['preserved_explanatory_math_blocks'], 0)

    def test_real_builder_dispatches_the_new_version_with_completeness_guard(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='selectel.ru', source=self.source('<pre>' + PROGRAM + '\n' + RESULTS + '</pre>'),
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertIn('| 64-bit system | sizeof(items) | 72 |', raw[0])
        self.assertEqual(summary['clean_version'], VERSION)


if __name__ == '__main__': unittest.main()
