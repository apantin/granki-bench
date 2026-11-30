"""Синтетические измерения, смешанные листинги и запрещённые роли."""
import unittest
from unittest.mock import patch

from bench.candidates.console_results import VERSION, extract, parse
from bench.candidates.service_residue import extract as previous
from test_navigation_cleaning import page
import test_cc_clean_version as build_tests

HISTOGRAM = 'usecs : count distribution\n0 -> 3 : 17 |****|\n4 -> 7 : 2 |*|'
SESSION = '$ profiler example\nTracing 2 functions for "example"... Hit Ctrl-C to end.\n\n'


class ConsoleResultsTest(unittest.TestCase):
    url = 'https://selectel.ru/blog/example/'

    def page(self, body):
        return page('<p>Сравним собственные результаты измерений.</p>' + body +
                    '<p>Содержательный вывод после измерений.</p>', 'selectel.ru', itemprop=True)

    def unchanged(self, body):
        source = self.page(body)
        self.assertEqual(extract(source, self.url)[0], previous(source, self.url)[0])

    def test_command_multiple_samples_and_status_are_separate_from_data(self):
        source = self.page('<pre>' + SESSION + HISTOGRAM + '\n\n' +
                           HISTOGRAM.replace('17', '23') + '</pre>Внешний хвост.')
        old, meta = previous(source, self.url)
        clean, after = extract(source, self.url)
        self.assertNotIn('0 -> 3', old.raw)
        for value in ['| usecs | count | distribution |', '| 0 -> 3 | 17 |',
                      '| 0 -> 3 | 23 |', '| 4 -> 7 | 2 |', 'Внешний хвост.',
                      'Tracing 2 functions', 'Содержательный вывод после измерений.']:
            self.assertIn(value, clean.raw)
        self.assertNotIn('profiler example', clean.raw)
        self.assertEqual(clean.code_blocks, 1)
        self.assertEqual(clean.raw.count('[КОД]'), 1)
        self.assertEqual(after['recovered_console_result_blocks'], 1)
        self.assertEqual(after['preserved_console_histograms'], 2)
        self.assertEqual(after['separated_console_commands'], 1)
        self.assertEqual(after['console_results_review_required'], 1)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(after.get(key), meta.get(key))

    def test_pure_data_changes_code_count_but_keeps_real_program(self):
        clean, meta = extract(self.page('<pre>' + HISTOGRAM + '</pre><pre>print(42)</pre>'), self.url)
        self.assertIn('| 4 -> 7 | 2 |', clean.raw)
        self.assertNotIn('print(42)', clean.raw)
        self.assertEqual(clean.code_blocks, 1)
        self.assertEqual(meta['separated_console_commands'], 0)

    def test_numeric_spelling_is_preserved_without_integer_size_limit(self):
        high = '9' * 5000
        value = 'bytes : count distribution\n000 -> ' + high + ' : 001 | |'
        _, _, tables = parse(value)
        self.assertEqual(tables, [('bytes', [('000 -> ' + high, '001', '| |')])])

    def test_br_plain_code_wrapper_tabs_and_literal_bars(self):
        source = self.page('<pre><code class="language-console">' +
                           HISTOGRAM.replace(' : ', '\t:\t').replace('|*|', '| \t*\t |').replace('\n', '<br>') + '</code></pre>')
        clean, meta = extract(source, self.url)
        self.assertIn('| 0 -> 3 | 17 | \\|****\\| |', clean.raw)
        self.assertIn('| 4 -> 7 | 2 | \\| * \\| |', clean.raw)
        self.assertEqual(clean.code_blocks, 0)
        self.assertEqual(meta['preserved_console_histograms'], 1)

    def test_incomplete_mixed_or_conflicting_output_is_not_partly_recovered(self):
        for value in [HISTOGRAM + '\nunknown measurement: 91', HISTOGRAM + '\nusecs : count distribution',
                      HISTOGRAM.replace('0 -> 3', '9 -> 3'), HISTOGRAM.replace('17', '-1'),
                      HISTOGRAM.replace('|****|', '|bad|'), 'print("sample")\n' + HISTOGRAM,
                      HISTOGRAM.replace('4 -> 7 : 2 |*|', 'malformed row'),
                      '"""\n' + HISTOGRAM + '\n"""']:
            with self.subTest(value=value):
                self.unchanged('<pre>' + value + '</pre>')
                _, meta = extract(self.page('<pre>' + value + '</pre>'), self.url)
                self.assertEqual(meta['unresolved_console_results'], 1)

    def test_quotes_opaque_tables_and_unbound_neighbors_do_not_reappear(self):
        for before, after in [('<blockquote>', '</blockquote>'), ('<q>', '</q>'),
                              ('<aside>', '</aside>'), ('<table><tr><td>', '</td></tr></table>')]:
            with self.subTest(before=before):
                self.unchanged(before + '<pre>' + HISTOGRAM + '</pre>' + after)
        source = self.page('<p>Своя проза.</p>').replace('</body>', '<pre>' + HISTOGRAM + '</pre></body>')
        self.assertEqual(extract(source, self.url)[0], previous(source, self.url)[0])

    def test_semantic_code_foreign_roles_and_unsafe_children_are_not_reclassified(self):
        for body in ['<pre class="language-python">' + HISTOGRAM + '</pre>',
                     '<pre cite="https://foreign.example/">' + HISTOGRAM + '</pre>',
                     '<pre onclick="untrusted()">' + HISTOGRAM + '</pre>',
                     '<pre><span>' + HISTOGRAM + '</span></pre>',
                     '<pre><code class="language-python">' + HISTOGRAM + '</code></pre>']:
            with self.subTest(body=body):
                self.unchanged(body)

    def test_typography_and_unchanged_ordinary_prose(self):
        source = self.page('<p>Собст\u00adвенная проза и значение 5.</p><pre>command()</pre>')
        self.assertEqual(extract(source, self.url)[0], previous(source, self.url)[0])
        source = self.page('<p>Собст\u00adвенная проза.</p><pre>' + HISTOGRAM + '</pre>')
        clean, _ = extract(source, self.url)
        self.assertIn('\u00ad', clean.raw)
        self.assertNotIn('\u00ad', clean.norm)
        self.assertIn('0 -> 3', clean.raw)

    def test_changed_method_or_code_count_rolls_back_whole_transform(self):
        source = self.page('<pre>' + HISTOGRAM + '</pre>')
        clean, meta = previous(source, self.url)
        for changed in [meta | dict(extraction_method='other'), meta]:
            with self.subTest(changed=changed), patch('bench.candidates.console_results.previous',
                    side_effect=[(clean, meta), (clean, changed)]):
                result, diagnostic = extract(source, self.url)
                self.assertEqual(result, clean)
                self.assertEqual(diagnostic['unresolved_console_results'], 1)
                self.assertEqual(diagnostic['recovered_console_result_blocks'], 0)

    def test_real_builder_dispatches_and_records_result_diagnostics(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='selectel.ru', source=self.page('<pre>' + HISTOGRAM + '</pre>'),
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertIn('| 0 -> 3 | 17 |', raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['preserved_console_histograms'], 1)
        self.assertEqual(summary['clean_version'], VERSION)


if __name__ == '__main__':
    unittest.main()
