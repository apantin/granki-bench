import unittest
from unittest.mock import patch

from bench.candidates.article_captions import extract
from bench.residual_roles_v5 import review as previous
from bench.residual_roles_v6 import review, POLICY
from test_struck_text import page, URL


class CaptionContentRolesTest(unittest.TestCase):
    def test_native_caption_content_is_informational_and_v5_unchanged(self):
        content = page('<figure><img src="image.png"><figcaption>Схема устройства</figcaption></figure>')
        clean, _ = extract(content, URL)
        old = previous(content, URL, extracted_raw=clean.raw)
        new = review(content, URL, extracted_raw=clean.raw)
        self.assertEqual(old['status'], 'explicit-residue')
        self.assertEqual(new['policy'], POLICY)
        self.assertEqual(new['status'], 'no-explicit-residue')
        self.assertTrue(any(f['role'] == 'caption-content' and f['decision'] == 'informational'
                            for f in new['findings']))
        self.assertFalse(new['admitted'])
        self.assertEqual(previous(content, URL, extracted_raw=clean.raw), old)

    def test_explicit_photo_credit_and_non_caption_roles_remain_blocking(self):
        for value in ['Фото: Борис Тестов', 'Источник: Example', 'Автор работы Sigma3']:
            with self.subTest(value=value):
                content = page(f'<figcaption>{value}</figcaption>')
                new = review(content, URL, extracted_raw=value)
                self.assertEqual(new['status'], 'explicit-residue')
                self.assertTrue(any(f['role'] == 'image-caption-residue' for f in new['findings']))
        old = dict(policy='old', status='explicit-residue', admitted=False, findings=[
            dict(role='primary-byline-conflict', decision='hold'),
            dict(role='future-unrecognized-role', decision='reject')])
        with patch('bench.residual_roles_v6.previous', return_value=old):
            new = review(page(''), URL, extracted_raw='')
        self.assertEqual(new['findings'], old['findings'])
        self.assertEqual(new['status'], 'explicit-residue')

    def test_quotation_role_and_credit_are_distinct(self):
        content = page('<figcaption>«Ответ эксперта»</figcaption><figcaption>Фото: Борис Тестов</figcaption>')
        new = review(content, URL, extracted_raw='«Ответ эксперта»\nФото: Борис Тестов')
        self.assertEqual(new['status'], 'explicit-residue')
        self.assertTrue(any(f['role'] == 'caption-quotation' for f in new['findings']))
        self.assertTrue(any(f['role'] == 'image-caption-residue' for f in new['findings']))

    def test_mixed_caption_is_preserved_but_credit_not_reclassified_as_pure_content(self):
        value = 'Устройство в сборе — Фото: Борис Тестов'
        content = page(f'<figcaption>{value}</figcaption>')
        clean, _ = extract(content, URL)
        self.assertIn(value, clean.raw)
        new = review(content, URL, extracted_raw=clean.raw)
        self.assertEqual(new['status'], 'explicit-residue')
        self.assertTrue(any(f['role'] == 'image-caption-residue' for f in new['findings']))

    def test_unsafe_ambiguous_or_unbound_node_is_not_reclassified(self):
        content = page('<figcaption onclick="handler()">Схема</figcaption>')
        self.assertEqual(review(content, URL, extracted_raw='Схема')['status'], 'explicit-residue')
        for xpath in ['//*[', '/not-found', '//figcaption | //p']:
            old = dict(policy='old', status='explicit-residue', admitted=False, findings=[
                dict(role='image-caption-residue', decision='reject', source_xpath=xpath)])
            with self.subTest(xpath=xpath), patch('bench.residual_roles_v6.previous', return_value=old):
                self.assertEqual(review(content, URL, extracted_raw='Схема')['findings'], old['findings'])

    def test_empty_scope_retains_not_applicable(self):
        result = review('', URL, extracted_raw='')
        self.assertEqual(result['status'], 'not-applicable')
        self.assertFalse(result['admitted'])
