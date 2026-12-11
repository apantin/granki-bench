from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench.candidates import keyboard_chords
from bench.primary_text_type import POLICY
import test_cc_clean_version as legacy
from test_publication_body import xakep


class PrimaryTextBuildTest(unittest.TestCase):
    def test_v3_primary_questions_are_rejected_before_cleaning_and_quotas(self):
        from bench.primary_text_type_v3 import POLICY as V3
        from test_primary_text_type_v3 import page, question
        head='<div class="bdaia-post-style7-head"><header class="bdaia-post-header"><h1 class="post-title entry-title">FAQ #12. Вопросы о системе</h1></header></div>'
        for host,source,status in [
            ('journal.tinkoff.ru',page(question()),'explicit-primary-reader-question'),
            ('xakep.ru',xakep('<p>Вопрос и ответ.</p>',head),'explicit-primary-faq'),
        ]:
            with self.subTest(host=host),patch.object(keyboard_chords,'extract',side_effect=AssertionError('excluded question cleaned')):
                docs,summary,_,_,_=legacy.CleanVersionBuildTest().run_build(
                    keyboard_chords.VERSION,host=host,source=source,config_extra={'primary_text_policy':V3})
            self.assertEqual(docs,[])
            self.assertEqual(summary['primary_text_type:'+status],1)
            self.assertEqual(summary['primary_text_policy'],V3)

    def test_v2_blogspot_types_are_rejected_before_cleaner_and_quotas(self):
        from bench.primary_text_type_v2 import POLICY as V2
        from test_primary_text_type_v2 import page, RULES, CHALLENGE
        for source, status in [
            (page(RULES, 'Правила выплаты'), 'explicit-primary-regulation'),
            (page(CHALLENGE, 'АНОНС! Проект'), 'explicit-promotional-challenge'),
        ]:
            with self.subTest(status=status), patch.object(keyboard_chords, 'extract', side_effect=AssertionError('excluded source cleaned')):
                docs, summary, _, _, _ = legacy.CleanVersionBuildTest().run_build(
                    keyboard_chords.VERSION, host='sample.blogspot.com', source=source,
                    config_extra={'primary_text_policy': V2})
            self.assertEqual(docs, [])
            self.assertEqual(summary['primary_text_type:'+status], 1)
            self.assertEqual(summary['primary_text_policy'], V2)

    def test_v2_optin_preserves_authored_text_bytes_and_old_policy(self):
        from bench.primary_text_type_v2 import POLICY as V2
        source = xakep('<p>Собственное техническое объяснение с выводом.</p>')
        runner = legacy.CleanVersionBuildTest()
        old, _, raw, norm, _ = runner.run_build(keyboard_chords.VERSION, source=source,
                                              config_extra={'primary_text_policy': POLICY})
        new, _, new_raw, new_norm, _ = runner.run_build(keyboard_chords.VERSION, source=source,
                                                     config_extra={'primary_text_policy': V2})
        self.assertEqual(raw, new_raw)
        self.assertEqual(norm, new_norm)
        for field in ['sha256', 'raw_sha256', 'warc_sha256']:
            self.assertEqual(old[0][field], new[0][field])
        self.assertEqual(old[0]['primary_text_review']['policy'], POLICY)
        self.assertEqual(new[0]['primary_text_review']['policy'], V2)

    def test_translation_is_excluded_before_cleaning_and_quota(self):
        source = xakep('<p>Переведённый материал.</p><p><i>Перевод и адаптация материала Тестового автора <a href="https://source.example/original">Original title</a>.</i></p>')
        with patch.object(keyboard_chords, 'extract', side_effect=AssertionError('translation cleaned')):
            docs, summary, _, _, _ = legacy.CleanVersionBuildTest().run_build(
                keyboard_chords.VERSION, source=source, config_extra={'primary_text_policy': POLICY})
        self.assertEqual(docs, [])
        self.assertEqual(summary['primary_text_type:explicit-translation-credit'], 1)
        self.assertEqual(summary['primary_text_policy'], POLICY)

    def test_legacy_recipe_has_no_new_fields_and_optin_does_not_change_raw_norm(self):
        source = xakep('<p>Самостоятельное техническое объяснение с выводом.</p>')
        old, old_summary, _, _, _ = legacy.CleanVersionBuildTest().run_build(keyboard_chords.VERSION, source=source)
        new, _, _, _, _ = legacy.CleanVersionBuildTest().run_build(
            keyboard_chords.VERSION, source=source, config_extra={'primary_text_policy': POLICY})
        self.assertNotIn('primary_text_review', old[0])
        self.assertNotIn('primary_text_policy', old_summary)
        for key in ['sha256', 'raw_sha256', 'warc_sha256']:
            self.assertEqual(old[0][key], new[0][key])
        self.assertFalse(new[0]['primary_text_review']['admitted'])

    def test_unknown_policy_fails_before_network_or_output(self):
        for policy in [None, True, 'future', [], {}]:
            with self.subTest(policy=policy), tempfile.TemporaryDirectory() as folder, \
                    patch.object(legacy.build, 'HTTP', side_effect=AssertionError('network initialized')):
                with self.assertRaisesRegex(ValueError, 'политика типа первичного текста'):
                    legacy.build.build(dict(clean_version=keyboard_chords.VERSION, primary_text_policy=policy), [], Path(folder))
                self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == '__main__':
    unittest.main()
