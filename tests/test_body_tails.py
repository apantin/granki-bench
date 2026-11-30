"""Синтетические служебные хвосты и похожая собственная проза."""
import unittest

from bench.candidates.body_tails import VERSION, extract
from bench.candidates.signed_inserts import extract as previous
from test_navigation_cleaning import page
from test_publication_body import zavtra
import test_cc_clean_version as build_tests


def journal(body):
    return ('<html><head><meta name="author" content="Автор Примеров"></head><body>'
            '<h1>Учебный рассказ</h1><article class="b-singlepost-body entry-content">'
            + body + '</article></body></html>')


def sponsors():
    return ('<a href="https://www.livejournal.com/rsearch/?tags=%23project">#project</a><br>'
            'Организаторы проекта «Пример»: редакция и сообщество<br>'
            'При поддержке учебного центра<br>Генеральный партнёр: Команда А<br>'
            'Технический партнер: Команда Б<br>Информационные партнеры: Команда В<br>')


def parts():
    return ('<a href="https://writer.livejournal.com/1.html">Part I</a><br>'
            '<a href="https://writer.livejournal.com/2.html">Part II</a><br>'
            '<a href="https://writer.livejournal.com/3.html">Part III</a><br>'
            '<a name="cutid2-end"></a>')


def order():
    return ('<p>Попробовать учебный сервер вы можете сегодня — он доступен для заказа '
            '<a href="https://redirect.example.test/order">в панели управления</a>.</p>')


def trial():
    return ('<div style="border-left:4px solid red"><p>Хотите проверить учебный алгоритм? '
            'Стенд уже доступен <a href="/lab/">в нашей лаборатории</a>.</p></div>')


def offer():
    return ('<div class="incut"><p>Устали настраивать сборку? Для этой задачи лучшее решение — '
            '<a href="/services/example/">помощь команды</a>.</p></div>')


def legacy():
    return ('<div class="ispacer"></div>Основной заголовок<br>7(12)<br>'
            'Date: 3-05-2001<br>Собственный первый абзац.<br>Собственный вывод.')


class BodyTailsTest(unittest.TestCase):
    lj = 'https://writer.livejournal.com/9.html'
    selectel = 'https://selectel.ru/blog/example/'
    texterra = 'https://texterra.ru/blog/example.html'

    def unchanged(self, source, url):
        self.assertEqual(extract(source, url)[0], previous(source, url)[0])

    def test_partner_footer_is_removed_after_own_conclusion(self):
        source = journal('Свой первый абзац.<br>Собственный вывод.<br><br>' + sponsors())
        clean, meta = extract(source, self.lj)
        self.assertNotIn('Организаторы', clean.raw)
        self.assertNotIn('#project', clean.raw)
        self.assertIn('Свой первый абзац.', clean.raw)
        self.assertIn('Собственный вывод.', clean.raw)
        self.assertEqual(meta['removed_partner_footers'], 1)

    def test_incomplete_footer_and_following_author_prose_are_kept(self):
        for body in [sponsors().replace('Технический партнер: Команда Б<br>', '').replace(
                'Информационные партнеры: Команда В<br>', ''),
                sponsors() + 'Собственное важное уточнение.',
                sponsors() + 'Другой неизвестный формат.']:
            with self.subTest(body=body):
                self.unchanged(journal('Начало.<br>' + body), self.lj)

    def test_nested_author_callout_is_not_assumed_to_be_flat_footer(self):
        self.unchanged(journal('<div><p>Собственная врезка.</p>' + sponsors() + '</div>'), self.lj)

    def test_partner_names_inside_ordinary_prose_are_kept(self):
        source = journal('<p>Организаторы помогают авторам, а генеральный партнер меняется.</p>')
        self.unchanged(source, self.lj)

    def test_inherited_norm_only_soft_hyphen_repair_survives_footer_removal(self):
        for footer in [sponsors(), parts()]:
            with self.subTest(footer=footer):
                source = journal('Собст\u00adвенная мысль автора.<br>' + footer)
                before, _ = previous(source, self.lj)
                self.assertIn('\u00ad', before.raw)
                self.assertNotIn('\u00ad', before.norm)
                clean, _ = extract(source, self.lj)
                self.assertIn('\u00ad', clean.raw)
                self.assertNotIn('\u00ad', clean.norm)
                self.assertIn('Собственная мысль автора.', clean.norm)
                self.assertNotIn('Организаторы', clean.raw)
                self.assertNotIn('Part I', clean.raw)

    def test_series_footer_links_are_removed_after_own_text(self):
        source = journal('Своя история.<br>Собственный финал.<br>' + parts())
        clean, meta = extract(source, self.lj)
        self.assertNotIn('Part I', clean.raw)
        self.assertIn('Собственный финал.', clean.raw)
        self.assertEqual(meta['removed_series_footer_links'], 3)

    def test_community_post_may_link_to_one_personal_series_blog(self):
        source = journal('Собственный рассказ сообщества.<br>' + parts())
        clean, meta = extract(source, 'https://community.livejournal.com/9.html')
        self.assertIn('Собственный рассказ сообщества.', clean.raw)
        self.assertNotIn('Part I', clean.raw)
        self.assertEqual(meta['removed_series_footer_links'], 3)

    def test_other_host_wrong_sequence_and_following_own_text_keep_links(self):
        for body in [parts().replace('https://writer.livejournal.com/2.html', 'https://other.example/2.html'),
                     parts().replace('https://writer.livejournal.com/2.html', 'https://other.livejournal.com/2.html'),
                     parts().replace('Part II</a>', 'Part IV</a>'),
                     parts() + 'Своё продолжение.',
                     '<div>' + parts() + '</div>',
                     parts().replace('/2.html', '/2.html?reply=1')]:
            with self.subTest(body=body):
                self.unchanged(journal('Свой текст.<br>' + body), self.lj)

    def test_terminal_order_and_trial_remove_only_invitation(self):
        for body in [order(), trial() + '<br>']:
            with self.subTest(body=body):
                source = page('<p>Собственный вывод и важное ограничение.</p>' + body,
                              'selectel.ru', itemprop=True)
                clean, meta = extract(source, self.selectel)
                self.assertNotIn('доступен', clean.raw)
                self.assertIn('Собственный вывод и важное ограничение.', clean.raw)
                self.assertEqual(meta['removed_terminal_service_invitations'], 1)

    def test_mixed_explanation_nonterminal_and_quote_are_kept(self):
        for body in [order() + '<p>Дальнейшее собственное объяснение.</p>',
                     '<blockquote>' + trial() + '</blockquote>',
                     trial().replace('</div>', '<p>Важное своё условие.</p></div>'),
                     trial().replace('</p>', ' Важное собственное условие.</p>'),
                     order().replace('</p>', ' Важное собственное условие.</p>'),
                     trial().replace('уже доступен', 'пока недоступен')]:
            with self.subTest(body=body):
                self.unchanged(page(body, 'selectel.ru', itemprop=True), self.selectel)

    def test_invalid_link_and_foreign_role_are_not_deleted(self):
        for body in [order().replace('https://redirect.example.test/order', 'javascript:void(0)'),
                     order().replace('<p>', '<p cite="https://example.test/">'),
                     trial().replace('href="/lab/"', 'href="https://user@host.test/lab/"')]:
            with self.subTest(body=body):
                self.unchanged(page(body, 'selectel.ru', itemprop=True), self.selectel)

    def test_contextual_company_example_and_instruction_are_kept(self):
        body = ('<p>Проверьте площадку лично. В нашей компании доступна экскурсия '
                '<a href="/about/">по центру</a>.</p>'
                '<p>Чтобы проверить алгоритм, вы можете использовать тестовый стенд.</p>')
        self.unchanged(page(body, 'selectel.ru', itemprop=True), self.selectel)

    def test_service_incut_keeps_outer_author_tail(self):
        source = page(offer() + 'Своё объяснение снаружи.<p>Свой вывод.</p>', 'texterra.ru', itemprop=True)
        clean, meta = extract(source, self.texterra)
        self.assertNotIn('Устали', clean.raw)
        self.assertIn('Своё объяснение снаружи.', clean.raw)
        self.assertIn('Свой вывод.', clean.raw)
        self.assertEqual(meta['removed_service_offer_incuts'], 1)

    def test_service_mention_mixed_incut_and_other_destinations_are_kept(self):
        for body in [offer().replace('class="incut"', 'class="example"'),
                     offer().replace('/services/example/', '/blog/example/'),
                     offer().replace('/services/example/', 'https://elsewhere.test/services/example/'),
                     offer().replace('</div>', '<p>Своё объяснение.</p></div>'),
                     offer().replace('Устали настраивать сборку?', 'Разберём собственный подход.'),
                     '<div>' + offer() + '</div>']:
            with self.subTest(body=body):
                self.unchanged(page(body, 'texterra.ru', itemprop=True), self.texterra)

    def test_recommended_resource_in_ordinary_paragraph_is_kept(self):
        body = '<p>Для подготовки можно пройти <a href="/programs/example/">учебный курс</a>.</p>'
        self.unchanged(page(body, 'netology.ru'), 'https://netology.ru/blog/example')

    def test_bound_legacy_header_is_removed_and_prose_preserved(self):
        source = zavtra(legacy(), lead='')
        before, old = previous(source, 'https://zavtra.ru/blogs/example')
        clean, meta = extract(source, 'https://zavtra.ru/blogs/example')
        self.assertIn('Date:', before.raw)
        self.assertNotIn('Date:', clean.raw)
        self.assertNotIn('7(12)', clean.raw)
        self.assertEqual(clean.raw.count('Основной заголовок'), 1)
        self.assertIn('Собственный первый абзац.', clean.raw)
        self.assertIn('Собственный вывод.', clean.raw)
        self.assertEqual(meta['removed_legacy_issue_headers'], 1)
        for key in ['author', 'author_method', 'title', 'date']:
            self.assertEqual(meta.get(key), old.get(key))

    def test_unbound_malformed_or_noninitial_legacy_header_is_kept(self):
        for body in [legacy().replace('3-05-2001', '31-02-2001'),
                     legacy().replace('7(12)', 'Выпуск неизвестен'),
                     legacy().replace('class="ispacer"', 'class="example"'),
                     '<p>Собственная вводная.</p>' + legacy(),
                     legacy().replace('>Основной заголовок<br>', '>Другой заголовок<br>')]:
            with self.subTest(body=body):
                self.unchanged(zavtra(body, lead=''), 'https://zavtra.ru/blogs/example')

    def test_other_publishers_do_not_use_site_specific_cleanup(self):
        self.unchanged(page(order(), 'selectel.ru', itemprop=True), 'https://example.test/post')
        self.unchanged(journal(sponsors()), 'https://example.test/post')

    def test_unbound_named_guest_is_not_removed_by_new_rules(self):
        from test_signed_inserts import comment, page as signed_page
        source = signed_page(comment(), card=False)
        self.unchanged(source, self.texterra)
        self.assertEqual(extract(source, self.texterra)[1]['unresolved_signed_insertions'], 1)

    def test_real_build_dispatch_and_completeness_policy(self):
        source = page('<p>Содержательное заключение.</p>' + order(), 'selectel.ru', itemprop=True)
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='selectel.ru', source=source,
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertNotIn('для заказа', raw[0])
        self.assertEqual(selected[0]['clean_version'], VERSION)
        self.assertEqual(summary['clean_version'], VERSION)
        self.assertEqual(selected[0]['extraction_metadata']['removed_terminal_service_invitations'], 1)


if __name__ == '__main__':
    unittest.main()
