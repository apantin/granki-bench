"""Синтетические заявленные результаты: текст не вычисляется и программа остаётся кодом."""
import unittest
from unittest.mock import patch

from bench.candidates.comment_results import VERSION, extract, parse
from bench.candidates.rendered_data import extract as previous
from test_navigation_cleaning import page
import test_cc_clean_version as build_tests

PROGRAM = ('int a = 32;\nint b = 64;\nintptr_t unit = 1;\n'
           '// Results:\n'
           'intptr_t r1 = a * b; // -2048\n'
           'intptr_t r2 = intptr_t(a) * b; // 2048\n'
           'intptr_t r3 = unit * (a * b); // -2048')


class CommentResultsTest(unittest.TestCase):
    url = 'https://selectel.ru/blog/example/'

    def source(self, body):
        return page('<p>Автор сопоставляет заявленные результаты нескольких выражений.</p>' +
                    body + '<p>Самостоятельное объяснение после сравнения.</p>', 'selectel.ru', itemprop=True)

    def unchanged(self, body):
        source = self.source(body)
        self.assertEqual(extract(source, self.url)[0], previous(source, self.url)[0])

    def test_complete_comparison_preserves_reported_values_without_computing(self):
        source = self.source('<pre>' + PROGRAM + '</pre>Внешний хвост.')
        clean, meta = extract(source, self.url)
        self.assertIn('| intptr_t r1 = a * b; | -2048 |', clean.raw)
        self.assertIn('| intptr_t r2 = intptr_t(a) * b; | 2048 |', clean.raw)
        self.assertIn('| intptr_t r3 = unit * (a * b); | -2048 |', clean.raw)
        self.assertIn('| intptr_t r1 = a * b; | -2048 |', clean.norm)
        self.assertNotIn('int a = 32;', clean.raw)
        self.assertNotIn('// Results:', clean.raw)
        self.assertEqual(clean.raw.count('[КОД]'), 1)
        self.assertIn('Внешний хвост.', clean.raw)
        self.assertEqual(meta['preserved_commented_results'], 3)
        self.assertEqual(clean.code_blocks, 1)

    def test_comment_keyword_spans_and_code_table_wrapper_preserve_tail(self):
        program = PROGRAM.replace('int a', '<span class="KEYWORD">int</span> a')
        program = program.replace('// Results:', '<span class="COMMENT">// Results:</span>')
        program = program.replace('// -2048', '<span class="COMMENT">// -2048</span>')
        source = self.source('<table class="code"><tr><td><pre>' + program + '</pre></td></tr></table>Хвост оболочки.')
        clean, meta = extract(source, self.url)
        self.assertIn('| intptr_t r2 = intptr_t(a) * b; | 2048 |', clean.raw)
        self.assertIn('Хвост оболочки.', clean.raw)
        self.assertEqual(meta['unwrapped_commented_result_tables'], 1)
        self.assertEqual(clean.code_blocks, 1)

    def test_result_header_may_end_the_last_initialization_line(self):
        program = PROGRAM.replace('intptr_t unit = 1;\n// Results:', 'intptr_t unit = 1; // Результат:')
        clean, meta = extract(self.source('<pre>' + program + '</pre>'), self.url)
        self.assertIn('| intptr_t r1 = a * b; | -2048 |', clean.raw)
        self.assertEqual(meta['preserved_commented_results'], 3)
        self.assertEqual(clean.code_blocks, 1)
        self.unchanged('<pre>' + program.replace('unit = 1;', 'unit = unknown();') + '</pre>')

    def test_typed_cpp_program_remains_masked_while_reported_values_are_preserved(self):
        clean, meta = extract(self.source('<pre class="language-cpp"><code>' + PROGRAM + '</code></pre>'), self.url)
        self.assertEqual(meta['preserved_commented_results'], 3)
        self.assertNotIn('int a = 32;', clean.raw)
        self.assertEqual(clean.code_blocks, 1)

    def test_arithmetic_minus_and_reported_negative_sign_survive_normalization(self):
        program = PROGRAM.replace('a * b', 'a - b')
        clean, _ = extract(self.source('<pre>' + program + '</pre>'), self.url)
        self.assertIn('| intptr_t r1 = a − b; | -2048 |', clean.raw)
        self.assertIn('| intptr_t r1 = a − b; | -2048 |', clean.norm)

    def test_missing_header_partial_result_and_unknown_tail_preserve_the_old_bytes(self):
        for value in [PROGRAM.replace('// Results:\n', ''), PROGRAM + '\nreturn r1;',
                      PROGRAM.replace('// Results:', '// Result text:'),
                      PROGRAM.replace('// Results:', '// Results:\n// Results:'),
                      PROGRAM.replace('// 2048', '// unknown'),
                      PROGRAM.replace('// 2048', '// 2048 additional explanation'),
                      PROGRAM.replace('int a = 32;', 'int a;'),
                      'int a = 32;\n// Results:\nint r = a; // 32',
                      PROGRAM.replace('// -2048', '// -2.048')]:
            with self.subTest(value=value):
                self.assertIsNone(parse(value))
                self.unchanged('<pre>' + value + '</pre>')

    def test_unknown_calls_invalid_parentheses_or_undeclared_names_are_not_guessed(self):
        for expression in ['call(a)', 'unknown_cast(a)', 'a++', '++a', 'a /* b */',
                           '(a * b', 'a * b)', 'a b', 'a, b', 'missing * b', 'a = b',
                           'a ? b : unit', 'a / / b']:
            with self.subTest(expression=expression):
                value = PROGRAM.replace('a * b', expression)
                self.assertIsNone(parse(value))
                self.unchanged('<pre>' + value + '</pre>')

    def test_duplicate_variables_and_results_that_overwrite_inputs_are_not_reinterpreted(self):
        for value in [PROGRAM.replace('r2', 'r1'), PROGRAM.replace('r1', 'a'),
                      PROGRAM.replace('int b = 64;', 'int a = 64;')]:
            with self.subTest(value=value): self.unchanged('<pre>' + value + '</pre>')

    def test_strings_quoted_hidden_and_unknown_language_roles_stay_in_previous_processing(self):
        block = '<pre>' + PROGRAM + '</pre>'
        for body in ['<blockquote>' + block + '</blockquote>', '<q>' + block + '</q>',
                     '<aside>' + block + '</aside>', '<div hidden>' + block + '</div>',
                     '<div aria-hidden="true">' + block + '</div>',
                     block.replace('<pre>', '<pre class="language-javascript">'),
                     block.replace('a * b', '<span class="STRING">a * b</span>'),
                     block.replace('<pre>', '<pre style="display:none">'),
                     '<div class="language-python">' + block + '</div>',
                     block.replace('// Results:', '// Results: "'),
                     '<table><tr><td>' + block + '</td><td>Отдельное условие.</td></tr></table>']:
            with self.subTest(body=body): self.unchanged(body)

    def test_numeric_comment_without_declared_result_section_stays_program_code(self):
        for body in ['<pre>int result = calculate(); // 42</pre>',
                     '<p>Собственное объяснение результата: 42.</p>',
                     '<pre>// Example:\nint a = 32; // 32</pre>']:
            with self.subTest(body=body): self.unchanged(body)

    def test_context_metadata_and_program_count_are_unchanged(self):
        source = self.source('<pre>' + PROGRAM + '</pre>')
        before, meta = previous(source, self.url);after, diagnostic = extract(source, self.url)
        self.assertEqual(after.code_blocks, before.code_blocks)
        self.assertEqual(diagnostic['clean_version'], VERSION)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(diagnostic.get(key), meta.get(key))

    def test_inconsistent_second_extraction_rolls_back_whole_transformation(self):
        source = self.source('<pre>' + PROGRAM + '</pre>');clean, meta = previous(source, self.url)
        with patch('bench.candidates.comment_results.previous',side_effect=[(clean,meta),(clean,meta | dict(extraction_method='different'))]):
            result, diagnostic = extract(source, self.url)
            self.assertEqual(result, clean)
            self.assertEqual(diagnostic['recovered_commented_result_blocks'], 0)
            self.assertEqual(diagnostic['comment_results_review_required'], 1)

    def test_real_builder_uses_the_opt_in_version_with_completeness_policy(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='selectel.ru', source=self.source('<pre>' + PROGRAM + '</pre>'),
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertIn('| intptr_t r1 = a * b; | -2048 |', raw[0])
        self.assertEqual(summary['clean_version'], VERSION)


if __name__ == '__main__': unittest.main()
