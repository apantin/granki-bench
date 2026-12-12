"""Новая проверка ролей не отказывает содержательным подписям и не скрывает кредиты."""
import unittest
from unittest.mock import patch

from bench.candidates import body_completion as candidate
from bench.residual_roles_v8 import review as previous
from bench.residual_roles_v9 import review, POLICY
from test_native_service_repairs import generic


def fallback(label):
    return ('<figure><noscript><img src="one.jpg"></noscript><img data-src="one.jpg">'
            '<figcaption><strong><em>' + label + '</em></strong><br></figcaption></figure>')


class BodyCompletionRolesTest(unittest.TestCase):
    def test_substantive_noscript_caption_has_informational_role_only_in_new_policy(self):
        source = generic(fallback('Состояние композиции после настройки'))
        clean, _ = candidate.extract(source, 'https://texterra.ru/example')
        old = previous(source, 'https://texterra.ru/example', extracted_raw=clean.raw)
        new = review(source, 'https://texterra.ru/example', extracted_raw=clean.raw)
        self.assertTrue(any(f['role'] == 'image-caption-residue' for f in old['findings']))
        self.assertFalse(any(f['role'] == 'image-caption-residue' for f in new['findings']))
        self.assertEqual(new['policy'], POLICY)
        self.assertFalse(new['admitted'])
        self.assertEqual(previous(source, 'https://texterra.ru/example', extracted_raw=clean.raw), old)

    def test_credit_hidden_or_quoted_context_does_not_get_new_permission(self):
        for source in [generic(fallback('Фото: Мария Образцова')),
                       generic(fallback('Описание. Скриншот пользователя «Сообщество»')),
                       generic(fallback('Описание. Источник: Example.org')),
                       generic(fallback('Устройство в сборе (источник media.example.org)')),
                       generic(fallback('Состояние окна').replace('<figure>', '<figure hidden>')),
                       generic('<blockquote>' + fallback('Имя собеседника') + '</blockquote>')]:
            raw = 'Фото: Мария Образцова\nОписание. Скриншот пользователя «Сообщество»\nОписание. Источник: Example.org\nУстройство в сборе (источник media.example.org)\nСостояние окна\nИмя собеседника'
            old = previous(source, 'https://texterra.ru/example', extracted_raw=raw)
            new = review(source, 'https://texterra.ru/example', extracted_raw=raw)
            self.assertEqual(new['findings'], old['findings'])
            self.assertEqual(new['status'], old['status'])

    def test_other_blocking_findings_are_preserved(self):
        source = generic(fallback('Состояние окна'))
        old = previous(source, 'https://texterra.ru/example', extracted_raw='Состояние окна')
        unrelated = dict(role='future-unrecognized-role', decision='reject')
        old = old | dict(findings=[*old['findings'], unrelated])
        with patch('bench.residual_roles_v9.previous', return_value=old):
            new = review(source, 'https://texterra.ru/example', extracted_raw='Состояние окна')
        self.assertIn(unrelated, new['findings'])
        self.assertEqual(new['status'], 'explicit-residue')

    def test_power_source_in_descriptive_caption_is_not_a_photo_credit(self):
        source = generic(fallback('Блок на схеме (источник питания)'))
        new = review(source, 'https://texterra.ru/example', extracted_raw='Блок на схеме (источник питания)')
        self.assertEqual(new['status'], 'no-explicit-residue')
        self.assertTrue(any(f['role'] == 'caption-content' for f in new['findings']))

    def test_invalid_or_non_element_source_path_cannot_enable_caption_permission(self):
        for path in ['//*[', 'count(//figcaption)', '//figcaption|//p', '/missing']:
            old = dict(policy='old', status='explicit-residue', admitted=False, findings=[
                dict(role='image-caption-residue', decision='reject', source_xpath=path)])
            with self.subTest(path=path), patch('bench.residual_roles_v9.previous', return_value=old):
                new = review(generic(fallback('Состояние окна')), 'https://texterra.ru/example', extracted_raw='Состояние окна')
            self.assertEqual(new['findings'], old['findings'])

    def test_actual_builder_new_policy_accepts_caption_without_bypassing_other_gates(self):
        import test_cc_clean_version as tests
        runner = tests.CleanVersionBuildTest(methodName='test_legacy_recipe_keeps_bytes_and_document_format')
        source = generic(fallback('Состояние композиции после настройки'))
        old = runner.run_build(candidate.VERSION, host='texterra.ru', source=source,
                               config_extra={'residual_role_policy': 'article-residual-roles-v8'})
        new = runner.run_build(candidate.VERSION, host='texterra.ru', source=source,
                               config_extra={'residual_role_policy': POLICY})
        self.assertEqual(old[0], [])
        self.assertEqual(len(new[0]), 1)
        self.assertEqual(new[2], [candidate.extract(new[4], 'https://texterra.ru/article/example')[0].raw])
