"""Настоящий сборщик соблюдает сохранность, диагностику и прежние gates v64."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from bench.candidates import terminal_feedback as candidate, caption_entities as parent
import test_cc_clean_version as fixture
from test_terminal_feedback import page, panel, LABEL


class TerminalFeedbackBuildTest(unittest.TestCase):
    def run_build(self, version=candidate.VERSION, **kwargs):
        runner = fixture.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        return runner.run_build(version, host='journal.tinkoff.ru', **kwargs)

    def test_exact_native_result_and_counter_in_selected_document(self):
        selected, summary, raw, norm, payload = self.run_build(source=page(panel()), config_extra={
            'completeness_policy': 'explicit-source-cut-v1',
            'primary_text_policy': 'explicit-primary-text-v3',
            'residual_role_policy': 'article-residual-roles-v11'})
        clean, metadata = candidate.extract(payload, 'https://journal.tinkoff.ru/article/example')
        self.assertEqual(len(selected), 1)
        self.assertEqual(raw, [clean.raw]);self.assertEqual(norm, [clean.norm])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertNotIn(LABEL, raw[0])
        self.assertEqual(summary['removed_terminal_feedback_panels'], 1)

    def test_v63_bytes_and_metadata_stay_literal(self):
        selected, _, raw, norm, payload = self.run_build(parent.VERSION, source=page(panel()))
        clean, metadata = parent.extract(payload, 'https://journal.tinkoff.ru/article/example')
        self.assertEqual(raw, [clean.raw]);self.assertEqual(norm, [clean.norm])
        self.assertIn(LABEL, raw[0]);self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertNotIn('removed_terminal_feedback_panels', metadata)

    def test_each_new_and_inherited_hold_is_applied_before_deduplication(self):
        source = page(panel());clean, metadata = candidate.extract(source, 'https://journal.tinkoff.ru/article/example')
        original = fixture.build.deduplicate
        for flag in candidate.RECOVERY_FLAGS:
            with self.subTest(flag=flag), patch.object(candidate, 'extract', return_value=(clean, metadata | {flag: 1})), \
                 patch.object(fixture.build, 'deduplicate', wraps=original) as dedup:
                selected, _, _, _, _ = self.run_build(source=source)
                self.assertEqual(selected, []);self.assertEqual(dedup.call_args.args[0], [])

    def test_diagnostics_require_nonnegative_integer_not_bool(self):
        source = page(panel());clean, metadata = candidate.extract(source, 'https://journal.tinkoff.ru/article/example')
        for key in (*candidate.COUNTERS, 'unresolved_terminal_feedback'):
            for value in (None, False, -1, '0'):
                fresh = metadata | {key: value}
                if value is None:del fresh[key]
                with self.subTest(key=key,value=value), patch.object(candidate, 'extract', return_value=(clean, fresh)):
                    selected, summary, _, _, _ = self.run_build(source=source)
                    self.assertEqual(selected, []);self.assertEqual(summary['terminal_feedback_metadata_incomplete'], 1)

    def test_primary_faq_still_rejected_before_extraction(self):
        from test_publication_body import xakep
        source = xakep('<p>Автор объясняет результаты.</p>').replace('Основной заголовок', 'FAQ #78: ответы')
        runner = fixture.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        with patch.object(candidate, 'extract', side_effect=AssertionError('early gate bypassed')):
            selected, summary, _, _, _ = runner.run_build(candidate.VERSION, source=source,
                config_extra={'primary_text_policy': 'explicit-primary-text-v3'})
        self.assertEqual(selected, []);self.assertEqual(summary['primary_text_type:explicit-primary-faq'], 1)

    def test_unknown_version_fails_before_network_or_outputs(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(fixture.build, 'HTTP', side_effect=AssertionError('network initialized')):
            folder = Path(temporary)
            with self.assertRaisesRegex(ValueError, 'Неизвестная версия'):
                fixture.build.build(dict(clean_version='clean-v65-terminal-feedback-candidate'), [], folder)
            self.assertEqual(list(folder.iterdir()), [])
