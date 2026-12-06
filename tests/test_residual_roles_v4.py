from copy import deepcopy
import unittest
from lxml import html

from bench.residual_roles_v3 import review as old_review
from bench.residual_roles_v4 import reclassify, review
from test_residual_roles_v2 import page, URL


class ArticleQuotationTests(unittest.TestCase):
    def test_explicit_foreign_speech_remains_in_article_and_old_policy_is_frozen(self):
        body = '<p>Наш подход другой. Иван Петров пояснил: «Сохраните резервную копию».</p>'
        content = page(body); raw = html.fromstring(body).text_content()
        old = old_review(content, URL, extracted_raw=raw, author='Мария Орлова')
        new = review(content, URL, extracted_raw=raw, author='Мария Орлова')
        self.assertEqual(old['status'], 'explicit-residue')
        self.assertEqual(new['status'], 'no-explicit-residue')
        self.assertEqual(new['findings'][0]['decision'], 'informational')
        self.assertFalse(new['admitted'])

    def test_unknown_speaker_and_organization_do_not_require_identity_resolution_for_a_quote(self):
        for body in [
            '<p>ORBIT сообщает: «Сохраните резервную копию».</p>',
            '<p>«Сохраните копию», — пояснил в комментарии газете Вестник представитель организации.</p>',
            '<blockquote>«Сохраните резервную копию». Иван Петров</blockquote>',
        ]:
            with self.subTest(body=body):
                raw = html.fromstring(body).text_content()
                self.assertEqual(review(page(body), URL, extracted_raw=raw)['status'], 'no-explicit-residue')

    def test_photo_caption_still_blocks_even_when_same_article_contains_a_quote(self):
        body = ('<p>Иван Петров пояснил: «Сохраните резервную копию».</p>'
                '<figure><img src="image.png"><figcaption>Источник: архив редакции</figcaption></figure>')
        raw = 'Иван Петров пояснил: «Сохраните резервную копию».\nИсточник: архив редакции'
        new = review(page(body), URL, extracted_raw=raw, author='Мария Орлова')
        self.assertEqual(new['status'], 'explicit-residue')
        self.assertIn('image-caption-residue', [f['role'] for f in new['findings']])
        self.assertIn('informational', [f['decision'] for f in new['findings']])

    def test_byline_conflict_and_unknown_roles_are_not_discarded(self):
        old = dict(policy='old', status='explicit-residue', findings=[
            dict(role='primary-byline-conflict', decision='hold'),
            dict(role='attributed-quotation-residue', decision='reject'),
        ], admitted=False)
        before = deepcopy(old)
        self.assertEqual(reclassify(old)['status'], 'review-required')
        self.assertEqual(old, before)
        old['findings'].append(dict(role='future-unrecognized-role', decision='reject'))
        self.assertEqual(reclassify(old)['status'], 'explicit-residue')

    def test_empty_or_unbound_scope_does_not_become_a_positive(self):
        self.assertEqual(review('', URL, extracted_raw='')['status'], 'not-applicable')
        self.assertFalse(review('', URL, extracted_raw='')['admitted'])


if __name__ == '__main__':
    unittest.main()
