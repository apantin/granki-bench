"""Рамка всей публикации требует проверки; обычные цитаты допустимы."""
import unittest
from bench.primary_text_type_v5 import review as previous
from bench.primary_text_type_v6 import POLICY, HOLD_STATUSES, REJECT_STATUSES, review
from test_publication_body import xakep, zavtra

LJ='https://writer.livejournal.com/42.html'
LI='https://liveinternet.ru/users/writer/post42/'
SNOB='https://snob.ru/profile/1/blog/77/'
XAKEP='https://xakep.ru/example'
LETTER='&gt; Это пересланное письмо о поездке.<br>&gt; Здесь его продолжение.<br>P.S. Такое письмо пришло мне по почте.'
BOOK=('<p>Рекомендую <a href="https://library.example.test/book">книгу</a>.</p>'
      '<p>Далее фрагмент из этой книги.</p><p>Условный текст автора книги.</p>')
REPORT=('<p>Об этом стало известно ABC из опубликованного отчёта.</p><p>Текст сообщения.</p>'
        '<a href="https://abc.example.test/report">Подробнее здесь</a>')
FOOTER='<p>Источник: <a href="https://paper.example.test/interview">Интервью</a></p>'
EVENT=('<p>Специалисты расскажут участникам конференции о возможностях системы:</p>'
       '<ul><li>проектировать интерфейс;</li><li>проверять программы.</li></ul>'
       '<p>Эксперты ответят на вопросы слушателей.</p>'
       '<p>Регистрация участников на <a href="https://events.example.test/tour">сайте</a>. Участие бесплатное.</p>')
SALE=('<div>Редакция и издательство представляют новую книгу.'
      '<a href="https://books.example.test/book">Книга о системах</a></div>'
      '<p>Прочитав книгу, ты узнаешь:</p><ul><li>как устроены системы;</li></ul>'
      '<h4>Скидка читателям!</h4><p>Скидка по промокоду DEMO на сайте издателя.</p><p>Книга уже в продаже!</p>')


def lj(body,title='Условная публикация'):
    return ('<html><body><article class="b-singlepost"><h1>'+title+'</h1>'
            '<article class="b-singlepost-body entry-content">'+body+'</article></article></body></html>')


def li(body):
    return ('<html><body><div class="CONBL" id="post42"><h1 class="ZAG">История письма</h1>'
            '<div class="MESS">'+body+'</div></div></body></html>')


def snob(body,title='Цитата'):
    return ('<html><body><article data-article="77" class="blogEntryBody" id="entry_body_77">'
            '<hgroup><h1>'+title+'</h1></hgroup><div data-sharer="1" class="text content">'
            +body+'</div></article></body></html>')


def publisher(body,title):
    return xakep(body).replace('Основной заголовок',title)


class PrimaryTextV6Test(unittest.TestCase):
    def held(self,source,url,marker):
        value=review(source,url)
        self.assertIn(value['status'],HOLD_STATUSES);self.assertNotIn(value['status'],REJECT_STATUSES)
        self.assertIn(marker,value['markers']);self.assertTrue(value['requires_review'])
        self.assertIsNone(value['quality_decision']);self.assertFalse(value['admitted'])
        self.assertTrue(value['evidence_xpath'])

    def unchanged(self,source,url):
        self.assertEqual(review(source,url),previous(source,url)|dict(policy=POLICY))

    def test_primary_forwarded_letter_needs_review_but_own_account_does_not(self):
        self.held(li(LETTER),LI,'forwarded-letter-frame')
        for body in ['Сегодня разбираю письмо.<br>'+LETTER,LETTER+'<p>Теперь мои выводы.</p>',
                     '<blockquote>'+LETTER+'</blockquote><p>Мой ответ.</p>']:
            with self.subTest(body=body):self.unchanged(li(body),LI)

    def test_explicit_book_curation_needs_review_but_book_discussion_is_allowed(self):
        self.held(lj(BOOK,'Книжный фрагмент (Ц)'),LJ,'book-curation-frame')
        for body,title in [(BOOK,'Обзор аргументов книги'),
                           ('<blockquote>'+BOOK+'</blockquote><p>Разбор.</p>','Книжный фрагмент (Ц)'),
                           (BOOK,'Рецензия')]:
            with self.subTest(title=title):self.unchanged(lj(body,title),LJ)

    def test_reporting_requires_matching_publisher_and_terminal_source(self):
        self.held(lj(REPORT),LJ,'external-reporting-frame')
        for body in [REPORT.replace('abc.example.test','other.example.test'),
                     REPORT+'<p>Теперь собственный разбор.</p>',
                     '<blockquote>Об этом стало известно ABC из отчёта.</blockquote><p>Наш анализ.</p>'
                     '<a href="https://abc.example.test/report">Подробнее здесь</a>',
                     REPORT.replace('Об этом стало известно ABC','Мы получили собственные результаты')]:
            with self.subTest(body=body):self.unchanged(lj(body),LJ)

    def test_whole_quote_with_typed_source_footer_requires_origin_review(self):
        for footer in [FOOTER,'<p>Источник:</p><p><a href="https://paper.example.test/interview">Интервью</a></p>']:
            with self.subTest(footer=footer):self.held(snob('<p>"Ответ собеседника целиком."</p>'+footer),SNOB,'whole-quotation-post-frame')

    def test_ordinary_long_quotes_and_own_commentary_are_allowed(self):
        for body in ['<p>Мой разбор.</p><p>"Ответ."</p>',
                     '<p>"Ответ." Собственное объяснение. "Другой ответ."</p>',
                     '<p>"Ответ."</p><p>Мой вывод.</p>',
                     '<blockquote>Ответ.</blockquote><p>Объяснение.</p>']:
            with self.subTest(body=body):self.unchanged(snob(body+FOOTER),SNOB)
        self.unchanged(snob('<p>"Ответ."</p>'+FOOTER,'Разбор беседы'),SNOB)

    def test_untyped_link_and_quoted_source_footer_cannot_type_the_post(self):
        for footer in ['<p><a href="https://paper.example.test/interview">Интервью</a></p>',
                       '<blockquote>'+FOOTER+'</blockquote>']:
            with self.subTest(footer=footer):self.unchanged(snob('<p>"Ответ."</p>'+footer),SNOB)

    def test_event_program_registration_is_a_review_hold(self):
        self.held(publisher(EVENT,'Компания проводит технический тур'),XAKEP,'event-program-registration-frame')

    def test_event_mentions_and_independent_explanations_are_allowed(self):
        for body in [EVENT+'<p>Мы испытали систему и объясняем результаты.</p>',
                     'Собственный вывод за пределами программы.'+EVENT,EVENT+'<pre>print(1)</pre>',
                     '<blockquote>'+EVENT+'</blockquote><p>Разбор выступлений.</p>']:
            with self.subTest(body=body):self.unchanged(publisher(body,'Компания проводит технический тур'),XAKEP)
        self.unchanged(publisher(EVENT,'Разбор работы системы'),XAKEP)

    def test_book_sale_framing_is_review_not_quality_rejection(self):
        self.held(publisher(SALE,'Новая книга об устройстве систем'),XAKEP,'book-sale-announcement-frame')

    def test_product_mentions_discounts_and_actual_book_analysis_are_allowed(self):
        for body,title in [(SALE,'Как устроены системы'),
                           (SALE+'<h2>Разбор примеров</h2><p>Сопоставим доводы.</p>','Новая книга об устройстве систем'),
                           (SALE+'<pre>print(1)</pre>','Новая книга об устройстве систем'),
                           ('<blockquote>'+SALE+'</blockquote><p>Обсудим ошибки.</p>','Новая книга об устройстве систем')]:
            with self.subTest(body=body,title=title):self.unchanged(publisher(body,title),XAKEP)

    def test_hidden_and_code_origin_markers_do_not_supply_evidence(self):
        for wrapper in ['blockquote','q','pre','code','aside','nav','script','style','template']:
            with self.subTest(wrapper=wrapper):self.unchanged(lj('<'+wrapper+'>'+BOOK+'</'+wrapper+'>','Книжный фрагмент (Ц)'),LJ)
        for attr in ['hidden','aria-hidden="true"','style="display:none"']:
            with self.subTest(attr=attr):self.unchanged(lj('<div '+attr+'>'+BOOK+'</div>','Книжный фрагмент (Ц)'),LJ)

    def test_native_scope_and_title_must_match_publication(self):
        self.unchanged(li(LETTER),LI.replace('post42','post43'))
        self.unchanged(lj(BOOK,'Книжный фрагмент (Ц)').replace('<h1>Книжный фрагмент (Ц)</h1>','')
                       .replace('<body>','<body><h1>Книжный фрагмент (Ц)</h1>'),LJ)
        source=snob('<p>"Ответ."</p>'+FOOTER)
        self.unchanged(source,SNOB.replace('/77/','/78/'))
        self.unchanged(source.replace('<hgroup><h1>Цитата</h1></hgroup>','').replace('<body>','<body><h1>Цитата</h1>'),SNOB)
        self.unchanged(publisher(EVENT,'Компания проводит технический тур').replace('bdaia-post-header','other-header'),XAKEP)

    def test_previous_determined_statuses_are_preserved(self):
        source=zavtra('<p>Полный фрагмент.</p>','Из книги Условного Автора «Системы»')
        self.unchanged(source,'https://zavtra.ru/example')


if __name__=='__main__':unittest.main()
