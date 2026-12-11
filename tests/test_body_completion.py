"""Содержательные подписи, нормативные ссылки и границы служебных ролей."""
from dataclasses import replace
from html import escape
import unittest
from unittest.mock import patch

from bench.candidates import body_completion as candidate, reviewed_body_repairs as parent
from test_native_caption_repairs import texterra, T
from test_native_service_repairs import generic


def offer(label='Если возникли сложности, отчёты можно доверить нам.'):
    return '<div class="incut"><p><a href="/services/reports/">' + label + '</a></p></div>'


def image_caption(label):
    return ('<div><a href="photo.jpg"><img src="photo.jpg" alt="'
            + escape(label, quote=True) + '" title="' + escape(label, quote=True) + '"></a></div>')


class BodyCompletionTest(unittest.TestCase):
    def unchanged(self, source, url=T):
        old = parent.extract(source, url)
        clean, meta = candidate.extract(source, url)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['unresolved_body_completion'], 0)
        self.assertEqual(parent.extract(source, url), old)
        return clean, meta

    def test_isolated_service_incuts_removed_but_prose_examples_quotes_and_external_links_stay(self):
        for label in ['Если возникли сложности, отчёты можно доверить нам.',
                      'Нет времени на проверку? Приведем клиентов в течение месяца.']:
            source = texterra(offer(label))
            old = parent.extract(source, T)
            clean, meta = candidate.extract(source, T)
            self.assertIn(label, old[0].raw)
            self.assertNotIn(label, clean.raw)
            self.assertIn('После сравнения.', clean.raw)
            self.assertEqual(meta['removed_completion_service_offers'], 1)
            self.assertEqual(candidate.recover(source, T, *old), (clean, meta))
        for body in [offer().replace('incut', 'analysis'),
                     '<blockquote>' + offer() + '</blockquote>',
                     offer('Пример: если возникли сложности, отчёты можно доверить нам.'),
                     offer().replace('/services/reports/', 'https://other.example/services/reports/'),
                     offer().replace('</p>', '</p><p>Автор сравнивает два подхода.</p>')]:
            self.unchanged(texterra(body))

    def test_screenshot_credit_trim_preserves_description_and_does_not_trim_integral_or_quoted_text(self):
        label = 'Интерфейс показывает стоимость. Скриншот пользователя «Сообщество»'
        source = texterra(image_caption(label))
        old = parent.extract(source, T)
        clean, meta = candidate.extract(source, T)
        self.assertIn(label, old[0].raw)
        self.assertIn('Интерфейс показывает стоимость.', clean.raw)
        self.assertNotIn('Скриншот пользователя', clean.raw)
        self.assertEqual(meta['trimmed_completion_credits'], 1)
        for body in [image_caption('Пример письма от пользователя «Сообщество»'),
                     image_caption('«Реплика участника». Скриншот пользователя «Сообщество»'),
                     '<p>' + label + '</p>',
                     '<blockquote>' + image_caption(label) + '</blockquote>']:
            self.unchanged(texterra(body))

    def test_parenthesized_media_source_requires_native_figure_and_actual_media_link(self):
        caption = ('Устройство в сборе (источник <a href="https://media.example.org/image#/media/one">'
                   'media.example.org</a>)')
        body = '<figure><img><img><figcaption><em>' + caption + '</em></figcaption></figure>'
        source = generic(body)
        old = parent.extract(source, T)
        clean, meta = candidate.extract(source, T)
        self.assertIn('источник media.example.org', old[0].raw)
        self.assertIn('Устройство в сборе', clean.raw)
        self.assertNotIn('источник media.example.org', clean.raw)
        self.assertEqual(meta['trimmed_completion_credits'], 1)
        for modified in [body.replace('#/media/one', '#research'),
                         body.replace('Устройство в сборе', '«Слова собеседника»'),
                         '<blockquote>' + body + '</blockquote>',
                         body.replace('<figure>', '<figure><p>Объяснение автора.</p>')]:
            self.unchanged(generic(modified))

    def test_complex_media_caption_keeps_state_year_and_numbers(self):
        label = 'Состояние композиции после настройки с 2011 года'
        for caption in ['<strong><em>' + label + '</em></strong><br>',
                        '<span class="content-image-caption__title"><p>' + label + '</p></span>']:
            source = generic('<figure><img><img><figcaption>' + caption + '</figcaption></figure>')
            old = parent.extract(source, T)
            clean, meta = candidate.extract(source, T)
            self.assertNotIn(label, old[0].raw)
            self.assertIn(label, clean.raw)
            self.assertEqual(meta['restored_completion_captions'], 1)
            self.assertEqual(meta['unresolved_body_completion'], 0)

    def test_static_noscript_fallback_caption_and_parenthetical_credit(self):
        media = '<noscript><img src="one.jpg"></noscript><img data-src="one.jpg">'
        source = generic('<figure>' + media + '<figcaption><strong><em>'
                         'Состояние после настройки 24 каналов</em></strong><br></figcaption></figure>')
        clean, meta = candidate.extract(source, T)
        self.assertIn('Состояние после настройки 24 каналов', clean.raw)
        self.assertEqual(meta['restored_completion_captions'], 1)
        self.assertEqual(meta['unresolved_body_completion'], 0)
        caption = ('Устройство в сборе (источник <a href="https://media.example.org/image#/media/one">'
                   'media.example.org</a>)')
        clean, meta = candidate.extract(generic('<figure>' + media + '<figcaption><em>'
                                                + caption + '</em></figcaption></figure>'), T)
        self.assertIn('Устройство в сборе', clean.raw)
        self.assertNotIn('источник media.example.org', clean.raw)
        self.assertEqual(meta['trimmed_completion_credits'], 1)

    def test_neighboring_caption_of_static_image_widget_keeps_year(self):
        body = ('<figure><div class="l-island-c"><div class="content-image">'
                '<div class="andropov_image" data-image-src="https://images.example.org/one.jpg" '
                'style="max-width:900px;"><div class="andropov_image__inner" '
                'style="padding-bottom:40%;background:linear-gradient(90deg,#ffffff,#aaaaaa);"></div>'
                '</div></div></div><div class="l-island-a"><figcaption class="content-image-caption">'
                '<span class="content-image-caption__title"><p>Изменения спроса с 2007 года</p></span>'
                '</figcaption></div></figure>')
        source = generic(body, role='content--full')
        old = parent.extract(source, 'https://vc.ru/example')
        clean, meta = candidate.extract(source, 'https://vc.ru/example')
        self.assertNotIn('Изменения спроса с 2007 года', old[0].raw)
        self.assertIn('Изменения спроса с 2007 года', clean.raw)
        self.assertEqual(meta['restored_completion_captions'], 1)
        self.assertEqual(meta['unresolved_body_completion'], 0)

    def test_restoring_caption_does_not_reintroduce_a_credit_already_trimmed_by_parent(self):
        for label in ['Вид здания. Автор фото: Мария Образцова',
                      'Вид здания, источник: Example.org']:
            body = ('<figure><img alt="' + escape(label, quote=True) + '" title="'
                    + escape(label, quote=True) + '"><figcaption>' + label + '</figcaption></figure>')
            source = generic(body)
            old = parent.extract(source, T)
            clean, meta = candidate.extract(source, T)
            self.assertEqual(clean, old[0])
            self.assertEqual(meta['unresolved_body_completion'], 0)

    def test_caption_with_other_prose_hidden_content_or_speaker_context_is_not_promoted(self):
        for body in ['<figure><img><p>Автор поясняет пример.</p><figcaption>Состояние окна.</figcaption></figure>',
                     '<figure hidden><img><figcaption>Состояние окна.</figcaption></figure>',
                     '<figure><img><blockquote>Чужая реплика.</blockquote><figcaption>Имя собеседника.</figcaption></figure>',
                     '<blockquote><figure><img><figcaption>Имя собеседника.</figcaption></figure></blockquote>']:
            self.unchanged(generic(body))

    def test_alt_without_title_restores_only_substantive_visible_single_image_description(self):
        label = 'Подтверждение заказа: сотрудник перезвонит в течение часа.'
        body = '<div><a href="image"><img src="one.png" alt="' + label + '" title=""></a></div>'
        source = texterra(body)
        old = parent.extract(source, T)
        clean, meta = candidate.extract(source, T)
        self.assertNotIn(label, old[0].raw)
        self.assertIn(label, clean.raw)
        self.assertEqual(meta['restored_completion_captions'], 1)
        for value in ['Открыть изображение', 'image.png', 'Фото: Мария Образцова']:
            self.unchanged(texterra(body.replace(label, value)))
        for modified in ['<blockquote>' + body + '</blockquote>',
                         body.replace('<div>', '<div hidden>'),
                         body.replace('<div>', '<div>Связная проза автора.'),
                         body.replace('title=""', 'title="Иное описание."')]:
            self.unchanged(texterra(modified))

    def test_reference_in_nowrap_aside_restores_dates_without_recovering_related_advertisement(self):
        url = 'https://journal.tinkoff.ru/article/example'
        label = 'Перечень условий получения помощи (2019—2021 гг.)'
        aside = ('<aside><div class="aside__text"><a href="https://laws.example.org/document/77">'
                 '<p>Перечень условий получения помощи (<span style="white-space:nowrap;">'
                 '2019—2021 гг.</span>)</p></a></div></aside>')
        source = generic(aside)
        old = parent.extract(source, url)
        clean, meta = candidate.extract(source, url)
        self.assertNotIn(label, old[0].raw)
        self.assertIn(label, clean.raw)
        self.assertEqual(meta['restored_completion_references'], 1)
        self.assertEqual(meta['unresolved_body_completion'], 0)
        for modified in [aside.replace('white-space:nowrap;', 'display:none;'),
                         aside.replace('<aside>', '<aside class="related">'),
                         aside.replace('<aside>', '<aside><cite>Имя собеседника.</cite>'),
                         aside.replace('Перечень условий', 'Подпишитесь: перечень условий')]:
            self.unchanged(generic(modified), url)

    def test_terminal_map_navigation_removed_only_with_empty_widget_and_without_following_prose(self):
        url = 'https://journal.tinkoff.ru/article/example'
        widget = ('<h2>Что еще почитать об исследованиях</h2><p>Мы собрали статьи на одной карте:</p>'
                  '<div class="featureContainer js-featureContainer" data-conf="not displayed"></div>')
        source = generic(widget)
        old = parent.extract(source, url)
        clean, meta = candidate.extract(source, url)
        self.assertIn('Что еще почитать', old[0].raw)
        self.assertNotIn('Что еще почитать', clean.raw)
        self.assertEqual(meta['removed_completion_navigation'], 2)
        for modified in [widget + '<p>Продолжение авторской статьи.</p>',
                         widget.replace('featureContainer js-featureContainer', 'author-map'),
                         widget.replace('data-conf="not displayed"></div>', 'data-conf="x">Пояснение автора.</div>')]:
            self.unchanged(generic(modified), url)

    def test_unrelated_extraction_change_rolls_back_both_bytes_and_counters(self):
        source = texterra(offer());old = parent.extract(source, T)
        with patch.object(candidate.parent, 'extract', return_value=(replace(old[0], raw=old[0].raw + 'Посторонние слова.'), old[1])):
            clean, meta = candidate.recover(source, T, *old)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['unresolved_body_completion'], 1)
        self.assertTrue(all(meta[k] == 0 for k in candidate.COUNTERS))

    def test_parent_recovery_hold_is_never_cleared(self):
        source = texterra(offer());old = parent.extract(source, T)
        clean, meta = candidate.recover(source, T, old[0], old[1] | {'unresolved_reviewed_body_repairs': 1})
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['unresolved_reviewed_body_repairs'], 1)
        self.assertEqual(meta['removed_completion_service_offers'], 0)
