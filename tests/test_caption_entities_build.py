"""v63/v11 в настоящем CC-сборщике: сущности, старые gates и точные метаданные."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from bench.candidates import caption_entities as candidate, fotorama_captions as parent
import test_cc_clean_version as build_tests
from test_fotorama_captions import page, gallery
from test_fotorama_roles import LABEL
from test_caption_entities import gallery as entity_gallery


class CaptionEntitiesBuildTest(unittest.TestCase):
    def run_build(self, version=candidate.VERSION, **kwargs):
        runner = build_tests.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        return runner.run_build(version, host='example.org', **kwargs)

    def test_real_builder_records_descriptions_and_exact_metadata(self):
        label = 'Склад площадью 53 м² стоит 4,7 млн рублей.'
        source = page(entity_gallery(dict(alt=label.replace(' ', '&nbsp;'), title=label)))
        selected, summary, raw, norm, payload = self.run_build(source=source, config_extra={
            'completeness_policy': 'explicit-source-cut-v1',
            'primary_text_policy': 'explicit-primary-text-v3',
            'residual_role_policy': 'article-residual-roles-v11'})
        clean, metadata = candidate.extract(payload, 'https://example.org/article/example')
        self.assertEqual(len(selected), 1)
        self.assertEqual(raw, [clean.raw]); self.assertEqual(norm, [clean.norm])
        self.assertEqual(raw[0].count(label), 1); self.assertNotIn('&nbsp;', raw[0])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertEqual(summary['restored_fotorama_captions'], 1)
        self.assertEqual(summary['residual_role_policy'], 'article-residual-roles-v11')

    def test_roles_v11_use_decoded_gallery_description_without_relaxing_v10(self):
        source = page(entity_gallery(dict(alt=LABEL.replace(' ', '&nbsp;')))
                      + '<table><tr><td><figure><img><figcaption>' + LABEL
                      + '</figcaption></figure></td></tr></table>')
        selected, _, raw, _, _ = self.run_build(source=source,
            config_extra={'residual_role_policy': 'article-residual-roles-v11'})
        self.assertEqual(len(selected), 1)
        self.assertIn(LABEL, raw[0])
        selected, summary, _, _, _ = self.run_build(source=source,
            config_extra={'residual_role_policy': 'article-residual-roles-v10'})
        self.assertEqual(selected, [])
        self.assertGreater(summary['residual_role:explicit-residue'], 0)

    def test_v62_keeps_old_bytes_and_format(self):
        source = page(entity_gallery(dict(alt='Вид&nbsp;моста после ремонта.', title='Вид моста после ремонта.')))
        selected, summary, raw, norm, payload = self.run_build(parent.VERSION, source=source)
        clean, metadata = parent.extract(payload, 'https://example.org/article/example')
        self.assertEqual(raw, [clean.raw]); self.assertEqual(norm, [clean.norm])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertEqual(summary['restored_fotorama_captions'], 2)
        self.assertIn('&nbsp;', raw[0])

    def test_all_new_and_inherited_holds_are_removed_before_deduplication(self):
        source = page(gallery('Вид моста после ремонта.'))
        clean, metadata = candidate.extract(source, 'https://example.org/article/example')
        deduplicate = build_tests.build.deduplicate
        for flag in candidate.RECOVERY_FLAGS:
            with self.subTest(flag=flag), patch.object(candidate, 'extract', return_value=(clean, metadata | {flag: 1})), \
                 patch.object(build_tests.build, 'deduplicate', wraps=deduplicate) as dedup:
                selected, summary, _, _, _ = self.run_build(source=source)
                self.assertEqual(selected, []); self.assertEqual(summary['selected'], 0)
                self.assertEqual(dedup.call_args.args[0], [])

    def test_new_fields_require_nonnegative_integers(self):
        source = page(gallery('Вид моста после ремонта.'))
        clean, metadata = candidate.extract(source, 'https://example.org/article/example')
        for key in ('unresolved_fotorama_captions', *candidate.COUNTERS):
            for value in (None, False, -1, '0'):
                fresh = metadata | {key: value}
                if value is None:
                    del fresh[key]
                with self.subTest(key=key, value=value), patch.object(candidate, 'extract', return_value=(clean, fresh)):
                    selected, summary, _, _, _ = self.run_build(source=source)
                    self.assertEqual(selected, []); self.assertEqual(summary['selected'], 0)
                    self.assertEqual(summary['fotorama_captions_metadata_incomplete'], 1)

    def test_primary_faq_is_rejected_before_extraction(self):
        from test_publication_body import xakep
        source = xakep('<p>Автор объясняет результаты.</p>').replace('Основной заголовок', 'FAQ #78: ответы')
        runner = build_tests.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        with patch.object(candidate, 'extract', side_effect=AssertionError('early gate bypassed')):
            selected, summary, _, _, _ = runner.run_build(candidate.VERSION, source=source,
                config_extra={'primary_text_policy': 'explicit-primary-text-v3'})
        self.assertEqual(selected, [])
        self.assertEqual(summary['primary_text_type:explicit-primary-faq'], 1)

    def test_unknown_role_version_fails_before_network_or_outputs(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(build_tests.build, 'HTTP', side_effect=AssertionError('network initialized')):
            folder = Path(temporary)
            with self.assertRaisesRegex(ValueError, 'Неизвестная политика'):
                build_tests.build.build(dict(clean_version=candidate.VERSION,
                                            residual_role_policy='article-residual-roles-v12'), [], folder)
            self.assertEqual(list(folder.iterdir()), [])

    def test_unknown_clean_version_fails_before_network_or_outputs(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(build_tests.build, 'HTTP', side_effect=AssertionError('network initialized')):
            folder = Path(temporary)
            with self.assertRaisesRegex(ValueError, 'Неизвестная версия'):
                build_tests.build.build(dict(clean_version='clean-v64-caption-entities-candidate'), [], folder)
            self.assertEqual(list(folder.iterdir()), [])
