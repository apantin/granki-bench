"""Полный CC-build: сохранность текста и удержание до дедупликации/квот."""
import unittest
from unittest.mock import patch

from bench.candidates import separate_native_captions as candidate, terminal_feedback as parent
import test_cc_clean_version as fixture
from test_separate_native_captions import caption, page


class SeparateNativeCaptionsBuildTest(unittest.TestCase):
    def run_build(self, version=candidate.VERSION, **kwargs):
        return fixture.CleanVersionBuildTest().run_build(version, host='vc.ru', **kwargs)

    def test_exact_native_result_old_version_and_diagnostics(self):
        source = page(caption())
        selected, summary, raw, norm, payload = self.run_build(source=source, config_extra={
            'completeness_policy': 'explicit-source-cut-v1',
            'primary_text_policy': 'explicit-primary-text-v5',
            'residual_role_policy': 'article-residual-roles-v11'})
        clean, metadata = candidate.extract(payload, 'https://vc.ru/article/example')
        self.assertEqual(len(selected), 1)
        self.assertEqual(raw, [clean.raw]); self.assertEqual(norm, [clean.norm])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertEqual(summary['restored_separate_native_captions'], 1)
        old, _, raws, _, payload = self.run_build(parent.VERSION, source=source)
        expected, old_meta = parent.extract(payload, 'https://vc.ru/article/example')
        self.assertEqual(raws, [expected.raw])
        self.assertEqual(old[0]['extraction_metadata'], old_meta)

    def test_each_new_and_inherited_hold_is_applied_before_deduplication(self):
        source = page(caption()); clean, metadata = candidate.extract(source, 'https://vc.ru/article/example')
        original = fixture.build.deduplicate
        for flag in candidate.RECOVERY_FLAGS:
            with self.subTest(flag=flag), patch.object(candidate, 'extract', return_value=(clean, metadata | {flag: 1})), \
                 patch.object(fixture.build, 'deduplicate', wraps=original) as dedup:
                selected, _, _, _, _ = self.run_build(source=source)
                self.assertEqual(selected, []); self.assertEqual(dedup.call_args.args[0], [])

    def test_new_diagnostics_require_nonnegative_integer_not_bool(self):
        source = page(caption()); clean, metadata = candidate.extract(source, 'https://vc.ru/article/example')
        for key in (*candidate.COUNTERS, 'unresolved_separate_native_captions'):
            for value in (None, False, -1, '0'):
                fresh = metadata | {key: value}
                if value is None:
                    del fresh[key]
                with self.subTest(key=key, value=value), patch.object(candidate, 'extract', return_value=(clean, fresh)):
                    selected, summary, _, _, _ = self.run_build(source=source)
                    self.assertEqual(selected, [])
                    self.assertEqual(summary['separate_native_captions_metadata_incomplete'], 1)

    def test_primary_faq_remains_early_rejection(self):
        from test_publication_body import xakep
        source = xakep('<p>Автор объясняет результаты.</p>').replace('Основной заголовок', 'FAQ #78: ответы')
        with patch.object(candidate, 'extract', side_effect=AssertionError('early gate bypassed')):
            selected, summary, _, _, _ = fixture.CleanVersionBuildTest().run_build(candidate.VERSION,
                source=source, config_extra={'primary_text_policy': 'explicit-primary-text-v5'})
        self.assertEqual(selected, [])
        self.assertEqual(summary['primary_text_type:explicit-primary-faq'], 1)
