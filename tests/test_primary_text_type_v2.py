import unittest

from bench.primary_text_type import review as legacy
from bench.primary_text_type_v2 import POLICY, review

URL = 'https://sample.blogspot.com/2020/01/post.html'


def page(body, title='Авторский рассказ', outside='', nested=''):
    return ('<html><body><h1>Название всего дневника</h1>'+outside+
            '<div class="post"><h3 class="post-title entry-title">'+title+'</h3>'+
            '<div class="post-body entry-content" itemprop="articleBody">'+body+nested+
            '</div></div></body></html>')


RULES = ('<p>Правила выплаты дополнительного вознаграждения</p>'
         '<p>1. Настоящие Правила определяют порядок выплаты в соответствии '
         'с Федеральным законом о вознаграждении.</p>'
         '<p>2. Размер устанавливается на основании настоящих Правил.</p>')
CHALLENGE = ('<p>Приглашаем участников проекта.</p>'
             '<p>Разместите баннер проекта в своём блоге.</p>'
             '<p>Среди всех участников мы разыграем приз.</p>')


class PrimaryTextV2Test(unittest.TestCase):
    def check(self, source, expected):
        value = review(source, URL)
        self.assertEqual(value['policy'], POLICY)
        self.assertEqual(value['status'], expected)
        self.assertFalse(value['admitted'])
        return value

    def test_native_post_title_and_normative_opening(self):
        value = self.check(page(RULES, 'Порядок выплаты вознаграждения'), 'explicit-primary-regulation')
        self.assertIn('title_xpath', value)

    def test_legal_explanation_and_quoted_rules_are_not_primary_regulation(self):
        for title, body in [
            ('Как разобраться в правилах выплат', RULES),
            ('Порядок выплаты: мой разбор', '<p>Объясню, как применять эти нормы.</p>'+RULES),
            ('Правила выплаты', '<blockquote>'+RULES+'</blockquote><p>Теперь мой комментарий.</p>'),
            ('Правила игры', '<p>Правила игры</p><p>1. Настоящие Правила определяют порядок ходов.</p>'),
        ]:
            with self.subTest(title=title, body=body):
                self.check(page(body, title), 'no-explicit-marker')

    def test_challenge_requires_promotion_award_and_participants(self):
        self.check(page(CHALLENGE, 'АНОНС! Творческий проект'), 'explicit-promotional-challenge')
        self.check(page(CHALLENGE, 'Тематическое задание «Круги»'), 'explicit-promotional-challenge')
        self.check(page(CHALLENGE.replace('Разместите баннер проекта в своём блоге.',
                                         'Напишите пост в своём блоге с описанием и баннером задания.'),
                        'Задание «Круги»'), 'explicit-promotional-challenge')
        for body in [CHALLENGE.replace('Разместите баннер проекта в своём блоге.', ''),
                     CHALLENGE.replace('Среди всех участников мы разыграем приз.', ''),
                     '<p>Разместите баннер. Будет приз.</p>']:
            with self.subTest(body=body):
                self.check(page(body, 'Задание «Круги»'), 'no-explicit-marker')

    def test_participation_report_and_tutorial_are_not_announcement(self):
        for title in ['Моя работа для задания', 'Мастер-класс: собираем открытку']:
            self.check(page('<p>Мой самостоятельный разбор.</p>'+CHALLENGE, title), 'no-explicit-marker')

    def test_foreign_and_service_scopes_do_not_type_whole_post(self):
        for wrapper in ['blockquote', 'q', 'pre', 'code', 'aside', 'nav', 'script', 'style']:
            with self.subTest(wrapper=wrapper):
                self.check(page('<p>Мой разбор чужого анонса.</p>'+f'<{wrapper}>{CHALLENGE}</{wrapper}>',
                                'Задание: разбор примера'), 'no-explicit-marker')

    def test_outside_banner_and_site_title_do_not_trigger(self):
        self.check(page('<p>Самостоятельный рассказ.</p>', 'Анонс выставки', outside=CHALLENGE), 'no-explicit-marker')
        self.check(page(CHALLENGE, 'Мой рассказ').replace('Название всего дневника', 'АНОНС!'), 'no-explicit-marker')

    def test_ambiguous_or_nested_post_is_not_classified(self):
        source=page(CHALLENGE, 'АНОНС! Проект')
        self.check(source.replace('</body>', source+'</body>'), 'not-applicable')
        self.check(page(CHALLENGE, 'АНОНС! Проект', nested='<div class="post">Другой пост</div>'), 'not-applicable')
        self.check(source.replace('post-title entry-title', 'unknown-title'), 'not-applicable')

    def test_legacy_policy_results_remain_unchanged(self):
        source=page(CHALLENGE, 'АНОНС! Проект')
        before=legacy(source, URL)
        self.check(source, 'explicit-promotional-challenge')
        self.assertEqual(legacy(source, URL), before)
        self.assertEqual(before['status'], 'no-explicit-marker')

    def test_existing_translation_and_webinar_statuses_are_retained(self):
        from test_primary_text_type import page as generic_page, CREDIT, OUTLINE, TITLE
        for source in [generic_page('<p>Начало.</p>'+CREDIT), generic_page(OUTLINE,TITLE)]:
            old=legacy(source,'https://example.org/article')
            new=review(source,'https://example.org/article')
            self.assertEqual(new, old | dict(policy=POLICY))


if __name__ == '__main__':
    unittest.main()
