"""Только синтетические страницы: роль вопроса не выводится из темы и цитат."""
import unittest

from bench.primary_text_type_v3 import review as previous
from bench.primary_text_type_v4 import POLICY, REJECT_STATUSES, review
from test_primary_text_type_v3 import page, question

URL = 'https://journal.tinkoff.ru/example/'
LEADING = '<div class="highlight"><p>Как решить конкретную ситуацию?</p><p>Читатель</p></div>'
ANSWER = '<p>Редакция подробно объясняет варианты решения и приводит собственные выводы.</p>'


def legacy(body=LEADING + ANSWER):
    return page(body).replace('<article>', '<article class="article article--enquery">')


class PrimaryTextV4Test(unittest.TestCase):
    def test_explicit_native_role_with_bound_evidence(self):
        result = review(legacy(), URL)
        self.assertEqual(result['policy'], POLICY)
        self.assertEqual(result['status'], 'explicit-primary-reader-question')
        self.assertIn(result['status'], REJECT_STATUSES)
        self.assertEqual(result['markers'], ['bound-legacy-enquery-leading-question'])
        self.assertEqual(result['evidence_xpath'], '/html/body/article/div/div')
        self.assertIn('title_xpath', result)
        self.assertFalse(result['admitted'])
        self.assertNotEqual(previous(legacy(), URL)['status'], result['status'])

    def test_signature_and_answer_length_do_not_define_primary_type(self):
        for leading in [LEADING, '<div class="highlight"><p>Как поступить?</p></div>',
                        '<div class="highlight"><p>Первый вопрос?</p><p>И второй вопрос?</p></div>']:
            for answer in ['', ANSWER, ANSWER * 100]:
                with self.subTest(leading=leading, length=len(answer)):
                    self.assertEqual(review(legacy(leading + answer), URL)['status'],
                                     'explicit-primary-reader-question')

    def test_title_or_leading_quotation_does_not_type_an_authored_article(self):
        for source in [page(LEADING + ANSWER), page(ANSWER),
                       legacy('<blockquote>' + LEADING + '</blockquote>' + ANSWER),
                       legacy('<pre>' + LEADING + '</pre>' + ANSWER),
                       legacy('<aside>' + LEADING + '</aside>' + ANSWER),
                       legacy(ANSWER + LEADING), legacy('Авторское введение.' + LEADING),
                       legacy('<div class="highlight"><p>Обычное утверждение.</p></div>' + ANSWER)]:
            with self.subTest(source=source):
                self.assertEqual(review(source, URL), previous(source, URL) | dict(policy=POLICY))

    def test_hidden_or_quoted_question_mark_is_not_visible_native_evidence(self):
        for wrapper in ['q', 'blockquote', 'pre', 'code', 'aside', 'script', 'style', 'template']:
            source = legacy('<div class="highlight"><p>Введение.</p><' + wrapper +
                            '>Как поступить?</' + wrapper + '></div>' + ANSWER)
            with self.subTest(wrapper=wrapper):
                self.assertNotEqual(review(source, URL)['status'], 'explicit-primary-reader-question')
        for attribute in ['hidden', 'aria-hidden="true"', 'style="display:none !important"',
                          'style="visibility:hidden"']:
            for source in [legacy(LEADING.replace('class="highlight"', 'class="highlight" ' + attribute) + ANSWER),
                           legacy('<div class="highlight"><p ' + attribute + '>Скрытый вопрос?</p><p>Введение.</p></div>' + ANSWER),
                           legacy().replace('<article class=', '<article ' + attribute + ' class=')]:
                with self.subTest(attribute=attribute, source=source):
                    self.assertNotEqual(review(source, URL)['status'], 'explicit-primary-reader-question')

    def test_visible_tail_after_inline_quote_remains_a_visible_question(self):
        source = legacy('<div class="highlight"><p>Указано <q>условие</q>. Как поступить?</p></div>' + ANSWER)
        self.assertEqual(review(source, URL)['status'], 'explicit-primary-reader-question')

    def test_only_same_bound_publisher_article_supplies_the_role(self):
        for source, url in [(legacy(), 'https://example.org/example/'),
                            (legacy().replace('article-header', 'other-header'), URL),
                            (legacy().replace('article-body', 'other-body'), URL),
                            (legacy() + '<h1>Второй заголовок</h1>', URL),
                            ('<blockquote>' + legacy() + '</blockquote>', URL),
                            (page(LEADING + ANSWER) + '<aside><article class="article--enquery"></article></aside>', URL)]:
            with self.subTest(source=source, url=url):
                self.assertNotEqual(review(source, url)['status'], 'explicit-primary-reader-question')

    def test_old_nondefault_statuses_are_preserved(self):
        for source in [page(question()),
                       page(ANSWER, '<h3 class="article-header__subtitle">Вопрос читателя Т—Ж</h3>')]:
            self.assertEqual(review(source, URL), previous(source, URL) | dict(policy=POLICY))


if __name__ == '__main__':
    unittest.main()
