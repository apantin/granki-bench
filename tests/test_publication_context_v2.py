import unittest
from lxml import html

from bench.candidates import publication_context as old
from bench.candidates.publication_context_v2 import header_lead, publisher_context


def kontur(lead='<div class="article-announce__desc"><p>Собственная вводка.</p></div>'):
    return html.fromstring('<html><body><div class="content-block_article-announce"><h1>Заголовок</h1>'+lead+
                           '</div><div id="ArticleItem"><div class="text"><p>Основной текст.</p></div></div></body></html>')


def question(label='Вопрос читательницы Т—Ж'):
    return html.fromstring('<html><body><article><header class="article-header article-header--ugcpost">'
        '<h1>Как выбрать решение?</h1><h3 class="article-header__subtitle">'+label+'</h3></header>'
        '<div id="body"><p>Собственный вопрос.</p></div></article></body></html>')


class PublicationContextV2Tests(unittest.TestCase):
    def test_direct_description_is_added_only_by_new_version(self):
        tree=kontur();main,=tree.xpath('//*[@class="text"]');title,=tree.xpath('//h1')
        self.assertIsNone(old.header_lead(tree,main,title,'kontur.ru'))
        self.assertEqual(header_lead(tree,main,title,'kontur.ru').get('class'),'article-announce__desc')

    def test_legacy_text_lead_is_preserved(self):
        tree=kontur('<div class="article-announce__desc"><div class="article-announce__text"><p>Вводка.</p></div></div>')
        main,=tree.xpath('//*[@class="text"]');title,=tree.xpath('//h1')
        self.assertIs(header_lead(tree,main,title,'kontur.ru'),old.header_lead(tree,main,title,'kontur.ru'))

    def test_ambiguous_or_nested_primary_components_do_not_add_lead(self):
        for source in [
            '<div class="content-block_article-announce"><h1>Заголовок</h1><div class="article-announce__desc">A</div><div class="article-announce__desc">B</div></div><div id="ArticleItem"><div id="body">Текст</div></div>',
            '<div class="content-block_article-announce"><h1>Заголовок</h1><div class="article-announce__desc">A</div><div id="ArticleItem"><div id="body">Текст</div></div></div>',
            '<div class="content-block_article-announce"><h1>Заголовок</h1><div class="article-announce__desc">A</div></div><div id="ArticleItem"><div id="body">Текст</div></div><div id="ArticleItem">Сосед</div>']:
            with self.subTest(source=source):
                tree=html.fromstring(source);main,=tree.xpath('//*[@id="body"]');title,=tree.xpath('//h1')
                self.assertIsNone(header_lead(tree,main,title,'kontur.ru'))

    def test_description_outside_primary_header_is_ignored(self):
        tree=kontur('').getroottree().getroot();tree.xpath('//body')[0].append(html.fromstring('<aside><div class="article-announce__desc">Чужой анонс</div></aside>'))
        main,=tree.xpath('//*[@class="text"]');title,=tree.xpath('//h1')
        self.assertIsNone(header_lead(tree,main,title,'kontur.ru'))

    def test_reader_question_requires_bound_native_subtitle(self):
        for label in ['Вопрос читательницы Т—Ж','Вопрос читателя Т-Ж']:
            tree=question(label);main,=tree.xpath('//*[@id="body"]');title,=tree.xpath('//h1')
            facts=publisher_context(tree,main,title,'journal.tinkoff.ru')
            self.assertEqual(facts['primary_document_type'],'reader-question')
            self.assertEqual(facts['primary_document_type_evidence']['label'],label)
            self.assertNotIn('primary_document_type',old.publisher_context(tree,main,title,'journal.tinkoff.ru'))

    def test_question_title_or_body_quote_is_not_primary_question_marker(self):
        tree=question('Личный опыт');tree.xpath('//*[@id="body"]')[0].append(html.fromstring('<p>Вопрос читательницы Т—Ж</p>'))
        main,=tree.xpath('//*[@id="body"]');title,=tree.xpath('//h1')
        self.assertNotIn('primary_document_type',publisher_context(tree,main,title,'journal.tinkoff.ru'))

    def test_header_of_other_article_cannot_type_primary_body(self):
        tree=question();main=html.fromstring('<div>Соседний текст</div>');tree.xpath('//body')[0].append(main);title,=tree.xpath('//h1')
        self.assertNotIn('primary_document_type',publisher_context(tree,main,title,'journal.tinkoff.ru'))


if __name__=='__main__':unittest.main()
