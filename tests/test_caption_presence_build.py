"""v66 используется реальным сборщиком со всеми прежними ранними holds."""
import unittest
from unittest.mock import patch

from bench.candidates import caption_presence as candidate
import test_cc_clean_version as fixture
from test_separate_native_captions import caption, page


class CaptionPresenceBuildTest(unittest.TestCase):
    def run_build(self, **kwargs):
        return fixture.CleanVersionBuildTest().run_build(candidate.VERSION, host='vc.ru', **kwargs)

    def test_actual_build_matches_extractor_with_declared_policies(self):
        selected, summary, raw, norm, payload = self.run_build(source=page(caption()), config_extra={
            'completeness_policy': 'explicit-source-cut-v1',
            'primary_text_policy': 'explicit-primary-text-v5',
            'residual_role_policy': 'article-residual-roles-v11'})
        clean, metadata = candidate.extract(payload, 'https://vc.ru/article/example')
        self.assertEqual(len(selected), 1)
        self.assertEqual(raw, [clean.raw]); self.assertEqual(norm, [clean.norm])
        self.assertEqual(selected[0]['extraction_metadata'], metadata)
        self.assertEqual(summary['restored_separate_native_captions'], 1)

    def test_inherited_and_native_holds_precede_deduplication(self):
        source = page(caption()); clean, metadata = candidate.extract(source, 'https://vc.ru/article/example')
        original = fixture.build.deduplicate
        for flag in candidate.RECOVERY_FLAGS:
            with self.subTest(flag=flag), patch.object(candidate, 'extract', return_value=(clean, metadata | {flag: 1})), \
                 patch.object(fixture.build, 'deduplicate', wraps=original) as dedup:
                selected, _, _, _, _ = self.run_build(source=source)
                self.assertEqual(selected, []); self.assertEqual(dedup.call_args.args[0], [])

    def test_missing_invalid_or_boolean_diagnostics_cannot_enter_quotas(self):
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
