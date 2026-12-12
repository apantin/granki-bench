"""Синтетические издательские роли; обычные цитаты и рецензии допустимы."""
import unittest

from bench.primary_text_type_v4 import review as previous
from bench.primary_text_type_v5 import POLICY, REJECT_STATUSES, review
from test_publication_body import zavtra
from test_primary_text_type_v4 import legacy

URL = 'https://zavtra.ru/example'
CREDIT = 'из новой книги Условного Автора «Устройство системы»'
BODY = '<p>Самостоятельный доступный основной текст.</p>'


class PrimaryTextV5Test(unittest.TestCase):
    def test_complete_primary_source_credit_has_bound_evidence(self):
        result = review(zavtra(BODY, CREDIT), URL)
        self.assertEqual(result['policy'], POLICY)
        self.assertEqual(result['status'], 'explicit-primary-book-excerpt')
        self.assertIn(result['status'], REJECT_STATUSES)
        self.assertEqual(result['markers'], ['bound-primary-book-source-subtitle'])
        self.assertEqual(result['evidence_xpath'], '/html/body/div/div/div[1]/div[2]')
        self.assertIn('title_xpath', result)
        self.assertFalse(result['admitted'])

    def test_source_forms_and_inline_formatting_do_not_require_length_thresholds(self):
        for credit in [CREDIT, 'Из книги Условного Автора "Тестовая книга"',
                       'Фрагмент из книги Условного Автора “Тестовая книга”',
                       'Отрывок из новой книги Условного Автора „Тестовая книга“',
                       CREDIT.replace('новой', '<span>новой</span>')]:
            for body in [BODY, BODY * 100]:
                with self.subTest(credit=credit, body_length=len(body)):
                    self.assertEqual(review(zavtra(body, credit), URL)['status'],
                                     'explicit-primary-book-excerpt')

    def test_ordinary_book_discussion_and_promises_are_not_source_credits(self):
        for lead in ['Рецензия: ' + CREDIT, CREDIT + ' — обсуждаем аргументы автора',
                     CREDIT + ' читатель узнает о работе системы',
                     'Из книги «Тестовая книга»', 'Из новой книги Условного Автора',
                     'Из новой книги Условного Автора «Незакрытые кавычки']:
            with self.subTest(lead=lead):
                source = zavtra(BODY, lead)
                self.assertEqual(review(source, URL), previous(source, URL) | dict(policy=POLICY))

    def test_book_discussion_before_the_quoted_phrase_is_not_a_named_source(self):
        for lead in ['Из новой книги мы узнали про «Устройство системы»',
                     'Из книги Вы узнаете про «Устройство системы»',
                     'Из книги автора мы узнали про «Устройство системы»']:
            with self.subTest(lead=lead):
                source = zavtra(BODY, lead)
                self.assertEqual(review(source, URL), previous(source, URL) | dict(policy=POLICY))

    def test_book_credit_inside_article_or_unbound_subtitle_does_not_type_whole_article(self):
        for source in [zavtra('<blockquote>' + CREDIT + '</blockquote>' + BODY),
                       zavtra('<p>' + CREDIT + '</p>' + BODY),
                       zavtra(BODY).replace('</body>', '<div class="header__anonse">' + CREDIT + '</div></body>'),
                       zavtra(BODY, CREDIT).replace('id="article__header"', 'id="other"'),
                       zavtra(BODY, CREDIT).replace('class="article__content"', 'class="other"'),
                       zavtra(BODY, CREDIT).replace('<div class="header__anonse">' + CREDIT + '</div>',
                                                   ('<div class="header__anonse">' + CREDIT + '</div>') * 2)]:
            with self.subTest(source=source):
                self.assertEqual(review(source, URL), previous(source, URL) | dict(policy=POLICY))

    def test_quote_code_and_hidden_source_credit_are_preserved(self):
        for wrapper in ['q', 'blockquote', 'pre', 'code', 'aside', 'nav', 'script', 'style', 'template']:
            source = zavtra(BODY, '<' + wrapper + '>' + CREDIT + '</' + wrapper + '>')
            with self.subTest(wrapper=wrapper):
                self.assertEqual(review(source, URL), previous(source, URL) | dict(policy=POLICY))
        for attr in ['hidden', 'aria-hidden="true"', 'style="display:none !important"',
                     'style="visibility:hidden"']:
            for source in [zavtra(BODY, CREDIT).replace('class="header__anonse"', 'class="header__anonse" ' + attr),
                           zavtra(BODY, '<span ' + attr + '>' + CREDIT + '</span>Обычная рецензия.')]:
                with self.subTest(attr=attr):
                    self.assertEqual(review(source, URL), previous(source, URL) | dict(policy=POLICY))

    def test_mixed_quoted_subtitle_and_other_publishers_do_not_supply_primary_credit(self):
        source = zavtra(BODY, '<q>Обсуждаем позицию автора</q>' + CREDIT)
        self.assertEqual(review(source, URL), previous(source, URL) | dict(policy=POLICY))
        for source, url in [(zavtra(BODY, CREDIT), 'https://example.org/post'),
                            ('<blockquote>' + zavtra(BODY, CREDIT) + '</blockquote>', URL)]:
            self.assertEqual(review(source, url), previous(source, url) | dict(policy=POLICY))

    def test_previous_nondefault_primary_statuses_are_preserved(self):
        url = 'https://journal.tinkoff.ru/example'
        self.assertEqual(review(legacy(), url), previous(legacy(), url) | dict(policy=POLICY))


if __name__ == '__main__':
    unittest.main()
