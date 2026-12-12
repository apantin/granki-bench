"""Отбор нормы распознаёт первичный источник до очистки и квот."""
import unittest
from unittest.mock import patch

from bench.candidates import terminal_feedback as candidate
import test_cc_clean_version as fixture
from test_primary_text_type_v5 import BODY, CREDIT
from test_publication_body import zavtra


class PrimaryTextV5BuildTest(unittest.TestCase):
    def run_build(self, source, policy='explicit-primary-text-v5'):
        runner = fixture.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        return runner.run_build(candidate.VERSION, host='zavtra.ru', source=source,
                                config_extra={'primary_text_policy': policy})

    def test_declared_primary_book_source_never_reaches_extraction_or_dedup(self):
        deduplicate = fixture.build.deduplicate
        with patch.object(candidate, 'extract', side_effect=AssertionError('book excerpt extracted')), \
             patch.object(fixture.build, 'deduplicate', wraps=deduplicate) as dedup:
            selected, summary, raw, norm, _ = self.run_build(zavtra(BODY, CREDIT))
        self.assertEqual(selected, [])
        self.assertEqual(raw, [])
        self.assertEqual(norm, [])
        self.assertEqual(dedup.call_args.args[0], [])
        self.assertEqual(summary['primary_text_type:explicit-primary-book-excerpt'], 1)
        self.assertEqual(summary.get('accepted', 0), 0)
        self.assertEqual(summary['primary_text_policy'], 'explicit-primary-text-v5')

    def test_authored_review_and_book_quotation_keep_bytes_and_metadata(self):
        source = zavtra('<blockquote>' + CREDIT + '</blockquote>' + BODY, 'Обсуждаем аргументы книги')
        new = self.run_build(source)
        old = self.run_build(source, 'explicit-primary-text-v4')
        self.assertEqual(len(new[0]), 1)
        self.assertEqual(new[2:4], old[2:4])
        for key in ['raw_sha256', 'sha256', 'warc_sha256', 'extraction_metadata']:
            self.assertEqual(new[0][0][key], old[0][0][key])
        self.assertEqual(new[0][0]['primary_text_review'], old[0][0]['primary_text_review'] |
                         dict(policy='explicit-primary-text-v5'))

    def test_v4_recipe_retains_its_previous_selection_and_policy(self):
        selected, summary, _, _, _ = self.run_build(zavtra(BODY, CREDIT), 'explicit-primary-text-v4')
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]['primary_text_review']['policy'], 'explicit-primary-text-v4')
        self.assertEqual(summary.get('primary_text_type:explicit-primary-book-excerpt', 0), 0)


if __name__ == '__main__':
    unittest.main()
