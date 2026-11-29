"""Только синтетический HTML: подтверждённые роли и похожая собственная проза."""
import unittest

from bench.candidates.contextual_blocks import VERSION, extract
from bench.candidates.author_credits import extract as previous
import test_cc_clean_version as build_tests


def page(body, *, journal=False, author='Иван Петров'):
    main = 'article-body' if journal else 'entry-content'
    primary = '<div class="article-author"><div itemprop="name">'+author+'</div></div>' if journal and author else ''
    return ('<html><head><meta name="author" content="'+author+'"></head><body>'
            '<article><h1>Синтетический разбор</h1><div class="'+main+'" itemprop="articleBody">'
            +primary+'<p>Своя вводка и важное пояснение.</p>'+body+'</div></article></body></html>')


def box(text):
    return '<div style="border-left:4px solid red;padding-left:10px"><i><b>'+text+'</b></i></div>'


def definition():
    return ('<p>Обратимся к <a href="https://www.consultant.ru/document/example/">закону</a>. '
            'В законе есть следующее определение термина:</p><br>'+box('«Чужое определение термина»')+
            '<br><p>Моё собственное объяснение остаётся.</p>')


def promo():
    return box('С радостью сообщаем, что новая система уже доступна для тестирования в нашей '
               '<a href="https://selectel.ru/cloud/">платформе</a>. Создайте свой пробный проект!')


def speaker(name='Анна Примерова'):
    return ('<div class="highlight highlight--with-author highlight--with-heading"><div class="with-aside">'
            '<h2 class="heading">Слова собеседницы</h2><div class="article-author" itemprop="author" '
            'itemscope itemtype="https://schema.org/Person"><div itemprop="name">'+name+'</div></div>'
            '<p class="paragraph">Речь другого автора.</p><p class="paragraph">Её продолжение.</p>'
            '</div></div>')


def related():
    return ('<p>Для продолжения читайте эти статьи:</p><ol>'
            '<li><a href="/first/?utm_source=journal&amp;utm_medium=recommendation">Первая статья</a></li>'
            '<li><a href="/second/?utm_source=journal&amp;utm_medium=recommendation">Вторая статья</a></li></ol>')


class ContextualBlocksTest(unittest.TestCase):
    def test_external_definition_needs_named_external_context_and_preserves_own_explanation(self):
        source=page(definition());url='https://selectel.ru/blog/example/'
        old,_=previous(source,url);clean,meta=extract(source,url)
        self.assertIn('Чужое определение термина',old.raw)
        self.assertNotIn('Чужое определение термина',clean.raw)
        for text in ['Обратимся к','В законе есть следующее определение термина:','Моё собственное объяснение остаётся.']:
            self.assertIn(text,clean.raw)
        self.assertEqual(meta['removed_contextual_definitions'],1)

    def test_own_unattributed_or_unquoted_definition_is_preserved(self):
        original=definition()
        for body in [original.replace('В законе есть','Моё собственное определение, где есть'),
                     original.replace('www.consultant.ru','example.test'),
                     original.replace('«Чужое определение термина»','Собственное пояснение без цитирования.'),
                     original.replace('<br>'+box('«Чужое определение термина»'),'<h2>Моя новая тема</h2>'+box('«Чужое определение термина»')),
                     original.replace('<br>'+box('«Чужое определение термина»'),'<!-- разделение -->Мой собственный пример:'+box('«Чужое определение термина»'))]:
            with self.subTest(body=body):
                source=page(body);self.assertEqual(extract(source,'https://selectel.ru/blog/example/')[0],previous(source,'https://selectel.ru/blog/example/')[0])

    def test_promotional_announcement_is_removed_only_as_whole_terminal_box(self):
        source=page('<p>Свой вывод.</p>'+promo()+'<br>')
        clean,meta=extract(source,'https://selectel.ru/blog/example/')
        self.assertNotIn('Создайте свой пробный проект',clean.raw)
        self.assertIn('Свой вывод.',clean.raw);self.assertEqual(meta['removed_contextual_promos'],1)

    def test_similar_own_instructions_or_untrusted_links_are_preserved(self):
        for body in [promo().replace('С радостью сообщаем, что','Для примера считаем, что'),
                     promo().replace('selectel.ru/cloud','example.test/cloud'),
                     promo()+'<p>Следующее собственное объяснение.</p>',
                     promo()+'<!-- граница -->Собственное продолжение без p.',
                     promo().replace('проект!','проект! Затем прочитайте мой аргумент.'),
                     box('Мой собственный совет с <a href="https://selectel.ru/cloud/">полезной ссылкой</a>.')]:
            with self.subTest(body=body):
                source=page(body);self.assertEqual(extract(source,'https://selectel.ru/blog/example/')[0],previous(source,'https://selectel.ru/blog/example/')[0])

    def test_other_speaker_has_bound_card_and_external_tail_survives(self):
        source=page(speaker()+'Внешний авторский хвост.<p>Свой вывод.</p>',journal=True)
        old,_=previous(source,'https://journal.tinkoff.ru/example/');clean,meta=extract(source,'https://journal.tinkoff.ru/example/')
        self.assertIn('Речь другого автора.',old.raw);self.assertNotIn('Речь другого автора.',clean.raw)
        self.assertNotIn('Слова собеседницы',clean.raw)
        for text in ['Своя вводка','Внешний авторский хвост.','Свой вывод.']:self.assertIn(text,clean.raw)
        self.assertEqual(meta['removed_named_speaker_boxes'],1)

    def test_comments_in_body_do_not_crash_or_hide_own_tail(self):
        source=page('<!-- комментарий -->Собственная проза в хвосте.'+speaker()+'<!-- конец -->',journal=True)
        clean,meta=extract(source,'https://journal.tinkoff.ru/example/')
        self.assertIn('Собственная проза в хвосте.',clean.raw)
        self.assertNotIn('Речь другого автора.',clean.raw)
        self.assertEqual(meta['removed_named_speaker_boxes'],1)

    def test_comments_inside_ambiguous_speaker_layout_are_preserved(self):
        base=speaker()
        for body in [base.replace('<div class="with-aside">','<div class="with-aside"><!-- неразмеченная область -->'),
                     '<div class="highlight highlight--with-author"><!-- неизвестная форма --></div>']:
            source=page(body,journal=True);self.assertEqual(extract(source,'https://journal.tinkoff.ru/example/')[0],previous(source,'https://journal.tinkoff.ru/example/')[0])

    def test_primary_author_unknown_owner_extra_prose_and_two_cards_are_preserved(self):
        base=speaker()
        for body,author in [(speaker('Иван Петров'),'Иван Петров'),(base,''),
                            (base.replace('itemprop="author"','itemprop="other"'),'Иван Петров'),
                            (base.replace('</h2>','</h2>Собственное пояснение вне реплик.'),'Иван Петров'),
                            (base.replace('<p class="paragraph">Речь','<div itemprop="author">Другой</div><p class="paragraph">Речь'),'Иван Петров'),
                            (base.replace('<p class="paragraph">Речь','<p>Собственная неразмеченная вводка.</p><p class="paragraph">Речь'),'Иван Петров')]:
            with self.subTest(body=body,author=author):
                source=page(body,journal=True,author=author);self.assertEqual(extract(source,'https://journal.tinkoff.ru/example/')[0],previous(source,'https://journal.tinkoff.ru/example/')[0])

    def test_tracked_terminal_recommendations_are_removed(self):
        clean,meta=extract(page('<p>Собственное заключение.</p>'+related(),journal=True),'https://journal.tinkoff.ru/example/')
        self.assertNotIn('Первая статья',clean.raw);self.assertNotIn('эти статьи:',clean.raw)
        self.assertIn('Собственное заключение.',clean.raw)
        self.assertEqual(meta['removed_tracked_recommendations'],1)

    def test_untracked_foreign_mixed_or_nonterminal_lists_are_preserved(self):
        base=related()
        for body in [base.replace('utm_medium=recommendation','utm_medium=other'),
                     base.replace('href="/first/','href="https://example.test/first/'),
                     base.replace('>Первая статья','>Мой совет: <b>важно</b>Первая статья'),
                     base.replace('</a></li>','</a> Моя дополнительная мысль.</li>',1),
                     base.replace('эти статьи:','эти шаги:'),
                     base+'<p>Мой собственный последующий аргумент.</p>',
                     base.replace('utm_medium=recommendation','utm_medium=recommendation&amp;utm_medium=other')]:
            with self.subTest(body=body):
                source=page(body,journal=True);self.assertEqual(extract(source,'https://journal.tinkoff.ru/example/')[0],previous(source,'https://journal.tinkoff.ru/example/')[0])

    def test_other_hosts_and_nested_boxes_keep_previous_bytes(self):
        source=page(definition()+promo())
        for url,document in [('https://example.test/blog/example/',source),
                             ('https://selectel.ru/blog/example/',page('<section>'+definition()+promo()+'</section>'))]:
            with self.subTest(url=url):self.assertEqual(extract(document,url)[0],previous(document,url)[0])

    def test_metadata_and_keyboard_chords_survive(self):
        source=page('<p>Нажмите <Alt + Tab>, затем прочитайте пояснение.</p>'+promo())
        _,old=previous(source,'https://selectel.ru/blog/example/');clean,meta=extract(source,'https://selectel.ru/blog/example/')
        self.assertIn('<Alt + Tab>',clean.raw)
        for key in ['author','author_method','title','date','recovered_keyboard_chord_markup']:self.assertEqual(meta.get(key),old.get(key))
        self.assertEqual(meta['clean_version'],VERSION)

    def test_real_builder_dispatches_v29_and_records_new_diagnostics(self):
        selected,summary,raw,_,_=build_tests.CleanVersionBuildTest().run_build(VERSION,host='selectel.ru',source=page(promo()),config_extra={'completeness_policy':'explicit-source-cut-v1'})
        self.assertEqual(len(selected),1);self.assertNotIn('Создайте свой пробный проект',raw[0])
        self.assertEqual(selected[0]['clean_version'],VERSION)
        self.assertEqual(selected[0]['extraction_metadata']['removed_contextual_promos'],1)
        self.assertEqual(summary['clean_version'],VERSION)


if __name__=='__main__':unittest.main()
