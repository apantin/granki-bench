"""Общие служебные формы и похожая собственная проза; только синтетический HTML."""
import unittest

from bench.candidates.publisher_roles import extract, VERSION
from bench.candidates.command_reference import extract as previous
from test_editorial_roles import netology
import test_liveinternet_body as li_tests
from test_livejournal_provenance import page as lj_page


def kontur(lead):
    return ('<html><head><meta name="author" content="Иван Петров"></head><body>'
            '<div class="content-block_article-announce"><h1>Основная статья</h1>'
            '<div class="article-announce__desc"><div class="article-announce__text"><p>'
            + lead + '</p></div></div></div><div id="ArticleItem"><div class="text">'
            '<p>Собственное объяснение и вывод.</p></div></div></body></html>')


def series():
    return ('<blockquote><b>Серия сообщений "<a href="https://www.liveinternet.ru/users/example/rubric/5/">Тема</a>":</b>'
            '<blockquote>Описание серии</blockquote>Часть 1 - '
            '<a href="https://www.liveinternet.ru/users/example/post40">Первая</a><br>'
            'Часть 2 - Название записи<br>Часть 3 - '
            '<a href="https://www.liveinternet.ru/users/example/post44">Третья</a><br></blockquote>')


def lj_series():
    return ('<b>Другие посты из города:</b><br>'
            '<a href="https://example.livejournal.com/10.html">Первый</a><br>'
            '<a href="https://example.livejournal.com/20.html">Второй</a><br><a name="cutid1-end"></a>')


class PublisherRolesTest(unittest.TestCase):
    def test_named_editorial_introductions_in_nested_first_paragraph(self):
        for text in [
            'Директор компании Иван Петров рассказал, как построить процесс.',
            'Иван Петров, контент-маркетолог компании, написал статью специально для блога Нетологии.',
            'Руководитель проектов Иван Петров специально для «Нетологии» составил список полезных команд.'
        ]:
            with self.subTest(text=text):
                source = netology('<div class="grid"><p>' + text + '</p><p>Мой собственный опыт.</p></div>')
                old, _ = previous(source, 'https://netology.ru/blog/example')
                clean, meta = extract(source, 'https://netology.ru/blog/example')
                self.assertIn(text, old.raw)
                self.assertNotIn(text, clean.raw)
                self.assertIn('Мой собственный опыт.', clean.raw)
                self.assertEqual(meta['removed_publisher_introductions'], 1)
                self.assertEqual(meta['author'], 'Иван Петров')

    def test_intro_with_own_followup_different_author_or_noninitial_position_is_preserved(self):
        intro = '<p>Директор компании Иван Петров рассказал, как устроена работа.</p>'
        for body, author in [(intro, 'Анна Примерова'), ('<p>Моя мысль.</p>' + intro, 'Иван Петров'),
                             (intro.replace('Иван Петров', 'Иван Петрович'), 'Иван Петров'),
                             (intro.replace('работа.', 'работа. Мой отдельный вывод.'), 'Иван Петров'),
                             ('<blockquote>' + intro + '</blockquote>', 'Иван Петров'),
                             (intro.replace('рассказал', 'решил'), 'Иван Петров')]:
            with self.subTest(body=body, author=author):
                source = netology(body, author); old, _ = previous(source, 'https://netology.ru/blog/example')
                clean, meta = extract(source, 'https://netology.ru/blog/example')
                self.assertEqual(clean, old)
                self.assertEqual(meta['removed_publisher_introductions'], 0)

    def test_lead_keeps_questions_and_facts_while_credit_is_separate(self):
        for lead, kept in [
            ('Как учитывать расходы? Какие документы нужны? Об этих и других ситуациях рассказывает аттестованный аудитор Анна Примерова.',
             'Как учитывать расходы? Какие документы нужны?'),
            ('Формат опубликован в мае. Как изменится работа, какие нюансы появляются, рассказывает главный аналитик системы Анна Примерова.',
             'Формат опубликован в мае. Как изменится работа, какие нюансы появляются')
        ]:
            with self.subTest(lead=lead):
                source = kontur(lead); _, old_meta = previous(source, 'https://kontur.ru/articles/example')
                clean, meta = extract(source, 'https://kontur.ru/articles/example')
                self.assertIn(kept, clean.raw)
                self.assertNotIn('рассказывает', clean.raw)
                self.assertIn('Собственное объяснение и вывод.', clean.raw)
                self.assertEqual(meta['removed_lead_credit_clauses'], 1)
                for key in ['author', 'author_method', 'title', 'date']:
                    self.assertEqual(meta.get(key), old_meta.get(key))

    def test_own_lead_followup_unknown_credit_or_unbound_header_is_preserved(self):
        for lead in ['Как это работает, рассказывает герой моей истории.',
                     'Как считать? Об этих и других вопросах рассказывает эксперт Анна Примерова. Мой вывод важен.',
                     'Как считать? Об этом рассказывает эксперт.',
                     'Эксперт Анна Примерова рассказывает о личном опыте.']:
            with self.subTest(lead=lead):
                source = kontur(lead); old, _ = previous(source, 'https://kontur.ru/articles/example')
                clean, meta = extract(source, 'https://kontur.ru/articles/example')
                self.assertEqual(clean, old)
                self.assertEqual(meta['removed_lead_credit_clauses'], 0)

    def test_liveinternet_numbered_series_is_terminal_bound_and_complete(self):
        source = li_tests.LiveInternetBodyTest().source('<p>Свой законченный рассказ.</p>' + series())
        clean, meta = extract(source, li_tests.LiveInternetBodyTest.url)
        self.assertIn('Свой законченный рассказ.', clean.raw)
        self.assertNotIn('Серия сообщений', clean.raw)
        self.assertEqual(meta['removed_blog_navigation'], 1)

    def test_terminal_html_comment_does_not_crash_or_hide_following_prose(self):
        for suffix, removed in [('<!-- CMS marker -->', 1),
                                ('<!-- CMS marker -->Собственный вывод.', 0),
                                ('<!-- CMS marker --><p>Собственный вывод.</p>', 0)]:
            with self.subTest(suffix=suffix):
                source = li_tests.LiveInternetBodyTest().source('<p>Свой рассказ.</p>' + series() + suffix)
                clean, meta = extract(source, li_tests.LiveInternetBodyTest.url)
                self.assertIn('Свой рассказ.', clean.raw)
                self.assertEqual(meta['removed_blog_navigation'], removed)
                if not removed:
                    self.assertIn('Собственный вывод.', clean.raw)
                    self.assertIn('Серия сообщений', clean.raw)

    def test_nested_announce_and_body_do_not_create_a_publisher_credit(self):
        source = ('<html><body><div class="content-block_article-announce"><h1>Тест</h1>'
                  '<div id="ArticleItem"><div class="text"><div class="article-announce__desc">'
                  '<div class="article-announce__text"><p>Как работать, рассказывает аудитор Анна Примерова.</p>'
                  '</div></div><p>Свой конец.</p></div></div></div></body></html>')
        old, _ = previous(source, 'https://kontur.ru/articles/example')
        clean, meta = extract(source, 'https://kontur.ru/articles/example')
        self.assertEqual(clean, old)
        self.assertEqual(meta['removed_lead_credit_clauses'], 0)

    def test_liveinternet_mixed_tail_foreign_owner_title_and_followup_are_preserved(self):
        for body in [series() + '<p>Собственное продолжение.</p>',
                     series().replace('Часть 2 - Название записи', 'Часть 2 - Другое название'),
                     series().replace('/example/post44', '/other/post44'),
                     series().replace('</blockquote>', '<p>Свой отдельный довод.</p></blockquote>', 1),
                     series().replace('Часть 3 -', 'Мой отдельный довод.<br>Часть 3 -')]:
            with self.subTest(body=body):
                source = li_tests.LiveInternetBodyTest().source(body)
                old, _ = previous(source, li_tests.LiveInternetBodyTest.url)
                clean, meta = extract(source, li_tests.LiveInternetBodyTest.url)
                self.assertEqual(clean, old)
                self.assertEqual(meta['removed_blog_navigation'], 0)

    def test_lj_links_only_suffix_preserves_own_text_and_end_marker(self):
        source = lj_page('Свой рассказ.<br><i>Продолжение следует...</i><br>' + lj_series())
        clean, meta = extract(source, 'https://example.livejournal.com/30.html')
        self.assertIn('Свой рассказ.', clean.raw)
        self.assertIn('Продолжение следует...', clean.raw)
        self.assertNotIn('Другие посты', clean.raw)
        self.assertNotIn('Второй', clean.raw)
        self.assertEqual(meta['removed_blog_navigation'], 1)

    def test_lj_navigation_mixed_prose_spoofed_url_and_followup_are_preserved(self):
        for body in [lj_series() + '<p>Мой вывод.</p>', lj_series() + 'Моя мысль.',
                     lj_series().replace('20.html', 'profile'),
                     lj_series().replace('example.livejournal.com/20', 'example.livejournal.com.evil.test/20'),
                     lj_series().replace('example.livejournal.com/20', '[invalid/20'),
                     lj_series().replace('>Второй</a>', '>Второй</a> Мой комментарий.'),
                     '<blockquote>' + lj_series() + '</blockquote>']:
            with self.subTest(body=body):
                source = lj_page(body); old, _ = previous(source, 'https://example.livejournal.com/30.html')
                clean, meta = extract(source, 'https://example.livejournal.com/30.html')
                self.assertEqual(clean, old)
                self.assertEqual(meta['removed_blog_navigation'], 0)

    def test_other_hosts_and_old_candidate_are_unchanged(self):
        source = netology('<p>Директор компании Иван Петров рассказал, как работать.</p><p>Свой текст.</p>')
        old, _ = previous(source, 'https://elsewhere.test/example')
        clean, meta = extract(source, 'https://elsewhere.test/example')
        self.assertEqual(clean, old)
        self.assertEqual(meta['clean_version'], VERSION)
        self.assertEqual(meta['removed_publisher_introductions'], 0)

    def test_real_builder_uses_new_candidate_and_records_diagnostics(self):
        from test_cc_clean_version import CleanVersionBuildTest
        source = netology('<p>Директор компании Иван Петров рассказал, как работать.</p><p>Собственный разбор.</p>')
        selected, summary, raw, _, _ = CleanVersionBuildTest().run_build(
            VERSION, host='netology.ru', source=source,
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertNotIn('рассказал', raw[0])
        self.assertIn('Собственный разбор.', raw[0])
        self.assertEqual(summary['clean_version'], VERSION)
        self.assertEqual(selected[0]['extraction_metadata']['removed_publisher_introductions'], 1)

    def test_builder_keeps_existing_blogspot_boundary_guard(self):
        from test_blogspot_post import page
        from test_cc_clean_version import CleanVersionBuildTest
        selected, summary, _, _, _ = CleanVersionBuildTest().run_build(
            VERSION, host='example.blogspot.com', source=page(title='<h3>Неопределённая шапка</h3>'))
        self.assertEqual(selected, [])
        self.assertEqual(summary['blogspot_unbound_primary_post'], 1)
