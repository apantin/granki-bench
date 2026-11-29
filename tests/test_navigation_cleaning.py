"""Синтетические роли UI и похожая собственная проза; старые очистки не меняются."""
import unittest

from bench.candidates.navigation import VERSION, extract
from bench.candidates.contextual_blocks import extract as previous
import test_cc_clean_version as build_tests


def page(body, host='kontur.ru', *, itemprop=False):
    main = {'kontur.ru':'text','texterra.ru':'article-content','netology.ru':'entry-content','selectel.ru':'entry-content'}[host]
    attr = ' itemprop="articleBody"' if itemprop else ''
    return ('<html><head><meta name="author" content="Автор Примеров"></head><body><article id="ArticleItem">'
            '<h1>Синтетический разбор</h1><div class="'+main+'"'+attr+'><p>Своя вводная с важным условием.</p>'
            +body+'</div></article></body></html>')


def toc():
    return ('<ul><li><a href="#first">Первый вопрос</a></li><li><a href="#second">Второй вопрос</a></li></ul>'
            '<h2 id="first">Первый вопрос</h2><p>Собственное объяснение первого случая.</p>'
            '<h2 id="second">Второй вопрос</h2><p>Собственное объяснение второго случая.</p>')


def related():
    return '<div class="readblogmore" data-img="cover.png"><a href="/blog/other.html">Другая публикация</a></div>'


def promo():
    return ('<div class="bytheway" data-img="service.png"><span>Предлагаем отдельную услугу.</span>'
            '<a class="btwred" href="/services/example/?utm_source=blog">Подробнее</a></div>')


def selectel_footer():
    return ('<p><em>Полезные статьи и материалы по теме:</em></p><ul>'
            '<li><a href="https://selectel.ru/blog/first/?utm_medium=inner_referral">Первый материал</a></li>'
            '<li><a href="https://selectel.ru/blog/second/?utm_medium=inner_referral">Второй материал</a></li></ul>')


def learning_footer():
    return ('<h3>Читать еще</h3><ul><li><a href="/blog/example?blog_read=design">Соседняя статья</a></li></ul>'
            '<h3>Обучение</h3><ul><li>Программа обучения '
            '<a href="/programs/example?blog_read=sale">Практический курс</a></li></ul>')


class NavigationCleaningTest(unittest.TestCase):
    def assert_unchanged(self, source, host):
        url='https://'+host+'/blog/example-current'
        self.assertEqual(extract(source,url)[0],previous(source,url)[0])

    def test_toc_is_removed_but_each_target_heading_and_author_argument_survive(self):
        source=page(toc());url='https://kontur.ru/articles/example'
        before,_=previous(source,url);clean,meta=extract(source,url)
        self.assertEqual(before.raw.count('Первый вопрос'),2)
        self.assertEqual(clean.raw.count('Первый вопрос'),1);self.assertEqual(clean.raw.count('Второй вопрос'),1)
        for text in ['важным условием','объяснение первого случая','объяснение второго случая']:self.assertIn(text,clean.raw)
        self.assertEqual(meta['removed_internal_toc_lists'],1)

    def test_mixed_author_lists_wrong_labels_missing_duplicate_and_previous_targets_are_kept(self):
        original=toc()
        for body in [original.replace('<li><a href="#first">','<li>Мой важный совет: <a href="#first">'),
                     original.replace('href="#second"','href="#missing"'),
                     original.replace('href="#second"','href="#first"'),
                     original.replace('href="#first">Первый вопрос','href="#first">Другой текст'),
                     original.replace('<h2 id="first">','<h2 id="first">',1)+'<p id="first">Другая цель</p>',
                     '<h2 id="first">Первый вопрос</h2>'+original.replace('<h2 id="first">Первый вопрос</h2>',''),
                     original.replace('href="#first"','href="https://example.test/#first"')]:
            with self.subTest(body=body):self.assert_unchanged(page(body),'kontur.ru')

    def test_toc_target_inside_another_role_is_not_used(self):
        source=page(toc().replace('<h2 id="second">Второй вопрос</h2>','<blockquote><h2 id="second">Второй вопрос</h2></blockquote>'))
        self.assert_unchanged(source,'kontur.ru')

    def test_toc_can_reference_a_heading_inside_ordinary_summary_layout(self):
        body=toc().replace('<h2 id="second">Второй вопрос</h2>',
            '<section><div class="text-block"><div class="text-block__text"><h4 id="second">Второй вопрос</h4><p>Своё важное резюме.</p></div></div></section>')
        clean,meta=extract(page(body),'https://kontur.ru/articles/example')
        self.assertEqual(clean.raw.count('Второй вопрос'),1)
        self.assertIn('Своё важное резюме.',clean.raw)
        self.assertIn('Собственное объяснение второго случая.',clean.raw)
        self.assertEqual(meta['removed_internal_toc_lists'],1)

    def test_legacy_class_related_card_and_service_offer_are_removed_with_own_tail_preserved(self):
        source=page(related()+'Собственный внешний хвост.'+promo()+'<p>Свой финальный аргумент.</p>','texterra.ru')
        before,_=previous(source,'https://texterra.ru/blog/example.html');clean,meta=extract(source,'https://texterra.ru/blog/example.html')
        self.assertIn('Другая публикация',before.raw);self.assertIn('Предлагаем отдельную услугу.',before.raw)
        self.assertNotIn('Другая публикация',clean.raw);self.assertNotIn('Предлагаем отдельную услугу.',clean.raw)
        self.assertIn('Собственный внешний хвост.',clean.raw);self.assertIn('Свой финальный аргумент.',clean.raw)
        self.assertEqual(meta['removed_embedded_recommendations'],1);self.assertEqual(meta['removed_embedded_promos'],1)

    def test_uncertain_card_ownership_or_destination_does_not_remove_prose(self):
        for body in [related().replace('data-img="cover.png"',''),
                     related().replace('</a>','</a> Моя дополнительная мысль.'),
                     '<blockquote>'+related()+'</blockquote>',
                     promo().replace('Подробнее','Мой собственный пример'),
                     promo().replace('/services/example/','/blog/author-example.html'),
                     promo().replace('</span>','<b>Своя оговорка</b></span>')]:
            with self.subTest(body=body):self.assert_unchanged(page(body,'texterra.ru'),'texterra.ru')

    def test_credentials_any_port_foreign_host_and_unknown_query_do_not_authorize_card_removal(self):
        for href in ['https://texterra.ru:0/blog/other.html','https://texterra.ru:443/blog/other.html',
                     'https://@texterra.ru/blog/other.html','https://texterra.ru@foreign.test/blog/other.html',
                     'https://foreign.test/blog/other.html','/blog/other.html?redirect=elsewhere','/blog/other.html#example']:
            with self.subTest(href=href):self.assert_unchanged(page(related().replace('/blog/other.html',href),'texterra.ru'),'texterra.ru')

    def test_old_itemprop_rule_stays_responsible_for_its_own_supported_layout(self):
        source=page(related(),'texterra.ru',itemprop=True)
        old,_=previous(source,'https://texterra.ru/blog/example.html');clean,meta=extract(source,'https://texterra.ru/blog/example.html')
        self.assertEqual(clean,old);self.assertEqual(meta['removed_embedded_recommendations'],0)

    def test_tracked_terminal_selectel_recommendations_are_removed(self):
        source=page('<p>Собственное заключение.</p>'+selectel_footer(),'selectel.ru')
        before,_=previous(source,'https://selectel.ru/blog/example/');clean,meta=extract(source,'https://selectel.ru/blog/example/')
        self.assertIn('Первый материал',before.raw);self.assertNotIn('Первый материал',clean.raw)
        self.assertIn('Собственное заключение.',clean.raw);self.assertEqual(meta['removed_terminal_link_sections'],1)

    def test_netology_related_and_learning_sections_are_removed_before_typed_nontext_insertion(self):
        banner='<div class="netol-%D0%BF%D0%BE%D1%81%D0%BB%D0%B5-%D0%BA%D0%BE%D0%BD%D1%82%D0%B5%D0%BD%D1%82%D0%B0"><a href="https://example.test/channel"><img src="banner.png"></a></div>'
        source=page('<p>Собственное завершение.</p>'+learning_footer()+banner,'netology.ru')
        before,_=previous(source,'https://netology.ru/blog/current');clean,meta=extract(source,'https://netology.ru/blog/current')
        self.assertIn('Практический курс',before.raw);self.assertNotIn('Практический курс',clean.raw);self.assertNotIn('Соседняя статья',clean.raw)
        self.assertIn('Собственное завершение.',clean.raw);self.assertEqual(meta['removed_terminal_link_sections'],2)

    def test_nonterminal_unknown_image_and_own_comment_tail_keep_footer_prose(self):
        for suffix in ['<p>Собственное дальнейшее объяснение.</p>','<img src="own-diagram.png">',
                       '<!-- граница -->Собственная проза после комментария.']:
            with self.subTest(suffix=suffix):self.assert_unchanged(page(learning_footer()+suffix,'netology.ru'),'netology.ru')

    def test_unknown_or_mixed_footer_links_and_labels_are_preserved(self):
        for footer,host in [(selectel_footer().replace('utm_medium=inner_referral','utm_medium=other'),'selectel.ru'),
                            (selectel_footer().replace('https://selectel.ru/','https://foreign.test/'),'selectel.ru'),
                            (learning_footer().replace('Программа обучения','Моя важная оговорка'),'netology.ru'),
                            (learning_footer().replace('href="/programs/','href="https://@netology.ru/programs/'),'netology.ru'),
                            (learning_footer().replace('blog_read=sale','blog_read=sale&amp;blog_read=other'),'netology.ru')]:
            with self.subTest(footer=footer):self.assert_unchanged(page(footer,host),host)

    def test_mixed_price_and_own_information_are_not_edited_by_text_pattern(self):
        source=page('<p>Модуль входит в систему. Стоимость программы можно узнать здесь.</p>')
        self.assert_unchanged(source,'kontur.ru')

    def test_ambiguous_body_and_other_publisher_preserve_previous_extraction(self):
        source=page(related()+promo(),'texterra.ru')
        self.assert_unchanged(source.replace('</article>','<div class="article-content">Другая область.</div></article>'),'texterra.ru')
        self.assert_unchanged(source,'example.test')

    def test_metadata_keyboard_chords_and_informational_table_are_preserved(self):
        source=page('<p>Нажмите <Alt + Tab>, затем проверьте:</p><table><tr><th>Параметр</th><th>Значение</th></tr><tr><td>Расход</td><td>8</td></tr></table>'+toc())
        before,old=previous(source,'https://kontur.ru/articles/example');clean,meta=extract(source,'https://kontur.ru/articles/example')
        self.assertIn('<Alt + Tab>',clean.raw);self.assertIn('Расход',clean.raw);self.assertIn('8',clean.raw)
        for key in ['author','author_method','title','date','recovered_keyboard_chord_markup']:self.assertEqual(meta.get(key),old.get(key))
        self.assertEqual(clean.code_blocks,before.code_blocks);self.assertEqual(meta['clean_version'],VERSION)

    def test_real_builder_dispatches_v30_with_completeness_guard_and_diagnostics(self):
        selected,summary,raw,_,_=build_tests.CleanVersionBuildTest().run_build(VERSION,host='kontur.ru',source=page(toc()),config_extra={'completeness_policy':'explicit-source-cut-v1'})
        self.assertEqual(len(selected),1);self.assertEqual(raw[0].count('Первый вопрос'),1)
        self.assertEqual(selected[0]['extraction_metadata']['removed_internal_toc_lists'],1)
        self.assertEqual(selected[0]['clean_version'],VERSION);self.assertEqual(summary['clean_version'],VERSION)


if __name__=='__main__':unittest.main()
