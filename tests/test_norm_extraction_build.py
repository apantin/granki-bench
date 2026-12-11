"""Реальная сборка v58: выбор версии, унаследованные проверки, новые удержания."""
import hashlib
import unittest
from unittest.mock import patch

from bench.candidates import norm_extraction, caption_tables
import test_cc_clean_version as build_tests
from test_publication_body import xakep
from test_native_context_repairs import page as speaker_page, story, NAME, POSITION


class NormExtractionBuildTest(unittest.TestCase):
    def run_build(self, version=norm_extraction.VERSION, **kwargs):
        runner = build_tests.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        return runner.run_build(version, **kwargs)

    def source(self):
        return xakep('<p>Самостоятельное объяснение результата.</p>'
                     '<p>Здесь закончено рассуждение.<br>[authors tempalte="compact"]</p>')

    def test_named_v58_real_build_records_exact_bytes_and_repair_metadata(self):
        selected, summary, raw, norm, payload = self.run_build(source=self.source(), config_extra={
            'completeness_policy':'explicit-source-cut-v1',
            'primary_text_policy':'explicit-primary-text-v3',
            'residual_role_policy':'article-residual-roles-v8'})
        expected, metadata = norm_extraction.extract(payload, 'https://xakep.ru/article/example')
        self.assertEqual(len(selected), 1)
        self.assertEqual(raw, [expected.raw]);self.assertEqual(norm, [expected.norm])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertEqual(selected[0]['clean_version'], norm_extraction.VERSION)
        self.assertEqual(selected[0]['raw_sha256'], hashlib.sha256(expected.raw.encode()).hexdigest())
        self.assertEqual(summary['removed_terminal_author_shortcodes'], 1)
        self.assertNotIn('[authors', raw[0])

    def test_v57_dispatch_and_bytes_remain_literal(self):
        selected, summary, raw, norm, payload = self.run_build(caption_tables.VERSION, source=self.source())
        expected, metadata = caption_tables.extract(payload, 'https://xakep.ru/article/example')
        self.assertEqual(raw, [expected.raw]);self.assertEqual(norm, [expected.norm])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertIn('[authors', raw[0])
        self.assertNotIn('removed_terminal_author_shortcodes', summary)

    def test_real_builder_keeps_speaker_context_and_original_primary_author(self):
        selected, summary, raw, _, payload = self.run_build(host='journal.tinkoff.ru', source=speaker_page(story()))
        expected, metadata = norm_extraction.extract(payload, 'https://journal.tinkoff.ru/article/example')
        self.assertEqual(raw, [expected.raw]);self.assertEqual(len(selected), 1)
        self.assertIn(NAME, raw[0]);self.assertIn(POSITION, raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['author'], metadata['author'])
        self.assertEqual(summary['restored_native_speaker_attributions'], 1)

    def test_every_new_recovery_flag_excludes_before_quota(self):
        source=self.source();clean, metadata=norm_extraction.extract(source, 'https://xakep.ru/article/example')
        for flag in norm_extraction.RECOVERY_FLAGS:
            with self.subTest(flag=flag), patch.object(norm_extraction,'extract',return_value=(clean,metadata|{flag:1})):
                selected, summary, _, _, _ = self.run_build(source=source)
                self.assertEqual(selected, []);self.assertEqual(summary[flag], 1)
                self.assertEqual(summary['selected'], 0)

    def test_missing_negative_or_noninteger_new_flag_fails_closed(self):
        source=self.source();clean, metadata=norm_extraction.extract(source, 'https://xakep.ru/article/example')
        variants=[{k:v for k,v in metadata.items() if k!='unresolved_native_service_repairs'},
                  metadata|{'unresolved_native_service_repairs':-1},
                  metadata|{'unresolved_native_service_repairs':False},
                  metadata|{'unresolved_native_service_repairs':'0'}]
        for meta in variants:
            with self.subTest(value=meta.get('unresolved_native_service_repairs')), patch.object(norm_extraction,'extract',return_value=(clean,meta)):
                selected, summary, _, _, _ = self.run_build(source=source)
                self.assertEqual(selected, []);self.assertEqual(summary['norm_extraction_metadata_incomplete'], 1)

    def test_v58_inherits_all_existing_v57_recovery_rejections(self):
        source=self.source();clean, metadata=norm_extraction.extract(source, 'https://xakep.ru/article/example')
        inherited={
            'unresolved_struck_spans':'unresolved_struck_documents',
            'struck_scope_review_required':'unresolved_struck_documents',
            'unresolved_terminal_article_credits':'article_credit_recovery_unresolved',
            'unresolved_quotation_caption_recovery':'quotation_caption_recovery_unresolved',
            'unresolved_article_caption_recovery':'article_caption_recovery_unresolved',
            'unresolved_caption_credit_cleanup':'caption_credit_cleanup_unresolved',
            'unresolved_aside_citation_recovery':'aside_citation_recovery_unresolved',
            'unresolved_document_reference_recovery':'document_reference_recovery_unresolved',
            'unresolved_publisher_promotion_cleanup':'publisher_promotion_cleanup_unresolved',
            'unresolved_linked_caption_credit_cleanup':'linked_caption_credit_cleanup_unresolved',
            'unresolved_caption_layout_recovery':'caption_layout_recovery_unresolved',
            'unresolved_legacy_snob_caption_recovery':'legacy_snob_caption_recovery_unresolved',
            'unresolved_caption_table_recovery':'caption_table_recovery_unresolved'}
        for flag, diagnostic in inherited.items():
            with self.subTest(flag=flag),patch.object(norm_extraction,'extract',return_value=(clean,metadata|{flag:1})):
                selected, summary, _, _, _=self.run_build(source=source)
                self.assertEqual(selected, []);self.assertEqual(summary[diagnostic], 1)

    def test_primary_v3_still_rejects_numbered_faq_before_v58_extraction(self):
        source=self.source().replace('Основной заголовок','FAQ #77: ответы')
        with patch.object(norm_extraction,'extract',side_effect=AssertionError('early primary filter was bypassed')):
            selected, summary, _, _, _=self.run_build(source=source,config_extra={'primary_text_policy':'explicit-primary-text-v3'})
        self.assertEqual(selected, [])
        self.assertEqual(summary['primary_text_type:explicit-primary-faq'], 1)


if __name__=='__main__':unittest.main()
