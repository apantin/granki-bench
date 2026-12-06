import unittest

from lxml import html

from bench.residual_roles_v3 import review as previous
from bench.residual_roles_v4 import POLICY, news_findings, review
from test_residual_roles_v2 import URL, page

LINE = 'Тестоград, 8 мая, 2020 /Инфолента ExampleWire/ -- Событие произошло.'


def check(body, *, raw=None, author='Мария Орлова', url=URL):
    source = page(body)
    value = html.fromstring(body).text_content() if raw is None else raw
    return review(source, url, extracted_raw=value, author=author)


class NewsDatelineTests(unittest.TestCase):
    def test_retained_primary_dateline_is_held_without_rewriting(self):
        result = check('<p>'+LINE+'</p>')
        self.assertEqual(result['status'], 'review-required')
        self.assertFalse(result['admitted'])
        finding = result['findings'][-1]
        self.assertEqual((finding['role'], finding['decision']), ('credited-news-dateline', 'hold'))
        self.assertEqual(finding['paragraph'], 0)
        self.assertNotIn('text', finding)

    def test_date_separators_dash_and_inline_markup(self):
        for value in [LINE.replace('мая,', 'мая').replace('--', '—'),
                      LINE.replace('Тестоград', 'НИЖНИЙ ТЕСТОГРАД').replace('--', '–'),
                      LINE.replace('Инфолента ExampleWire', '<em>Инфолента ExampleWire</em>'),
                      LINE.replace('8 мая', '8\u00a0мая')]:
            with self.subTest(value=value):
                self.assertEqual(check('<p>'+value+'</p>')['status'], 'review-required')

    def test_removed_or_partial_signature_does_not_bind(self):
        body = '<p>'+LINE+'</p>'
        for raw in ['Авторская проза.', LINE.replace('ExampleWire', 'OtherWire'),
                    LINE.replace('2020', '2021'), 'ExampleWire']:
            with self.subTest(raw=raw):
                self.assertEqual(check(body, raw=raw)['status'], 'no-explicit-residue')

    def test_code_ui_and_navigation_do_not_create_primary_role(self):
        for tag in ('pre', 'code', 'nav', 'aside', 'footer'):
            body = '<p>Собственная проза.</p><'+tag+'>'+LINE+'</'+tag+'>'
            with self.subTest(tag=tag):
                self.assertEqual(check(body)['status'], 'no-explicit-residue')

    def test_simulated_dateline_is_not_an_asserted_foreign_insert(self):
        for intro in ['Вымышленный пример:', 'Представим диалог:', 'Условный пример:']:
            self.assertEqual(check('<p>'+intro+'</p><p>'+LINE+'</p>')['status'], 'no-explicit-residue')

    def test_own_publisher_and_coauthor_credit_are_not_foreign_proof(self):
        for author in ['ExampleWire', 'Мария Орлова; ExampleWire']:
            self.assertEqual(check('<p>'+LINE+'</p>', author=author)['status'], 'no-explicit-residue')
        self.assertEqual(check('<p>'+LINE+'</p>', url='https://examplewire.org/post')['status'], 'no-explicit-residue')

    def test_unbound_duplicate_cannot_be_attributed_by_text_alone(self):
        self.assertEqual(check(('<p>'+LINE+'</p>')*2)['status'], 'no-explicit-residue')

    def test_plain_city_date_or_quoted_title_is_not_enough(self):
        for value in ['Тестоград, 8 мая 2020 года. Мой дневник.',
                      'В книге «Новости мира» описан город.',
                      'Нажмите /Сохранить/ -- и продолжайте.',
                      'В качестве строки используем '+LINE]:
            with self.subTest(value=value):
                self.assertEqual(check('<p>'+value+'</p>')['status'], 'no-explicit-residue')

    def test_previous_findings_are_preserved(self):
        body = '<p>Иван Петров сказал: «Сохраните копию».</p><p>'+LINE+'</p>'
        raw = html.fromstring(body).text_content()
        old = previous(page(body), URL, extracted_raw=raw, author='Мария Орлова')
        result = check(body)
        self.assertEqual(result['status'], 'explicit-residue')
        self.assertEqual(result['findings'][:-1], old['findings'])
        self.assertEqual(result['policy'], POLICY)

    def test_unchanged_control_and_empty_source_keep_previous_result(self):
        body = '<p>Автор сам объясняет метод.</p>'
        raw = html.fromstring(body).text_content()
        self.assertEqual(check(body), previous(page(body), URL, extracted_raw=raw, author='Мария Орлова') | dict(policy=POLICY))
        self.assertEqual(news_findings('', URL, extracted_raw=''), [])
        self.assertEqual(review('', URL, extracted_raw='')['status'], 'not-applicable')


if __name__ == '__main__':
    unittest.main()
