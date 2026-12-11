"""Синтетические служебные роли, сохранность происхождения и речи комментариев."""
import unittest
from unittest.mock import patch

from bench.candidates.norm_extraction import extract, recover, _extract_context
from bench.candidates.native_service_repairs import recover as repair_services
from bench.candidates.caption_tables import extract as previous
from test_publication_body import xakep

X = 'https://xakep.ru/example'
L = 'https://www.liveinternet.ru/users/example/post11/'
J = 'https://example.livejournal.com/example'


def generic(body, role='article-content', author=True):
    head = '<meta name="author" content="Автор Примеров">' if author else ''
    return '<html><head>' + head + '</head><body><h1>Свой заголовок</h1><div class="' + role + '"><p>До вставки.</p>' + body + '</div></body></html>'


def course_card():
    return ('<div class="bytheway" data-img="/upload/img/course.png"><span>Издатель обучает новой профессии. Действует скидка.</span>'
            '<a class="btwred" href="https://edu.texterra.ru/online/">Подробнее</a></div>')


def sponsor():
    return ('<div class="panel info"><div class="info-inner"><h4>info</h4>'
            '<p>Пол\u00adный текст этой статьи доступен без подписки благодаря спонсору — компании '
            '<a href="https://cloud.example.test/" rel="nofollow">Пример</a>. Пример предлагает серверы '
            '<a href="https://cloud.example.test/" rel="nofollow">VPS</a> для любых задач.</p></div></div>')


def promotion():
    return ('<div class="panel default"><h3>Как освоить профессию</h3>'
            '<p>Эта статья подготовлена по материалам урока курса, который доступен на платформе '
            '<a href="https://learn.example.test/">learn.example.test</a>. Авторы курса — сотрудники лаборатории, '
            'которые объясняют методы анализа. Все, что нужно знать заранее, — базовая математика. Запишитесь сегодня!</p>'
            '<p><b>Используйте промокод <code>Example</code>, чтобы получить 25% скидку. Код действует до первого мая.</b></p></div>')


def editorial():
    return ('<div class="panel default"><h4>Присылайте задачи редакции!</h4>'
            '<p>Мы бесплатно публикуем ваши материалы. Шлите на editor&#64;example.test.</p></div>')


def comments():
    return ('<ul><li id="comment-11"><div id="div-comment-11"><div><cite>Участник</cite></div>'
            '<div><a href="https://origin.example.test/#comment-11">01/02/2020 в 12:00</a></div>'
            '<div id="q-11"><p>Точный текст комментария.</p></div>'
            '<p><a title="Click here or select text to quote comment">[Цитировать]</a></p>'
            '<div><a href="//www.liveinternet.ru/journal_proc.php?action=redirect&amp;url=https://origin.example.test/?replytocom=11#respond" rel="nofollow">Ответить</a></div>'
            '</div></li></ul>')


class NativeServiceRepairsTest(unittest.TestCase):
    def test_terminal_feedback_removed_but_prose_and_primary_metadata_kept(self):
        url = 'https://snob.ru/example'
        source = generic('<p>Авторский вывод.</p><p>Обратная связь: contact&#64;example.test</p>')
        old, before = previous(source, url);clean, meta = extract(source, url)
        self.assertIn('Авторский вывод.', clean.raw)
        self.assertNotIn('Обратная связь:', clean.raw)
        self.assertEqual(meta['removed_native_feedback_lines'], 1)
        for k in ('title','author','author_method','date','extraction_method'):
            self.assertEqual(meta.get(k), before.get(k))
        self.assertEqual(previous(source, url), (old, before))

    def test_feedback_inside_quote_example_or_before_more_prose_untouched(self):
        url = 'https://snob.ru/example'
        for body in ['<blockquote><p>Обратная связь: contact&#64;example.test</p></blockquote>',
                     '<p>Пример строки.</p><p>Обратная связь: contact&#64;example.test</p>',
                     '<p>Обратная связь: contact&#64;example.test</p><p>Продолжение.</p>']:
            with self.subTest(body=body):
                source=generic(body);self.assertEqual(extract(source,url)[0],previous(source,url)[0])

    def test_own_publisher_training_card_removed_with_surrounding_context(self):
        url='https://texterra.ru/blog/example';source=generic(course_card()+'<p>Следующий шаг.</p><pre>x=1</pre>')
        old,_=previous(source,url);clean,meta=extract(source,url)
        self.assertNotIn('Подробнее',clean.raw);self.assertIn('Следующий шаг.',clean.raw)
        self.assertEqual(clean.code_blocks,old.code_blocks);self.assertEqual(meta['removed_native_course_cards'],1)
        self.assertEqual(meta['unresolved_native_service_repairs'],0)

    def test_quotation_unknown_target_hidden_or_nonpromotion_card_untouched(self):
        url='https://texterra.ru/blog/example'
        for body in ['<blockquote>'+course_card()+'</blockquote>',course_card().replace('edu.texterra.ru','elsewhere.test'),
                     course_card().replace('class="bytheway"','class="bytheway" hidden'),
                     course_card().replace('Действует скидка.','Полезное объяснение.')]:
            with self.subTest(body=body):
                source=generic(body);self.assertEqual(extract(source,url)[0],previous(source,url)[0])

    def test_photo_credit_line_requires_native_photo_and_separate_breaks(self):
        credit='Агентство Примера © Анна Примерова'
        source='<html><body><h1>Статья</h1><article class="b-singlepost-body entry-content e-content"><p>Проза.</p><a href="/image"><img src="image.png"></a><br><br><i>'+credit+'</i><br><p>Продолжение.</p></article></body></html>'
        clean,meta=extract(source,J)
        self.assertNotIn(credit,clean.raw);self.assertIn('Продолжение.',clean.raw)
        self.assertEqual(meta['removed_native_photo_credits'],1)
        for value in [source.replace('<a href="/image"><img src="image.png"></a>','<p>Обсуждение символа.</p>'),
                      source.replace('<i>','<i hidden>'),source.replace('</i><br>','</i>Авторская фраза.<br>')]:
            self.assertEqual(extract(value,J)[0],previous(value,J)[0])

    def test_comment_controls_removed_and_speech_name_time_preserved(self):
        source=generic(comments(),role='MESS');old,_=previous(source,L);clean,meta=extract(source,L)
        for text in ['Участник','01/02/2020 в 12:00','Точный текст комментария.']:
            self.assertIn(text,clean.raw)
        self.assertNotIn('[Цитировать]',clean.raw);self.assertNotIn('Ответить',clean.raw)
        self.assertEqual(meta['removed_native_comment_actions'],2)
        self.assertEqual(meta['unresolved_native_service_repairs'],0)
        self.assertEqual(clean.code_blocks,old.code_blocks)

    def test_generic_reply_word_mismatched_component_and_wrong_action_preserved(self):
        for body in ['<p>Ответить на вопрос можно позже.</p>',comments().replace('id="comment-11"','id="comment-22"'),
                     comments().replace('replytocom=11','replytocom=22').replace('title="Click here or select text to quote comment"','title="Другой элемент"')]:
            with self.subTest(body=body):
                source=generic(body,role='MESS');self.assertEqual(extract(source,L)[0],previous(source,L)[0])

    def test_bookmark_action_removed_without_removing_published_date(self):
        body='<section><time>Дата публикации</time> | <span><a href="//www.liveinternet.ru/journal_proc.php?action=redirect&amp;url=https://origin.example.test/?wpfpaction=add&amp;postid=123" rel="nofollow">Добавить в закладки</a></span> | </section><p>Авторский текст.</p>'
        source=generic(body,role='MESS');clean,meta=extract(source,L)
        self.assertIn('Дата публикации',clean.raw);self.assertNotIn('Добавить в закладки',clean.raw)
        self.assertEqual(meta['removed_native_bookmark_actions'],1)

    def test_sponsor_panel_soft_hyphens_and_code_preserved(self):
        source=xakep('<p>Техническое объяснение.</p>'+sponsor()+'<p>Продолжение.</p><pre>x=1</pre>')
        old,_=previous(source,X);clean,meta=extract(source,X)
        self.assertNotIn('спонсору',clean.norm);self.assertNotIn('#### info',clean.raw)
        self.assertIn('Техническое объяснение.',clean.raw);self.assertIn('Продолжение.',clean.raw)
        self.assertEqual(meta['removed_native_sponsor_panels'],1)
        self.assertEqual(meta['unresolved_native_service_repairs'],0)
        self.assertEqual(clean.code_blocks,old.code_blocks)

    def test_info_about_sponsors_in_prose_or_quoted_panel_not_deleted(self):
        for body in ['<p>Этот текст рассказывает о спонсорах проектов.</p>',
                     '<blockquote>'+sponsor()+'</blockquote>',sponsor().replace('rel="nofollow"','rel="author"')]:
            with self.subTest(body=body):
                source=xakep(body);self.assertEqual(extract(source,X)[0],previous(source,X)[0])

    def test_course_promotion_trim_keeps_complete_source_and_author_disclosure(self):
        source=xakep('<p>Объяснение метода.</p>'+promotion());clean,meta=extract(source,X)
        self.assertIn('Эта статья подготовлена по материалам урока курса',clean.raw)
        self.assertIn('learn.example.test. Авторы курса — сотрудники лаборатории, которые объясняют методы анализа.',clean.raw)
        self.assertNotIn('промокод',clean.raw);self.assertNotIn('25%',clean.raw)
        self.assertNotIn('Запишитесь',clean.raw);self.assertNotIn('Как освоить профессию',clean.raw)
        self.assertEqual(meta['trimmed_native_course_promotions'],1)
        self.assertEqual(meta['unresolved_native_service_repairs'],0)

    def test_unknown_course_origin_technical_details_and_missing_coupon_preserved(self):
        for body in [promotion().replace('Авторы курса','По результатам замера'),
                     promotion().replace('Код действует до','Условия описаны для'),
                     promotion().replace('</div>','<p>Технический результат.</p></div>')]:
            with self.subTest(body=body):
                source=xakep(body);self.assertEqual(extract(source,X)[0],previous(source,X)[0])

    def test_editorial_submission_call_is_only_terminal_panel(self):
        source=xakep('<p>Пятая задача.</p>'+editorial());clean,meta=extract(source,X)
        self.assertIn('Пятая задача.',clean.raw);self.assertNotIn('Присылайте',clean.raw)
        self.assertEqual(meta['removed_native_editorial_calls'],1)
        for body in [editorial()+'<p>Продолжение рассуждения.</p>','<blockquote>'+editorial()+'</blockquote>']:
            source=xakep(body);self.assertEqual(extract(source,X)[0],previous(source,X)[0])

    def test_authored_subscription_story_is_kept_and_failure_rolls_back(self):
        url='https://example.blogspot.com/example';source=generic('<p>Я сделала игру. Подписаться на журнал можно тут. Это часть рассказа о моей работе.</p>',role='entry-content')
        self.assertEqual(extract(source,url)[0],previous(source,url)[0])
        source=xakep(sponsor());before,metadata=_extract_context(source,X)
        clean,meta=repair_services(source,X,before,metadata,extractor=lambda *args:(before,metadata))
        self.assertEqual(clean,before);self.assertEqual(meta['removed_native_sponsor_panels'],0)
        self.assertEqual(meta['unresolved_native_service_repairs'],1)
        with self.assertRaises(ValueError):
            repair_services(source,X,before,metadata|{'clean_version':'wrong'},extractor=_extract_context)


if __name__=='__main__':unittest.main()
