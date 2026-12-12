"""Настоящий сборщик v60: извлечение и запреты до применения квот."""
import hashlib
import unittest
from unittest.mock import patch

from bench.candidates import reviewed_body_repairs as candidate, native_body_repairs as parent
import test_cc_clean_version as build_tests
from test_native_caption_repairs import texterra
from test_reviewed_body_repairs import offer
from test_publication_body import xakep


class ReviewedBodyRepairsBuildTest(unittest.TestCase):
    def run_build(self, version=candidate.VERSION, **kwargs):
        runner = build_tests.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        return runner.run_build(version, **kwargs)

    def source(self):
        return texterra('<p class="text_under_video">Результат 12 заявок за 900 рублей.</p>' + offer())

    def test_real_builder_records_caption_offer_metadata_and_exact_bytes(self):
        selected, summary, raw, norm, payload = self.run_build(host='texterra.ru', source=self.source(), config_extra={
            'completeness_policy': 'explicit-source-cut-v1',
            'primary_text_policy': 'explicit-primary-text-v3',
            'residual_role_policy': 'article-residual-roles-v8'})
        expected, metadata = candidate.extract(payload, 'https://texterra.ru/article/example')
        self.assertEqual(len(selected), 1)
        self.assertEqual(raw, [expected.raw]);self.assertEqual(norm, [expected.norm])
        self.assertIn('Результат 12 заявок за 900 рублей.', raw[0])
        self.assertNotIn('обращайтесь в «Текстерру»', raw[0])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertEqual(selected[0]['raw_sha256'], hashlib.sha256(expected.raw.encode()).hexdigest())
        self.assertEqual(summary['restored_reviewed_media_captions'], 1)
        self.assertEqual(summary['removed_reviewed_service_offers'], 1)

    def test_old_v59_dispatch_keeps_original_bytes_and_metadata(self):
        selected, summary, raw, norm, payload = self.run_build(parent.VERSION, host='texterra.ru', source=self.source())
        expected, metadata = parent.extract(payload, 'https://texterra.ru/article/example')
        self.assertEqual(raw, [expected.raw]);self.assertEqual(norm, [expected.norm])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertIn('обращайтесь в «Текстерру»', raw[0])
        self.assertNotIn('Результат 12 заявок за 900 рублей.', raw[0])
        self.assertNotIn('restored_reviewed_media_captions', summary)

    def test_new_recovery_flag_rejects_before_quota(self):
        source=self.source();clean, metadata=candidate.extract(source, 'https://texterra.ru/article/example')
        with patch.object(candidate, 'extract', return_value=(clean, metadata | {'unresolved_reviewed_body_repairs': 1})):
            selected, summary, _, _, _=self.run_build(host='texterra.ru', source=source)
        self.assertEqual(selected, []);self.assertEqual(summary['selected'], 0)
        self.assertEqual(summary['unresolved_reviewed_body_repairs'], 1)

    def test_flags_require_nonnegative_integers_and_inherited_holds_still_reject(self):
        source=self.source();clean, metadata=candidate.extract(source, 'https://texterra.ru/article/example')
        for flag in candidate.RECOVERY_FLAGS:
            for value in (None, -1, False, '0', 1):
                fresh=metadata | {flag: value}
                if value is None:del fresh[flag]
                with self.subTest(flag=flag, value=value), patch.object(candidate, 'extract', return_value=(clean, fresh)):
                    selected, summary, _, _, _=self.run_build(host='texterra.ru', source=source)
                    self.assertEqual(selected, []);self.assertEqual(summary['selected'], 0)

    def test_primary_faq_rejection_precedes_extraction(self):
        source=xakep('<p>Автор объясняет результаты проверки.</p>').replace('Основной заголовок', 'FAQ #77: ответы')
        with patch.object(candidate, 'extract', side_effect=AssertionError('early primary filter was bypassed')):
            selected, summary, _, _, _=self.run_build(host='xakep.ru', source=source,
                config_extra={'primary_text_policy': 'explicit-primary-text-v3'})
        self.assertEqual(selected, [])
        self.assertEqual(summary['primary_text_type:explicit-primary-faq'], 1)
