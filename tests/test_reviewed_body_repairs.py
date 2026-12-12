"""Проверенные роли: точные сведения, цитаты, реклама и интерфейс."""
from dataclasses import replace
from html import escape
import unittest
from unittest.mock import patch

from bench.candidates import native_body_repairs as parent
from bench.candidates import reviewed_body_repairs as candidate
from test_native_caption_repairs import texterra, T
from test_native_service_repairs import generic


def offer():
    return ('<div class="incut"><p>За подробным разбором обращайтесь в «Текстерру». '
            'Наши специалисты разработают <a href="/services/writing/">текст</a> и '
            '<a href="/services/editing/">редактуру</a>.</p></div>')


def blog_table(style='background-color: white; color: orange; line-height: 20.25px;'):
    return ('<table class="tr-caption-container" style="text-align: center;">'
            '<tr><td><img src="fruit.png"></td></tr>'
            '<tr><td class="tr-caption"><span style="' + style + '">'
            'Плоды сорта Звезда в контейнере 7л.</span></td></tr></table>')


class ReviewedBodyRepairsTest(unittest.TestCase):
    def same_parent(self, body, url=T):
        source = texterra(body)
        old = parent.extract(source, url)
        clean, meta = candidate.extract(source, url)
        self.assertEqual(clean, old[0])
        self.assertEqual(parent.extract(source, url), old)
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 0)
        return clean, meta

    def test_caption_without_player_preserves_quantities_links_and_punctuation(self):
        label = 'Пример измерения. Цена более 19 тыс. рублей; это предварительная оценка.'
        source = texterra('<p class="text_under_video">' + label + '</p>')
        old = parent.extract(source, T)
        clean, meta = candidate.extract(source, T)
        self.assertNotIn(label, old[0].raw)
        self.assertIn(label, clean.raw)
        self.assertIn('До сравнения.', clean.raw)
        self.assertIn('После сравнения.', clean.raw)
        self.assertEqual(clean.code_blocks, old[0].code_blocks)
        self.assertEqual(meta['restored_reviewed_media_captions'], 1)
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 0)
        self.assertEqual(candidate.recover(source, T, *old), (clean, meta))

    def test_quote_hidden_and_unsafe_caption_are_not_promoted(self):
        for body in ['<blockquote><p class="text_under_video">Чужой пример.</p></blockquote>',
                     '<p class="text_under_video" hidden>Скрытый пример.</p>',
                     '<p class="text_under_video" onclick="run()">Опасный пример.</p>']:
            with self.subTest(body=body):
                self.same_parent(body)

    def test_blog_caption_with_ordinary_line_height_keeps_volume_and_variety(self):
        url = 'https://garden.blogspot.com/post'
        source = generic(blog_table(), role='post-body entry-content')
        old = parent.extract(source, url)
        clean, meta = candidate.extract(source, url)
        self.assertNotIn('сорта Звезда', old[0].raw)
        self.assertIn('Плоды сорта Звезда в контейнере 7л.', clean.raw)
        self.assertIn('До вставки.', clean.raw)
        self.assertEqual(meta['restored_reviewed_blog_captions'], 1)
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 0)
        self.assertEqual(candidate.recover(source, url, *old), (clean, meta))

    def test_blog_hidden_css_and_real_data_table_remain_unchanged(self):
        url = 'https://garden.blogspot.com/post'
        for body in [blog_table('display:none;'), blog_table('line-height:0px;'),
                     blog_table('background-color:url(image);'),
                     blog_table().replace('tr-caption-container', 'results'),
                     blog_table().replace('<td><img', '<td>Табличные данные.<img')]:
            with self.subTest(body=body):
                source = generic(body, role='post-body entry-content')
                old = parent.extract(source, url)
                self.assertEqual(candidate.extract(source, url)[0], old[0])

    def test_credit_parts_distinguish_subject_from_source(self):
        for value, keep in [('Вид здания. Автор фото: Мария Образцова', 'Вид здания.'),
                            ('Помощь пациентам. Источник: «Фонд»', 'Помощь пациентам.'),
                            ('Пример письма. Скриншот с сайта Portal «Компании Пример»', 'Пример письма.')]:
            with self.subTest(value=value):
                self.assertEqual(candidate.credit_parts(value), (keep, value[len(keep):]))
        for value in ['Скриншот с сайта ведомства с разными категориями.',
                      'Источник: объяснение автора о том, как читать снимок.',
                      'Фото команды и объяснение результата',
                      'Слова автора. Мария Образцова']:
            self.assertIsNone(candidate.credit_parts(value))

    def test_mixed_image_credit_keeps_descriptive_sentences(self):
        label = 'Поддельное письмо требует денег. Скриншот с сайта Example «Лаборатории Пример»'
        image = '<div><img src="letter.png" alt="' + escape(label, quote=True) + '" title="' + escape(label, quote=True) + '"></div>'
        source = texterra(image)
        old = parent.extract(source, T)
        clean, meta = candidate.extract(source, T)
        self.assertIn('Скриншот с сайта', old[0].raw)
        self.assertIn('Поддельное письмо требует денег.', clean.raw)
        self.assertNotIn('Скриншот с сайта', clean.raw)
        self.assertEqual(meta['trimmed_reviewed_caption_credits'], 1)
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 0)

    def test_credit_words_in_prose_or_quote_remain(self):
        for body in ['<p>Вид здания. Автор фото: Мария Образцова</p>',
                     '<figure><figcaption>«Слова автора». Источник: «Книга»</figcaption></figure>',
                     '<blockquote><figure><figcaption>Слова автора. Источник: «Книга»</figcaption></figure></blockquote>']:
            with self.subTest(body=body):
                self.same_parent(body)

    def test_updater_line_is_removed_only_from_first_italic_paragraph(self):
        source = texterra('').replace('<p>До сравнения.</p>',
                                     '<p><em>Обновила Мария Образцова.</em></p><p>До сравнения.</p>')
        clean, meta = candidate.extract(source, T)
        self.assertNotIn('Обновила Мария Образцова', clean.raw)
        self.assertIn('До сравнения.', clean.raw)
        self.assertEqual(meta['removed_reviewed_updater_lines'], 1)
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 0)
        for body in ['<p><em>Обновила Мария Образцова.</em></p>',
                     '<p>Обновила Мария Образцова настройки сайта.</p>']:
            self.same_parent(body)

    def test_standalone_multi_link_and_bare_text_offers_are_removed(self):
        for body in [offer(), '<div class="incut">Обратитесь в TexTerra. Мы '
                     '<a href="/services/development/">разработаем помощника</a> для вашей компании.</div>',
                     '<div class="incut"><p>Этому специалисты TexTerra учат на онлайн-курсе '
                     '<a href="https://teachline.ru/courses/design/">«Дизайн»</a>.</p></div>']:
            with self.subTest(body=body):
                source = texterra(body)
                old = parent.extract(source, T)
                clean, meta = candidate.extract(source, T)
                self.assertNotEqual(clean.raw, old[0].raw)
                self.assertIn('После сравнения.', clean.raw)
                self.assertEqual(meta['removed_reviewed_service_offers'], 1)
                self.assertEqual(meta['unresolved_reviewed_body_repairs'], 0)

    def test_separate_service_paragraph_requires_whole_offer_and_own_destination(self):
        body = '<p>Вам нужны новые тексты? <a href="/services/writing/">Обращайтесь </a>за услугами редактора.</p>'
        source = generic(body)
        clean, meta = candidate.extract(source, T)
        self.assertNotIn('Вам нужны', clean.raw)
        self.assertEqual(meta['removed_reviewed_service_offers'], 1)
        clean, meta = candidate.extract(texterra(body), T)
        self.assertNotIn('Вам нужны', clean.raw)
        self.assertIn('После сравнения.', clean.raw)
        self.same_parent(body.replace('Вам нужны новые тексты?', 'Мы улучшили свои тексты.'))

    def test_quotes_examples_foreign_links_and_integrated_case_offer_survive(self):
        for body in ['<blockquote>' + offer() + '</blockquote>',
                     offer().replace('За подробным', 'Пример: за подробным'),
                     offer().replace('/services/', 'https://elsewhere.test/services/'),
                     '<p>В нашем кейсе разработали сайт. Обратитесь к нам за консультацией.</p>',
                     '<div class="incut">В любой ситуации оставайтесь человеком.</div>',
                     '<div class="incut">Материал подготовлен по уроку '
                     '<a href="https://teachline.ru/courses/design/">автора курса</a>.</div>']:
            with self.subTest(body=body):
                self.same_parent(body)

    def test_related_card_removed_actual_video_and_caption_preserved(self):
        card = '<div class="readblogmore video"><a href="https://youtu.be/example">Другое видео</a></div>'
        source = texterra(card + '<div><iframe src="https://video.example.test/post"></iframe></div>'
                          '<p class="text_under_video">Результат 12 заявок за 900 рублей.</p>')
        clean, meta = candidate.extract(source, T)
        self.assertNotIn('Другое видео', clean.raw)
        self.assertIn('Результат 12 заявок за 900 рублей.', clean.raw)
        self.assertEqual(meta['removed_reviewed_video_cards'], 1)
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 0)
        self.same_parent('<p>Смотрите <a href="https://youtu.be/example">другое видео</a> для сравнения.</p>')

    def test_only_matching_removed_widget_may_resolve_old_diagnostic(self):
        card = '<div class="readblogmore video"><a href="https://youtu.be/example">Другое видео</a></div>'
        source = texterra(card)
        clean, meta = candidate.extract(source, T)
        self.assertNotIn('Другое видео', clean.raw)
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 0)
        old = parent.extract(source, T)
        self.assertEqual(meta['resolved_reviewed_widget_diagnostics'],
                         old[1]['unresolved_related_widgets'] - meta['unresolved_related_widgets'])
        source = texterra('<p class="text_under_video">Результат 12 заявок.</p>')
        old = parent.extract(source, T)
        with patch.object(candidate.parent, 'extract', return_value=(old[0], old[1] | dict(unresolved_related_widgets=5))):
            clean, meta = candidate.recover(source, T, *old)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 1)

    def test_instagram_navigation_removed_quoted_content_and_attribution_kept(self):
        href = 'https://www.instagram.com/p/Example/'
        body = ('<blockquote class="instagram-media" data-instgrm-permalink="' + href + '">'
                '<a href="' + href + '?utm_campaign=loading"><div>' + candidate.NAVIGATION + '</div></a>'
                '<p>Наш результат — 17 заявок.</p><p>Публикация от команды (@example)</p></blockquote>')
        source = texterra(body)
        clean, meta = candidate.extract(source, T)
        self.assertNotIn(candidate.NAVIGATION, clean.raw)
        self.assertIn('Наш результат — 17 заявок.', clean.raw)
        self.assertIn('Публикация от команды (@example)', clean.raw)
        self.assertEqual(meta['removed_reviewed_embed_navigation'], 1)
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 0)
        self.same_parent('<p>' + candidate.NAVIGATION + ' — подпись кнопки в нашем примере.</p>')

    def test_parent_hold_and_preservation_failure_do_not_change_original(self):
        source = texterra('<p class="text_under_video">Результат 12 заявок.</p>')
        old = parent.extract(source, T)
        held = old[1] | dict(unresolved_native_body_repairs=1)
        clean, meta = candidate.recover(source, T, old[0], held)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['unresolved_native_body_repairs'], 1)
        with patch.object(candidate.parent, 'extract', return_value=(replace(old[0], raw='Потеряны слова.'), old[1])):
            clean, meta = candidate.recover(source, T, *old)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 1)
        with self.assertRaises(ValueError):
            candidate.recover(source, T, old[0], old[1] | dict(clean_version='unknown'))
