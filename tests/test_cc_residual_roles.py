from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench.candidates import keyboard_chords, code_boundaries
from bench.residual_roles import POLICY
from bench.residual_roles_v2 import POLICY as POLICY_V2
from bench.residual_roles_v3 import POLICY as POLICY_V3
from bench.residual_roles_v4 import POLICY as POLICY_V4
import test_cc_clean_version as legacy
from test_publication_body import xakep


class ResidualRolesBuildTest(unittest.TestCase):
    def test_v4_credited_news_is_held_before_quota(self):
        source = xakep('<p>Авторское техническое объяснение.</p>'
                       '<p>Тестоград, 8 мая, 2020 /Инфолента ExampleWire/ -- Событие произошло.</p>')
        helper = legacy.CleanVersionBuildTest()
        old, _, _, _, _ = helper.run_build(
            code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V3})
        self.assertEqual(len(old), 1)
        with patch.object(legacy.build, 'quota', wraps=legacy.build.quota) as selected:
            docs, summary, _, _, _ = helper.run_build(
                code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V4})
        self.assertEqual(docs, [])
        self.assertEqual(selected.call_args.args[0], [])
        self.assertEqual(summary['residual_role:credited-news-dateline'], 1)
        self.assertEqual(summary['residual_role_policy'], POLICY_V4)

    def test_v4_plain_control_has_identical_source_and_cleaning(self):
        helper = legacy.CleanVersionBuildTest()
        source = xakep('<p>Собственная техническая проза.</p>')
        old, _, old_raw, old_norm, _ = helper.run_build(
            code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V3})
        new, _, new_raw, new_norm, _ = helper.run_build(
            code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V4})
        self.assertEqual((old_raw, old_norm), (new_raw, new_norm))
        self.assertEqual(len(new), 1)
        for key in ('sha256', 'raw_sha256', 'warc_sha256', 'author'):
            self.assertEqual(new[0][key], old[0][key])

    def test_v3_internal_speech_credit_is_filtered_before_quota(self):
        source = xakep('<p>Авторское техническое объяснение.</p>'
                       '<p>«Сохраните копию, — сказал Иван Петров. — Проверьте результат».</p>')
        helper = legacy.CleanVersionBuildTest()
        old, _, _, _, _ = helper.run_build(
            code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V2})
        self.assertEqual(len(old), 1)
        with patch.object(legacy.build, 'quota', wraps=legacy.build.quota) as selected:
            docs, summary, _, _, _ = helper.run_build(
                code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V3})
        self.assertEqual(docs, [])
        self.assertEqual(selected.call_args.args[0], [])
        self.assertEqual(summary['residual_role:attributed-quotation-residue'], 1)
        self.assertEqual(summary['residual_role_policy'], POLICY_V3)

    def test_v3_holds_unnamed_external_comment_before_quota(self):
        source = xakep('<p>Авторское техническое объяснение.</p>'
                       '<p>«Сохраните копию», — пояснил в комментарии газете Вестник эксперт компании.</p>')
        docs, summary, _, _, _ = legacy.CleanVersionBuildTest().run_build(
            code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V3})
        self.assertEqual(docs, [])
        self.assertEqual(summary['residual_role:external-comment-quotation'], 1)
        self.assertEqual(summary['residual_role:review-required'], 1)

    def test_v3_preserves_cleaning_hashes_for_own_simulated_speech(self):
        source = xakep('<p>Представим диалог: «Сохраните копию, — сказал Иван Петров».</p>')
        helper = legacy.CleanVersionBuildTest()
        old, _, old_raw, old_norm, _ = helper.run_build(
            code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V2})
        new, _, new_raw, new_norm, _ = helper.run_build(
            code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V3})
        self.assertEqual(len(new), 1)
        self.assertEqual((old_raw, old_norm), (new_raw, new_norm))
        for key in ['raw_sha256', 'sha256', 'warc_sha256', 'author']:
            self.assertEqual(old[0][key], new[0][key])
        self.assertFalse(new[0]['residual_role_review']['admitted'])

    def test_v2_attributed_words_are_excluded_before_quota_in_the_real_build(self):
        source = xakep('<p>Самостоятельное техническое объяснение.</p>'
                       '<p>Иван Петров сказал: «Сохраняйте резервную копию».</p><p>Авторский вывод.</p>')
        helper = legacy.CleanVersionBuildTest()
        old, _, old_raw, _, _ = helper.run_build(
            code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY})
        self.assertEqual(len(old), 1)
        self.assertIn('Сохраняйте резервную копию', old_raw[0])
        quota = legacy.build.quota
        with patch.object(legacy.build, 'quota', wraps=quota) as selected:
            docs, summary, _, _, _ = helper.run_build(
                code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V2})
        self.assertEqual(docs, [])
        self.assertEqual(selected.call_args.args[0], [])
        self.assertEqual(summary['residual_role:attributed-quotation-residue'], 1)
        self.assertEqual(summary['residual_role_policy'], POLICY_V2)

    def test_v2_preserves_own_prose_and_all_existing_text_hashes(self):
        source = xakep('<p>Самостоятельное техническое объяснение.</p>'
                       '<p>Представим диалог. Иван Петров сказал: «Сохраните пример».</p>')
        helper = legacy.CleanVersionBuildTest()
        old, _, old_raw, old_norm, _ = helper.run_build(code_boundaries.VERSION, source=source)
        new, _, new_raw, new_norm, _ = helper.run_build(
            code_boundaries.VERSION, source=source, config_extra={'residual_role_policy': POLICY_V2})
        self.assertEqual(len(new), 1)
        self.assertEqual((old_raw, old_norm), (new_raw, new_norm))
        for key in ['raw_sha256', 'sha256', 'warc_sha256', 'author']:
            self.assertEqual(old[0][key], new[0][key])
        self.assertFalse(new[0]['residual_role_review']['admitted'])

    def test_remaining_caption_is_excluded_after_cleaning_before_quota(self):
        source = xakep('<p>Самостоятельное техническое объяснение.</p><img src="/one.png"><br><i>Рисунок 1 — Пример результата</i><p>Авторский вывод.</p>')
        quota = legacy.build.quota
        with patch.object(legacy.build, 'quota', wraps=quota) as selected:
            docs, summary, _, _, _ = legacy.CleanVersionBuildTest().run_build(
                keyboard_chords.VERSION, source=source, config_extra={'residual_role_policy': POLICY})
        self.assertEqual(docs, [])
        self.assertEqual(selected.call_args.args[0], [])
        self.assertEqual(summary['residual_role:explicit-residue'], 1)
        self.assertEqual(summary['residual_role:image-caption-residue'], 1)
        self.assertEqual(summary['residual_role_policy'], POLICY)

    def test_already_removed_quote_does_not_reject_an_article(self):
        source = xakep('<p>Самостоятельное техническое объяснение.</p><blockquote cite="https://source.example/one">«Чужое предположение.» Иван Петров</blockquote><p>Авторский вывод.</p>')
        docs, summary, raw, _, _ = legacy.CleanVersionBuildTest().run_build(
            keyboard_chords.VERSION, source=source, config_extra={'residual_role_policy': POLICY})
        self.assertEqual(len(docs), 1)
        self.assertNotIn('Чужое предположение', raw[0])
        self.assertEqual(summary['residual_role:no-explicit-residue'], 1)
        self.assertFalse(docs[0]['residual_role_review']['admitted'])

    def test_unbound_byline_is_held_without_claiming_a_proven_rejection(self):
        source = xakep('<p>Своя проза.</p><blockquote>«Сначала проверим предположение.» Иван Петров</blockquote><p>Свой вывод.</p>')
        docs, summary, _, _, _ = legacy.CleanVersionBuildTest().run_build(
            keyboard_chords.VERSION, source=source, config_extra={'residual_role_policy': POLICY})
        self.assertEqual(docs, [])
        self.assertEqual(summary['residual_role:review-required'], 1)

    def test_legacy_fields_and_all_text_hashes_stay_unchanged(self):
        helper = legacy.CleanVersionBuildTest()
        source = xakep('<p>Самостоятельное техническое объяснение с выводом.</p>')
        old, old_summary, old_raw, old_norm, _ = helper.run_build(keyboard_chords.VERSION, source=source)
        new, _, new_raw, new_norm, _ = helper.run_build(
            keyboard_chords.VERSION, source=source, config_extra={'residual_role_policy': POLICY})
        self.assertEqual((old_raw, old_norm), (new_raw, new_norm))
        self.assertNotIn('residual_role_review', old[0])
        self.assertNotIn('residual_role_policy', old_summary)
        for key in ['raw_sha256', 'sha256', 'warc_sha256', 'author']:
            self.assertEqual(old[0][key], new[0][key])

    def test_invalid_policy_fails_before_network_or_output(self):
        for policy in [None, True, 'future', [], {}, {'exclude': ['one-document']}]:
            with self.subTest(policy=policy), tempfile.TemporaryDirectory() as folder, \
                    patch.object(legacy.build, 'HTTP', side_effect=AssertionError('network initialized')):
                with self.assertRaisesRegex(ValueError, 'политика остаточных ролей'):
                    legacy.build.build(dict(clean_version=keyboard_chords.VERSION, residual_role_policy=policy), [], Path(folder))
                self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == '__main__':
    unittest.main()
