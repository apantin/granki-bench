"""Синтетические проверки медиатекста, рекламы, UI и неизменности v58."""
from dataclasses import replace
from html import escape
import unittest
from unittest.mock import patch

from bench.candidates import norm_extraction as parent
from bench.candidates.native_body_repairs import extract, recover, VERSION
from test_native_caption_repairs import texterra, T
from test_native_service_repairs import generic, L


def image(label, title=None):
    return ('<div><a href="picture.png"><img src="picture.png" alt="'
            + escape(label, quote=True) + '" title="'
            + escape(label if title is None else title, quote=True) + '"></a></div>')


def offer(link='/services/reputation/'):
    return ('<div class="incut">Настроить <a href="' + link
            + '">репутацию компании</a> помогут в TexTerra.'
            ' Среди наших клиентов — «Пример».</div>')


def counter():
    return '<section><time>Дата</time><div><span>Просмотры: </span> <span>27</span></div></section>'


class NativeBodyRepairsTest(unittest.TestCase):
    def assert_parent_same(self, source, url=T):
        old = parent.extract(source, url)
        clean, meta = extract(source, url)
        self.assertEqual(clean, old[0])
        self.assertEqual(parent.extract(source, url), old)
        self.assertEqual(meta['unresolved_native_body_repairs'], 0)
        return clean, meta

    def test_alt_restores_example_and_qualification_without_touching_prose(self):
        label = 'Первый пример: два режима дают девять вариантов. Это предварительная оценка.'
        source = texterra(image(label))
        old = parent.extract(source, T)
        clean, meta = extract(source, T)
        self.assertNotIn(label, old[0].raw)
        self.assertIn(label, clean.raw)
        self.assertIn('До сравнения.', clean.raw)
        self.assertIn('После сравнения.', clean.raw)
        self.assertEqual(clean.code_blocks, old[0].code_blocks)
        self.assertEqual(meta['restored_native_alt_captions'], 1)
        self.assertEqual(meta['unresolved_native_body_repairs'], 0)
        self.assertEqual(meta['clean_version'], VERSION)
        self.assertEqual(parent.extract(source, T), old)

    def test_paired_images_and_existing_caption_are_not_duplicated(self):
        label = 'Два варианта одного экрана.'
        source = texterra('<div>' + image(label) + image(label) + '</div>')
        clean, meta = extract(source, T)
        self.assertEqual(clean.raw.count(label), 1)
        self.assertEqual(meta['restored_native_alt_captions'], 1)
        clean, meta = self.assert_parent_same(texterra(image(label) + '<p>' + label + '</p>'))
        self.assertEqual(clean.raw.count(label), 1)
        self.assertEqual(meta['restored_native_alt_captions'], 0)

    def test_hidden_quote_unsafe_credit_filename_and_disagreement_are_untouched(self):
        for value in [image('Описание примера.', 'Другой пример.'),
                      '<blockquote>' + image('Чужой пример.') + '</blockquote>',
                      '<div hidden>' + image('Скрытый пример.') + '</div>',
                      image('Фото: Анна Примерова'), image('снимок.png (900x600)'),
                      image('Открыть изображение'),
                      image('Описание примера.').replace('<img ', '<img onclick="run()" ')]:
            with self.subTest(value=value):
                self.assert_parent_same(texterra(value))

    def test_video_results_are_preserved_after_real_embed_not_by_class_alone(self):
        label = 'Получили 92 перехода за 700 рублей, среднее время 3:12.'
        body = '<div><iframe src="https://media.example.test/movie"></iframe></div>'
        body += '<p class="text_under_video">' + label + '</p>'
        source = texterra(body)
        old = parent.extract(source, T)
        clean, meta = extract(source, T)
        self.assertNotIn(label, old[0].raw)
        self.assertIn(label, clean.raw)
        self.assertEqual(meta['restored_native_embed_captions'], 1)
        self.assertEqual(meta['unresolved_native_body_repairs'], 0)
        for unknown in ['<p>Пример в прозе.</p>', '<div>Соседняя проза.<iframe></iframe></div>']:
            self.assert_parent_same(texterra(unknown + '<p class="text_under_video">' + label + '</p>'))

    def test_blogspot_typed_caption_added_without_turning_data_table_into_code(self):
        body = ('<table class="tr-caption-container" style="margin-left: auto; margin-right: auto;">'
                '<tbody><tr><td><img src="garden.png"></td></tr>'
                '<tr><td class="tr-caption" style="text-align: center;">Первый урожай сада.</td></tr></tbody></table>')
        url = 'https://garden.blogspot.com/post'
        source = generic(body, role='post-body entry-content')
        old = parent.extract(source, url)
        clean, meta = extract(source, url)
        self.assertNotIn('Первый урожай сада.', old[0].raw)
        self.assertIn('Первый урожай сада.', clean.raw)
        self.assertEqual(meta['restored_blogspot_captions'], 1)
        self.assertEqual(meta['unresolved_native_body_repairs'], 0)
        for changed in [body.replace('tr-caption-container', 'results'),
                        body.replace('Первый урожай сада.', 'Фото: Анна Примерова'),
                        body.replace('<td><img', '<td>Данные таблицы.<img'),
                        '<blockquote>' + body + '</blockquote>']:
            with self.subTest(changed=changed):
                self.assert_parent_same(generic(changed, role='post-body entry-content'), url)

    def test_separate_service_offer_removed_with_prose_and_quotes_preserved(self):
        source = texterra(offer() + '<blockquote>Обсуждаем рекламный пример.</blockquote>')
        old = parent.extract(source, T)
        clean, meta = extract(source, T)
        self.assertIn('помогут в TexTerra', old[0].raw)
        self.assertNotIn('помогут в TexTerra', clean.raw)
        self.assertIn('Обсуждаем рекламный пример.', clean.raw)
        self.assertIn('После сравнения.', clean.raw)
        self.assertEqual(meta['removed_native_service_incuts'], 1)
        self.assertEqual(meta['unresolved_native_body_repairs'], 0)

    def test_blogspot_caption_in_word_layout_wrapper_keeps_all_body_words(self):
        table = ('<table class="tr-caption-container"><tr><td><span style="font-family: Arial, Helvetica, sans-serif; font-size: large;">'
                 '<img src="plant.png"></span></td></tr><tr><td class="tr-caption">'
                 '<span style="color: purple; font-family: Arial, Helvetica, sans-serif; font-size: large;">'
                 'Созревшие плоды сада.</span></td></tr></table>')
        url = 'https://garden.blogspot.com/post'
        body = '<div style="text-align: left;"><div style="margin-bottom: 0.0001pt;">' + table + '</div></div>'
        source = generic(body + '<p>Заключение автора.</p>', role='post-body entry-content')
        clean, meta = extract(source, url)
        self.assertIn('Созревшие плоды сада.', clean.raw)
        self.assertIn('Заключение автора.', clean.raw)
        self.assertEqual(meta['restored_blogspot_captions'], 1)
        self.assertEqual(meta['unresolved_native_body_repairs'], 0)
        for style in ['display:none;', 'margin-bottom:-1pt;', 'opacity:0;']:
            self.assert_parent_same(generic(body.replace('margin-bottom: 0.0001pt;', style),
                                           role='post-body entry-content'), url)
        for style in ['font-size:0;', 'color:transparent;', 'font-family:url(font);']:
            self.assert_parent_same(generic(body.replace('font-size: large;', style),
                                           role='post-body entry-content'), url)

    def test_brand_link_class_or_quotation_alone_does_not_remove_author_text(self):
        for body in [offer().replace('incut', 'explanation'),
                     offer('https://elsewhere.test/services/help'),
                     offer().replace('Настроить', 'Пример: настроить'),
                     '<blockquote>' + offer() + '</blockquote>',
                     offer().replace('помогут в TexTerra', 'нам помогли в TexTerra'),
                     '<div class="incut">Мой опыт с <a href="/services/help/">услугой</a>.</div>']:
            with self.subTest(body=body):
                self.assert_parent_same(texterra(body))

    def test_copied_header_counter_removed_but_comment_names_and_dates_remain(self):
        source = generic(counter() + '<p>Анна, 2019: это содержательное пояснение.</p>', role='MESS')
        clean, meta = extract(source, L)
        self.assertNotIn('Просмотры:', clean.raw)
        self.assertIn('Анна, 2019: это содержательное пояснение.', clean.raw)
        self.assertEqual(meta['removed_native_view_counters'], 1)
        self.assertEqual(meta['unresolved_native_body_repairs'], 0)
        for body in [counter().replace('<time>Дата</time>', ''),
                     '<blockquote>' + counter() + '</blockquote>',
                     '<p>В примере счётчик «Просмотры: 27».</p>',
                     counter().replace('<span>27</span>', '<span>27 примеров</span>')]:
            self.assert_parent_same(generic(body, role='MESS'), L)

    def test_new_words_or_changed_old_hold_fall_back_to_exact_parent(self):
        source = texterra(image('Описанный пример.'))
        old, metadata = parent.extract(source, T)
        for result in [(replace(old, raw=old.raw + '\nЧужое добавление.'), metadata),
                       (old, metadata | {'unresolved_data_tables': 1})]:
            with self.subTest(result=result):
                with patch('bench.candidates.native_body_repairs.parent.extract', return_value=result):
                    clean, meta = recover(source, T, old, metadata)
                self.assertEqual(clean, old)
                self.assertEqual(meta['unresolved_native_body_repairs'], 1)
        with self.assertRaises(ValueError):
            recover(source, T, old, metadata | {'clean_version': 'other'})

    def test_full_and_cached_repair_agree_and_other_publisher_is_unchanged(self):
        source = texterra(image('Содержательная подпись.') + offer())
        self.assertEqual(extract(source, T), recover(source, T, *parent.extract(source, T)))
        self.assert_parent_same(source, 'https://example.test/article')


if __name__ == '__main__':
    unittest.main()
