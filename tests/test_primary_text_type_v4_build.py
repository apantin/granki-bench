"""Реальный CC-builder исключает издательский вопрос до извлечения и квот."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from bench.candidates import terminal_feedback as candidate
import test_cc_clean_version as fixture
from test_primary_text_type_v4 import ANSWER, LEADING, legacy
from test_primary_text_type_v3 import page


class PrimaryTextV4BuildTest(unittest.TestCase):
    def run_build(self, source, policy='explicit-primary-text-v4'):
        runner = fixture.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        return runner.run_build(candidate.VERSION, host='journal.tinkoff.ru', source=source,
                                config_extra={'primary_text_policy': policy})

    def test_reader_question_never_reaches_extraction_or_deduplication(self):
        deduplicate = fixture.build.deduplicate
        with patch.object(candidate, 'extract', side_effect=AssertionError('reader question extracted')), \
             patch.object(fixture.build, 'deduplicate', wraps=deduplicate) as dedup:
            selected, summary, raw, norm, _ = self.run_build(legacy())
        self.assertEqual(selected, []);self.assertEqual(raw, []);self.assertEqual(norm, [])
        self.assertEqual(dedup.call_args.args[0], [])
        self.assertEqual(summary['primary_text_type:explicit-primary-reader-question'], 1)
        self.assertEqual(summary.get('accepted', 0), 0)
        self.assertEqual(summary['primary_text_policy'], 'explicit-primary-text-v4')

    def test_authored_article_with_question_keeps_same_bytes_and_metadata(self):
        source = page(LEADING + ANSWER)
        new = self.run_build(source);old = self.run_build(source, 'explicit-primary-text-v3')
        self.assertEqual(len(new[0]), 1)
        self.assertEqual(new[2:4], old[2:4])
        for field in ['raw_sha256', 'sha256', 'extraction_metadata']:
            self.assertEqual(new[0][0][field], old[0][0][field])
        self.assertEqual(new[0][0]['primary_text_review'], old[0][0]['primary_text_review'] |
                         dict(policy='explicit-primary-text-v4'))

    def test_v3_recipe_retains_its_old_status(self):
        selected, summary, _, _, _ = self.run_build(legacy(), 'explicit-primary-text-v3')
        self.assertEqual(len(selected), 1)
        self.assertEqual(summary.get('primary_text_type:explicit-primary-reader-question', 0), 0)
        self.assertEqual(selected[0]['primary_text_review']['policy'], 'explicit-primary-text-v3')

    def test_unknown_policy_fails_before_network_or_outputs(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(fixture.build, 'HTTP', side_effect=AssertionError('network initialized')):
            folder = Path(temporary)
            with self.assertRaisesRegex(ValueError, 'Неизвестная политика типа'):
                fixture.build.build({'clean_version': candidate.VERSION,
                                     'primary_text_policy': 'explicit-primary-text-v99'}, [], folder)
            self.assertEqual(list(folder.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
