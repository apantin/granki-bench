import unittest
from unittest.mock import patch

from bench.candidates.quoted_captions import extract
from bench.residual_roles_v4 import review as previous
from bench.residual_roles_v5 import review, POLICY
from test_struck_text import page, URL


class QuotedCaptionRolesTest(unittest.TestCase):
    def test_native_quoted_caption_is_informational_and_v4_remains_exact(self):
        for body in ['<div><figcaption>«Краткая реплика» (c)</figcaption></div>',
                     '<figure><img src="image.png"><figcaption>«Краткая реплика»</figcaption></figure>']:
            with self.subTest(body=body):
                content = page(body); clean, meta = extract(content, URL)
                old = previous(content, URL, extracted_raw=clean.raw)
                new = review(content, URL, extracted_raw=clean.raw)
                self.assertEqual(old['status'], 'explicit-residue')
                self.assertEqual(new['status'], 'no-explicit-residue')
                self.assertEqual(new['policy'], POLICY)
                self.assertTrue(any(f['role'] == 'caption-quotation' and f['decision'] == 'informational'
                                    for f in new['findings']))
                self.assertEqual(previous(content, URL, extracted_raw=clean.raw), old)
                self.assertFalse(new['admitted'])

    def test_separate_photo_credit_still_blocks(self):
        content = page('<figcaption>«Краткая реплика»</figcaption>'
                       '<figure><img src="image.png"><figcaption>Фото: Борис Тестов</figcaption></figure>')
        raw = '«Краткая реплика»\nФото: Борис Тестов'
        new = review(content, URL, extracted_raw=raw)
        self.assertEqual(new['status'], 'explicit-residue')
        self.assertTrue(any(f['role'] == 'image-caption-residue' and f['decision'] == 'reject'
                            for f in new['findings']))

    def test_partial_quote_or_unsafe_caption_is_not_reclassified_by_keyword(self):
        for body in ['<figcaption>Источник: «Издание»</figcaption>',
                     '<figcaption>«Название» — Фото: Борис Тестов</figcaption>',
                     '<figcaption onclick="handler()">«Реплика»</figcaption>']:
            with self.subTest(body=body):
                content = page(body)
                raw = body[body.index('>') + 1:body.rindex('<')]
                self.assertEqual(review(content, URL, extracted_raw=raw)['status'], 'explicit-residue')

    def test_unknown_roles_and_byline_conflict_are_not_discarded(self):
        old = dict(policy='old', status='explicit-residue', admitted=False, findings=[
            dict(role='image-caption-residue', decision='reject', source_xpath='/html/body/div/figcaption'),
            dict(role='primary-byline-conflict', decision='hold'),
            dict(role='future-unrecognized-role', decision='reject')])
        content = page('<figcaption>«Реплика»</figcaption>')
        with patch('bench.residual_roles_v5.previous', return_value=old):
            new = review(content, URL, extracted_raw='«Реплика»')
        self.assertEqual(new['status'], 'explicit-residue')
        self.assertIn(old['findings'][1], new['findings'])
        self.assertIn(old['findings'][2], new['findings'])
        self.assertEqual(old['findings'][0]['decision'], 'reject')

    def test_empty_scope_retains_not_applicable(self):
        result = review('', URL, extracted_raw='')
        self.assertEqual(result['status'], 'not-applicable')
        self.assertFalse(result['admitted'])
