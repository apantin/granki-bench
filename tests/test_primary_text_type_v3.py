"""Искусственные структуры, без фрагментов реальных публикаций."""
import unittest
from bench.primary_text_type import review as v1
from bench.primary_text_type_v2 import review as v2
from bench.primary_text_type_v3 import POLICY, review
from test_publication_body import xakep

URL='https://journal.tinkoff.ru/example/'


def page(body,lead='',heading='Как устроена система?'):
    return '<article><header class="article-header"><h1>'+heading+'</h1>'+lead+'</header><div class="article-body">'+body+'</div></article>'


def question(label='Аноним спросил в Сообществе Т—Ж'):
    return '<div class="highlight"><div class="with-aside">'+label+'</div><p>Как решить мою ситуацию?</p></div><p>Ответ редакции с объяснением.</p>'


class PrimaryTextV3Test(unittest.TestCase):
    def test_explicit_primary_community_question_with_native_evidence(self):
        for label in ['Аноним спросил в Сообществе Т—Ж','Условная Читательница спросила в Сообществе Т—Ж 01.01.2020']:
            result=review(page(question(label)),URL)
            self.assertEqual(result['policy'],POLICY)
            self.assertEqual(result['status'],'explicit-primary-reader-question')
            self.assertIn('evidence_xpath',result);self.assertFalse(result['admitted'])

    def test_known_ask_route_requires_primary_question_layout(self):
        result=review(page('<div class="highlight"><p>Как решить мою ситуацию?</p></div><p>Ответ.</p>'),URL.replace('/example/','/ask/example/'))
        self.assertEqual(result['status'],'explicit-primary-reader-question')
        for body in ['<p>Самостоятельный разбор?</p>', '<div class="highlight"><p>Краткое утверждение.</p></div>']:
            self.assertNotEqual(review(page(body),URL.replace('/example/','/ask/example/'))['status'],'explicit-primary-reader-question')

    def test_header_subtitle_can_explicitly_type_the_bound_article(self):
        source=page('<p>Моя ситуация и ответ.</p>','<h3 class="article-header__subtitle">Вопрос читателя Т—Ж</h3>')
        self.assertEqual(review(source,URL)['status'],'explicit-primary-reader-question')

    def test_rhetorical_title_quoted_or_later_question_does_not_type_article(self):
        for body in ['<p>Самостоятельный разбор.</p>', '<blockquote>'+question()+'</blockquote><p>Разбор.</p>',
                     '<p>Самостоятельное введение.</p>'+question(), '<pre>'+question()+'</pre>', '<aside>'+question()+'</aside>']:
            with self.subTest(body=body):
                self.assertNotEqual(review(page(body),URL)['status'],'explicit-primary-reader-question')

    def test_unrelated_or_ambiguous_header_is_not_a_primary_marker(self):
        source=page(question())
        for bad in [source.replace('article-header','other-header'),source+'<h1>Другой заголовок</h1>',
                    '<aside>'+source+'</aside>',source.replace('article-body','unknown-body')]:
            with self.subTest(source=bad):
                self.assertNotEqual(review(bad,URL)['status'],'explicit-primary-reader-question')
        self.assertNotEqual(review(source,'https://example.org/article')['status'],'explicit-primary-reader-question')

    def test_hidden_primary_markers_never_type_the_visible_article(self):
        for attribute in ['hidden','aria-hidden="true"','style="display: none !important"','style="visibility:hidden"']:
            with self.subTest(attribute=attribute):
                source=page(question().replace('class="highlight"','class="highlight" '+attribute))
                self.assertNotEqual(review(source,URL)['status'],'explicit-primary-reader-question')
                source=page('<p>Авторская статья.</p>',f'<h3 class="article-header__subtitle" {attribute}>Вопрос читателя Т—Ж</h3>')
                self.assertNotEqual(review(source,URL)['status'],'explicit-primary-reader-question')

    def test_numbered_primary_faq_requires_bound_headline(self):
        head='<div class="bdaia-post-style7-head"><header class="bdaia-post-header"><h1 class="post-title entry-title">FAQ #12. Вопросы о системе</h1></header></div>'
        result=review(xakep('<p>Первый вопрос и ответ.</p>',head),'https://xakep.ru/example/')
        self.assertEqual(result['status'],'explicit-primary-faq')
        self.assertIn('title_xpath',result)
        for wrapper in ['blockquote','aside','pre','code']:
            source='<'+wrapper+'>'+xakep('<p>Вопрос и ответ.</p>',head)+'</'+wrapper+'>'
            self.assertNotEqual(review(source,'https://xakep.ru/example/')['status'],'explicit-primary-faq')

    def test_faq_section_quotation_sidebar_and_normal_title_are_preserved(self):
        for body in ['<h2>FAQ #12. Вопросы</h2><p>Объяснение.</p>', '<blockquote><h1>FAQ #12. Вопросы</h1></blockquote><p>Разбор.</p>', '<p>Мы обсудим FAQ #12.</p>']:
            self.assertNotEqual(review(xakep(body),'https://xakep.ru/example/')['status'],'explicit-primary-faq')
        source=xakep('<p>Разбор.</p>').replace('</body>','<aside><h1 class="post-title entry-title">FAQ #12. Вопросы</h1></aside></body>')
        self.assertNotEqual(review(source,'https://xakep.ru/example/')['status'],'explicit-primary-faq')

    def test_old_policies_and_authored_material_stay_unchanged(self):
        source=page(question());old1=v1(source,URL);old2=v2(source,URL)
        self.assertEqual(review(source,URL)['status'],'explicit-primary-reader-question')
        self.assertEqual(v1(source,URL),old1);self.assertEqual(v2(source,URL),old2)
        regular=page('<p>Самостоятельный разбор.</p>')
        self.assertEqual(review(regular,URL),v2(regular,URL)|dict(policy=POLICY))


if __name__=='__main__':unittest.main()
