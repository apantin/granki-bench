"""Синтетические подписанные роли и сервисные врезки, без текстов корпуса."""
import unittest
from lxml import html

from bench.candidates.signed_inserts import VERSION, extract, speaker_facts
from bench.candidates.text_tables import extract as previous
import test_cc_clean_version as build_tests


def comment(name='Борис Тестов', position='Инженер команды', text='Отдельная подписанная реплика.'):
    attr = ' data-pos="' + position + '"' if position else ''
    return '<div class="speccomment" data-name="' + name + '"' + attr + '><div class="text"><p>' + text + '</p></div></div>'


def page(body, *, primary='Анна Примерова', metadata='Анна Примерова', card=True, itemprop=False):
    signature = ('<span itemprop="author" itemscope itemtype="https://schema.org/Person">'
                 '<span itemprop="name">' + primary + '</span></span>') if card else ''
    attr = ' itemprop="articleBody"' if itemprop else ' class="article-content"'
    return ('<html><head><meta name="author" content="' + metadata + '"></head><body>'
            '<article itemscope itemtype="https://schema.org/Article"><h1>Учебная статья</h1>'
            + signature + '<div' + attr + '><p>Собственная вводная.</p>' + body + '<p>Собственное заключение.</p></div></article></body></html>')


def invitation(text='Если вы тоже хотите решить задачу, обращайтесь за помощью к нашей команде.'):
    text = text.replace('обращайтесь', '<a href="/services/example/">обращайтесь</a>')
    return '<div class="incut"><p>' + text + '</p></div>'


def promo():
    return '<div class="bytheway" data-img="cover.png"><span>Отдельное предложение услуги.</span><a class="btwred" href="/services/example/">Подробнее</a></div>'


class SignedInsertsTest(unittest.TestCase):
    url = 'https://texterra.ru/blog/example.html'

    def check_unchanged(self, source, url=None):
        self.assertEqual(extract(source, url or self.url)[0], previous(source, url or self.url)[0])

    def test_other_signed_guest_is_removed_with_own_prose_and_external_tail_preserved(self):
        source = page(comment() + 'Собственная внешняя мысль.')
        before, old = previous(source, self.url)
        clean, meta = extract(source, self.url)
        self.assertIn('Отдельная подписанная реплика.', before.raw)
        self.assertNotIn('Отдельная подписанная реплика.', clean.raw)
        for text in ['Собственная вводная.', 'Собственная внешняя мысль.', 'Собственное заключение.']:
            self.assertEqual(clean.raw.count(text), 1)
        self.assertEqual(meta['removed_signed_guest_insertions'], 1)
        self.assertEqual(meta['clean_version'], VERSION)
        for key in ['author', 'author_method', 'title', 'date']:
            self.assertEqual(meta.get(key), old.get(key))

    def test_primary_author_comment_is_kept_even_with_trailing_role_delimiter(self):
        source = page(comment(name='Анна Примерова, '))
        self.check_unchanged(source)
        _, meta = extract(source, self.url)
        self.assertEqual(meta['kept_primary_signed_insertions'], 1)
        self.assertEqual(meta['removed_signed_guest_insertions'], 0)

    def test_position_and_portrait_are_optional_but_nonempty_name_is_required(self):
        clean, meta = extract(page(comment(position='')), self.url)
        self.assertNotIn('Отдельная подписанная реплика.', clean.raw)
        self.assertEqual(meta['removed_signed_guest_insertions'], 1)
        self.check_unchanged(page(comment(name='')))

    def test_missing_conflicting_or_multiple_primary_cards_do_not_guess_author(self):
        for source in [page(comment(), card=False), page(comment(), metadata='Вера Иная'),
                       page(comment()).replace('</article>', '<span itemprop="author" itemtype="https://schema.org/Person"><span itemprop="name">Вера Иная</span></span></article>')]:
            with self.subTest(source=source):
                self.check_unchanged(source)
                _, meta = extract(source, self.url)
                self.assertEqual(meta['unresolved_signed_insertions'], 1)

    def test_signed_outer_body_or_nested_quote_cannot_be_deleted_as_one_guest(self):
        for body in [comment().replace('<div class="text">', 'Своя проза вне цитаты.<div class="text">'),
                     '<blockquote>' + comment() + '</blockquote>',
                     '<div>' + comment() + '</div>',
                     comment().replace('</div></div>', '</div><p>Своя мысль рядом с чужой.</p></div>'),
                     comment().replace('</p>', '</p><table><tr><td>Данные</td></tr></table>'),
                     comment().replace('<p>', '<p itemprop="author">')]:
            with self.subTest(body=body):
                self.check_unchanged(page(body))

    def test_reference_facts_keep_published_names_positions_and_text_without_deciding_identity(self):
        source = page(comment());tree = html.fromstring(source);main, = tree.xpath('//div[@class="article-content"]')
        before = html.tostring(tree)
        facts = speaker_facts(main, 'texterra.ru')
        self.assertEqual(facts['primary_author'], 'Анна Примерова')
        self.assertEqual(facts['insertions'][0]['data_name'], 'Борис Тестов')
        self.assertEqual(facts['insertions'][0]['data_position'], 'Инженер команды')
        self.assertEqual(facts['insertions'][0]['text'], 'Отдельная подписанная реплика.')
        self.assertEqual(html.tostring(tree), before)
        self.assertEqual(speaker_facts(main, 'example.test'), dict(primary_author=None, insertions=[]))

    def test_separate_service_invitation_is_removed_but_other_paragraphs_survive(self):
        body = invitation().replace('</div>', '<p>Собственное объяснение внутри той же врезки.</p></div>')
        clean, meta = extract(page(body), self.url)
        self.assertNotIn('обращайтесь за помощью', clean.raw)
        self.assertIn('Собственное объяснение внутри той же врезки.', clean.raw)
        self.assertEqual(meta['removed_service_invitations'], 1)

    def test_mixed_explanation_or_hypothetical_quoted_invitation_is_kept(self):
        for body in [invitation('Если вы хотите решить задачу, обращайтесь за помощью к команде. Ограничение составляет семь дней.'),
                     '<blockquote>' + invitation() + '</blockquote>',
                     invitation().replace('<div class="incut">', '<div>'),
                     invitation().replace('Если вы тоже хотите', 'Например, если вы хотите'),
                     invitation().replace('<p>', '<p cite="https://example.test/source">')]:
            with self.subTest(body=body):
                self.check_unchanged(page(body))

    def test_unknown_service_destination_does_not_authorize_removal(self):
        for target in ['https://foreign.test/services/example/', '/blog/example.html',
                       'https://texterra.ru:443/services/example/', 'https://@texterra.ru/services/example/',
                       '/services/example/?redirect=elsewhere', '/services/example/#details']:
            with self.subTest(target=target):
                self.check_unchanged(page(invitation().replace('/services/example/', target)))

    def test_explicit_article_body_promo_is_removed_without_requirements_on_unrelated_body_class(self):
        source = page(promo() + 'Собственная мысль после карточки.', itemprop=True)
        before, _ = previous(source, self.url)
        self.assertIn('Отдельное предложение услуги.', before.raw)
        clean, meta = extract(source, self.url)
        self.assertNotIn('Отдельное предложение услуги.', clean.raw)
        self.assertIn('Собственная мысль после карточки.', clean.raw)
        self.assertEqual(meta['removed_article_body_promos'], 1)

    def test_own_warning_example_product_price_and_plain_offer_are_not_removed_by_lexical_similarity(self):
        source = page('<div class="panel default"><h2>INFO</h2><p>Цена продукта важна для расчёта.</p></div>'
                      '<p>Предлагаем клиентам новый вариант.</p><p>Если условие выполнено, используйте другую схему.</p>')
        self.check_unchanged(source)

    def test_html_comments_between_roles_do_not_break_cleaning_or_lose_own_tail(self):
        for itemprop in [False, True]:
            source = page('<!-- служебный маркер -->Собственная мысль после комментария.'
                          + comment() + invitation(), itemprop=itemprop)
            with self.subTest(itemprop=itemprop):
                clean, meta = extract(source, self.url)
                self.assertIn('Собственная мысль после комментария.', clean.raw)
                self.assertNotIn('Отдельная подписанная реплика.', clean.raw)
                self.assertEqual(meta['removed_signed_guest_insertions'], 1)
                self.assertEqual(meta['removed_service_invitations'], 1)

    def test_removing_guest_does_not_join_own_words_before_and_after_block(self):
        source = page('Собственный тезис' + comment() + 'и собственное уточнение.')
        clean, _ = extract(source, self.url)
        self.assertIn('Собственный тезис и собственное уточнение.', clean.raw)

    def test_unrelated_publisher_and_unknown_scope_keep_previous(self):
        self.check_unchanged(page(comment() + invitation()), 'https://example.test/article')
        self.check_unchanged(page(comment()).replace('class="article-content"', 'class="unknown"'))

    def test_previous_table_repair_code_count_and_keyboard_markup_are_preserved(self):
        table = '<table><tr><th>Первый</th><th>Второй</th></tr><tr><td><ul><li>Свой пункт.</li></ul></td><td>7</td></tr></table>'
        source = page(table + '<p>Нажмите <Alt + Tab>.</p><pre>run()</pre>' + comment())
        before, _ = previous(source, self.url)
        clean, meta = extract(source, self.url)
        self.assertIn('Свой пункт.', clean.raw)
        self.assertIn('<Alt + Tab>', clean.raw)
        self.assertEqual(clean.code_blocks, before.code_blocks)
        self.assertEqual(meta['preserved_list_cell_tables'], 1)
        self.assertEqual(meta['recovered_keyboard_chord_markup'], 1)

    def test_real_builder_dispatches_v32_with_completeness_policy(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='texterra.ru', source=page(comment() + invitation()),
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertNotIn('Отдельная подписанная реплика.', raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['removed_signed_guest_insertions'], 1)
        self.assertEqual(summary['clean_version'], VERSION)


if __name__ == '__main__':
    unittest.main()
