"""Версия v61 в реальном сборщике: метаданные и запреты до квот."""
import unittest
from unittest.mock import patch

from bench.candidates import body_completion as candidate, reviewed_body_repairs as parent
import test_cc_clean_version as build_tests
from test_native_caption_repairs import texterra
from test_body_completion import offer


class BodyCompletionBuildTest(unittest.TestCase):
    def run_build(self, version=candidate.VERSION, **kwargs):
        runner = build_tests.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        return runner.run_build(version, **kwargs)

    def test_real_builder_records_repairs_and_exact_metadata(self):
        source = texterra(offer())
        selected, summary, raw, norm, payload = self.run_build(host='texterra.ru', source=source, config_extra={
            'completeness_policy': 'explicit-source-cut-v1',
            'primary_text_policy': 'explicit-primary-text-v3',
            'residual_role_policy': 'article-residual-roles-v8'})
        clean, metadata = candidate.extract(payload, 'https://texterra.ru/article/example')
        self.assertEqual(len(selected), 1)
        self.assertEqual(raw, [clean.raw]);self.assertEqual(norm, [clean.norm])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertEqual(summary['removed_completion_service_offers'], 1)

    def test_old_v60_still_keeps_its_bytes_and_metadata(self):
        selected, summary, raw, norm, payload = self.run_build(parent.VERSION, host='texterra.ru', source=texterra(offer()))
        clean, metadata = parent.extract(payload, 'https://texterra.ru/article/example')
        self.assertEqual(raw, [clean.raw]);self.assertEqual(norm, [clean.norm])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertNotIn('removed_completion_service_offers', summary)

    def test_legacy_dispatch_does_not_require_candidate_imports(self):
        from bench.cleaning import VERSION, html_article
        selected, summary, raw, norm, payload = self.run_build(VERSION)
        clean, _ = html_article(payload, 'https://xakep.ru/article/example')
        self.assertEqual(raw, [clean.raw]);self.assertEqual(norm, [clean.norm])
        self.assertEqual(len(selected), 1)
        self.assertNotIn('removed_completion_service_offers', summary)

    def test_new_and_inherited_holds_reject_before_quota(self):
        source = texterra(offer());clean, metadata = candidate.extract(source, 'https://texterra.ru/article/example')
        for flag in candidate.RECOVERY_FLAGS:
            with self.subTest(flag=flag), patch.object(candidate, 'extract', return_value=(clean, metadata | {flag: 1})):
                selected, summary, _, _, _ = self.run_build(host='texterra.ru', source=source)
                self.assertEqual(selected, []);self.assertEqual(summary['selected'], 0)

    def test_new_metadata_requires_nonnegative_integers(self):
        source = texterra(offer());clean, metadata = candidate.extract(source, 'https://texterra.ru/article/example')
        for key in ('unresolved_body_completion', *candidate.COUNTERS):
            for value in (None, False, -1, '0'):
                fresh = metadata | {key: value}
                if value is None:del fresh[key]
                with self.subTest(key=key, value=value), patch.object(candidate, 'extract', return_value=(clean, fresh)):
                    selected, summary, _, _, _ = self.run_build(host='texterra.ru', source=source)
                    self.assertEqual(selected, []);self.assertEqual(summary['selected'], 0)

    def test_primary_faq_filter_runs_before_new_extractor(self):
        from test_publication_body import xakep
        source = xakep('<p>Автор объясняет результаты проверки.</p>').replace('Основной заголовок', 'FAQ #78: ответы')
        with patch.object(candidate, 'extract', side_effect=AssertionError('early primary filter bypassed')):
            selected, summary, _, _, _ = self.run_build(host='xakep.ru', source=source,
                config_extra={'primary_text_policy': 'explicit-primary-text-v3'})
        self.assertEqual(selected, [])
        self.assertEqual(summary['primary_text_type:explicit-primary-faq'], 1)
