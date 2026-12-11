"""Именованная v59 в настоящем CC-сборщике: байты, диагностика и ранние отказы."""
import hashlib
import unittest
from unittest.mock import patch

from bench.candidates import native_body_repairs as candidate, norm_extraction as parent
import test_cc_clean_version as build_tests
from test_native_body_repairs import image, offer, texterra
from test_blogspot_post import page as blogspot
from test_publication_body import xakep


class NativeBodyRepairsBuildTest(unittest.TestCase):
    def run_build(self, version=candidate.VERSION, **kwargs):
        runner = build_tests.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        return runner.run_build(version, **kwargs)

    def source(self):
        return texterra(image('Два режима дают девять вариантов.') + offer())

    def test_real_builder_preserves_new_caption_removes_service_and_records_exact_result(self):
        selected, summary, raw, norm, payload = self.run_build(host='texterra.ru', source=self.source(), config_extra={
            'completeness_policy': 'explicit-source-cut-v1',
            'primary_text_policy': 'explicit-primary-text-v3',
            'residual_role_policy': 'article-residual-roles-v8'})
        expected, metadata = candidate.extract(payload, 'https://texterra.ru/article/example')
        self.assertEqual(len(selected), 1)
        self.assertEqual(raw, [expected.raw]);self.assertEqual(norm, [expected.norm])
        self.assertIn('Два режима дают девять вариантов.', raw[0])
        self.assertNotIn('помогут в TexTerra', raw[0])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertEqual(selected[0]['clean_version'], candidate.VERSION)
        self.assertEqual(selected[0]['raw_sha256'], hashlib.sha256(expected.raw.encode()).hexdigest())
        self.assertEqual(selected[0]['sha256'], hashlib.sha256(expected.norm.encode()).hexdigest())
        self.assertEqual(summary['restored_native_alt_captions'], 1)
        self.assertEqual(summary['removed_native_service_incuts'], 1)

    def test_old_v58_dispatch_keeps_original_bytes_and_metadata(self):
        selected, summary, raw, norm, payload = self.run_build(parent.VERSION, host='texterra.ru', source=self.source())
        expected, metadata = parent.extract(payload, 'https://texterra.ru/article/example')
        self.assertEqual(raw, [expected.raw]);self.assertEqual(norm, [expected.norm])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertIn('помогут в TexTerra', raw[0])
        self.assertNotIn('Два режима дают девять вариантов.', raw[0])
        self.assertNotIn('restored_native_alt_captions', summary)

    def test_new_unresolved_flag_rejects_before_quota(self):
        source=self.source();clean, metadata=candidate.extract(source, 'https://texterra.ru/article/example')
        with patch.object(candidate, 'extract', return_value=(clean, metadata | {'unresolved_native_body_repairs': 1})):
            selected, summary, _, _, _=self.run_build(host='texterra.ru', source=source)
        self.assertEqual(selected, []);self.assertEqual(summary['selected'], 0)
        self.assertEqual(summary['unresolved_native_body_repairs'], 1)

    def test_every_recovery_flag_requires_nonnegative_integer(self):
        source=self.source();clean, metadata=candidate.extract(source, 'https://texterra.ru/article/example')
        for flag in candidate.RECOVERY_FLAGS:
            for value in (None, -1, False, '0'):
                fresh=metadata | {flag: value}
                if value is None:del fresh[flag]
                diagnostic=('native_body_repairs_metadata_incomplete' if flag=='unresolved_native_body_repairs'
                            else 'norm_extraction_metadata_incomplete')
                with self.subTest(flag=flag, value=value), patch.object(candidate, 'extract', return_value=(clean, fresh)):
                    selected, summary, _, _, _=self.run_build(host='texterra.ru', source=source)
                    self.assertEqual(selected, []);self.assertEqual(summary[diagnostic], 1)

    def test_all_inherited_recovery_holds_remain_effective(self):
        source=self.source();clean, metadata=candidate.extract(source, 'https://texterra.ru/article/example')
        inherited={
            'unresolved_struck_spans': 'unresolved_struck_documents',
            'struck_scope_review_required': 'unresolved_struck_documents',
            'unresolved_terminal_article_credits': 'article_credit_recovery_unresolved',
            'unresolved_quotation_caption_recovery': 'quotation_caption_recovery_unresolved',
            'unresolved_article_caption_recovery': 'article_caption_recovery_unresolved',
            'unresolved_caption_credit_cleanup': 'caption_credit_cleanup_unresolved',
            'unresolved_aside_citation_recovery': 'aside_citation_recovery_unresolved',
            'unresolved_document_reference_recovery': 'document_reference_recovery_unresolved',
            'unresolved_publisher_promotion_cleanup': 'publisher_promotion_cleanup_unresolved',
            'unresolved_linked_caption_credit_cleanup': 'linked_caption_credit_cleanup_unresolved',
            'unresolved_caption_layout_recovery': 'caption_layout_recovery_unresolved',
            'unresolved_legacy_snob_caption_recovery': 'legacy_snob_caption_recovery_unresolved',
            'unresolved_caption_table_recovery': 'caption_table_recovery_unresolved',
            **{flag: flag for flag in parent.RECOVERY_FLAGS}}
        for flag, diagnostic in inherited.items():
            with self.subTest(flag=flag), patch.object(candidate, 'extract', return_value=(clean, metadata | {flag: 1})):
                selected, summary, _, _, _=self.run_build(host='texterra.ru', source=source)
                self.assertEqual(selected, []);self.assertEqual(summary[diagnostic], 1)

    def test_primary_faq_rejection_precedes_extraction(self):
        source=xakep('<p>Автор объясняет результаты проверки.</p>').replace('Основной заголовок', 'FAQ #77: ответы')
        with patch.object(candidate, 'extract', side_effect=AssertionError('early primary filter was bypassed')):
            selected, summary, _, _, _=self.run_build(host='xakep.ru', source=source,
                config_extra={'primary_text_policy': 'explicit-primary-text-v3'})
        self.assertEqual(selected, [])
        self.assertEqual(summary['primary_text_type:explicit-primary-faq'], 1)

    def test_blogspot_caption_is_restored_and_unbound_post_still_rejects(self):
        body=('<table class="tr-caption-container"><tr><td><img src="garden.png"></td></tr>'
              '<tr><td class="tr-caption">Первый урожай сада.</td></tr></table>')
        source=blogspot('<p>Самостоятельное описание опыта автора.</p>' + body)
        selected, summary, raw, _, payload=self.run_build(host='garden.blogspot.com', source=source)
        self.assertEqual(len(selected), 1);self.assertIn('Первый урожай сада.', raw[0])
        self.assertEqual(summary['restored_blogspot_captions'], 1)
        clean, metadata=candidate.extract(payload, 'https://garden.blogspot.com/article/example')
        with patch.object(candidate, 'extract', return_value=(clean, metadata | {'unresolved_blogspot_posts': 1})):
            selected, summary, _, _, _=self.run_build(host='garden.blogspot.com', source=source)
        self.assertEqual(selected, []);self.assertEqual(summary['blogspot_unbound_primary_post'], 1)


if __name__=='__main__':unittest.main()
