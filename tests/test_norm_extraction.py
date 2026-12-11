"""Синтетические регрессии ремонта анонса и конечного шаблона CMS."""
from html import escape
import unittest
from unittest.mock import patch

from bench.candidates.norm_extraction import extract, recover, VERSION
from bench.candidates.caption_tables import extract as previous
from test_publication_body import zavtra, xakep

Z = 'https://zavtra.ru/blogs/example'
X = 'https://xakep.ru/example'
TAG = '[authors tempalte="compact"]'


def encoded(text='Собственный анонс.', extra='', photo=''):
    return escape('<p><img src="/media/uploads/example_thumbnail.jpg"' + photo + '></span></p>'
                  '<p>' + text + '</span></p>' + extra)


class NormExtractionTest(unittest.TestCase):
    def test_encoded_own_lead_keeps_words_order_body_and_parent(self):
        source = zavtra('<p>Первый абзац.</p><blockquote>Чужая речь сохранена.</blockquote>'
                        '<pre>print(1)</pre><p>Конец.</p>', encoded('Свой <em>точный</em> анонс.'))
        old, meta = previous(source, Z)
        clean, new = extract(source, Z)
        self.assertIn('<p><img', old.raw)
        self.assertNotIn('<p><img', clean.raw)
        self.assertTrue(clean.raw.startswith('# Основной заголовок\n\nСвой точный анонс.\n\nПервый абзац.'))
        self.assertIn('Чужая речь сохранена.', clean.raw)
        self.assertIn('Конец.', clean.raw)
        self.assertEqual(clean.code_blocks, old.code_blocks)
        self.assertEqual(new['decoded_primary_html_leads'], 1)
        self.assertEqual(new['deduplicated_decoded_leads'], 0)
        self.assertEqual(new['unresolved_norm_extraction'], 0)
        self.assertEqual(new['clean_version'], VERSION)
        self.assertEqual(previous(source, Z), (old, meta))
        for k in ('author', 'author_method', 'title', 'date', 'extraction_method'):
            self.assertEqual(new.get(k), meta.get(k))

    def test_full_typographic_duplicate_removed_even_later_in_body(self):
        source = zavtra('<p>Введение.</p><p>Работа «Новый проект» завершена.</p><p>Конец.</p>',
                        encoded('Работа "Новый проект" завершена.'))
        clean, meta = extract(source, Z)
        self.assertEqual(meta['decoded_primary_html_leads'], 1)
        self.assertEqual(meta['deduplicated_decoded_leads'], 1)
        self.assertTrue(clean.raw.startswith('# Основной заголовок\n\nВведение.'))
        self.assertEqual(clean.raw.count('завершена.'), 1)
        self.assertIn('Работа «Новый проект» завершена.', clean.raw)

    def test_substring_or_quote_is_not_duplicate(self):
        for body in ['<p>Анонс. Дополнительные сведения.</p>', '<blockquote>Анонс.</blockquote>']:
            with self.subTest(body=body):
                clean, meta = extract(zavtra(body, encoded('Анонс.')), Z)
                self.assertEqual(meta['decoded_primary_html_leads'], 1)
                self.assertEqual(meta['deduplicated_decoded_leads'], 0)
                self.assertTrue(clean.raw.startswith('# Основной заголовок\n\nАнонс.'))

    def test_unknown_markup_attribute_hidden_and_meaningful_image_unchanged(self):
        for lead in [encoded(extra='<p>Другой абзац.</p>'),
                     encoded('<code>Пример</code>'), encoded('Текст.', photo=' alt="Описание"'),
                     encoded('Текст.', photo=' onclick="handler()"'),
                     encoded('<span hidden>Скрыто</span>'),
                     encoded('<span itemprop="author">Имя</span>'),
                     encoded('<span style="color:red">Текст</span>'),
                     escape('<p>Пример HTML без миниатюры.</p>')]:
            with self.subTest(lead=lead):
                source = zavtra('<p>Тело.</p>', lead)
                self.assertEqual(extract(source, Z)[0], previous(source, Z)[0])
        source = zavtra('<p>Тело.</p>', encoded()).replace('id="article__header"', 'id="article__header" hidden')
        self.assertEqual(extract(source, Z)[0], previous(source, Z)[0])

    def test_standalone_terminal_shortcode_and_break_tail_preserve_conclusion(self):
        for suffix in ['<p>' + TAG + '</p>', '<p>Заключение.<br>\n' + TAG + '</p>']:
            with self.subTest(suffix=suffix):
                source = xakep('<p>Статья.</p><pre>print(1)</pre>' + suffix)
                clean, meta = extract(source, X)
                self.assertNotIn(TAG, clean.raw)
                self.assertIn('Статья.', clean.raw)
                if 'Заключение' in suffix:
                    self.assertIn('Заключение.', clean.raw)
                self.assertEqual(clean.code_blocks, previous(source, X)[0].code_blocks)
                self.assertEqual(meta['removed_terminal_author_shortcodes'], 1)
                self.assertEqual(meta['unresolved_norm_extraction'], 0)

    def test_template_spelling_single_quotes_and_nested_terminal_wrapper(self):
        source = xakep('<p>Статья.</p><div><p>[authors template=\'profile\']</p></div>')
        clean, meta = extract(source, X)
        self.assertNotIn('[authors', clean.raw)
        self.assertEqual(meta['removed_terminal_author_shortcodes'], 1)

    def test_shortcode_in_prose_quote_code_or_nonterminal_not_removed(self):
        for body in ['<p>Пример: ' + TAG + '</p>', '<blockquote><p>' + TAG + '</p></blockquote>',
                     '<pre>' + TAG + '</pre>', '<p><code>' + TAG + '</code></p>',
                     '<p>' + TAG + '</p><p>Далее.</p>',
                     '<p>' + TAG + '</p>Далее вне абзаца.',
                     '<div><p>' + TAG + '</p></div>Далее вне обёртки.',
                     '<div><p>' + TAG + '</p></div><p>Далее.</p>',
                     '<p>[authors template="compact" extra="value"]</p>',
                     '<p itemprop="author">' + TAG + '</p>',
                     '<p>Заключение.<br>Пример ' + TAG + '</p>']:
            with self.subTest(body=body):
                source = xakep(body)
                self.assertEqual(extract(source, X)[0], previous(source, X)[0])
                self.assertEqual(extract(source, X)[1]['removed_terminal_author_shortcodes'], 0)

    def test_unrelated_host_or_unbound_native_scope_untouched(self):
        source = xakep('<p>Содержание.</p><p>' + TAG + '</p>')
        self.assertEqual(extract(source, 'https://example.test/article')[0], previous(source, 'https://example.test/article')[0])
        source = source.replace('id="content"', 'id="unrelated"')
        self.assertEqual(extract(source, X)[0], previous(source, X)[0])

    def test_preservation_failure_keeps_old_text_and_marks_hold(self):
        source = xakep('<p>Заключение.<br>' + TAG + '</p>')
        old, meta = previous(source, X)
        with patch('bench.candidates.norm_extraction.previous', return_value=(old, meta)):
            clean, new = recover(source, X, old, meta)
        self.assertEqual(clean, old)
        self.assertEqual(new['unresolved_norm_extraction'], 1)
        self.assertEqual(new['removed_terminal_author_shortcodes'], 0)
        with self.assertRaises(ValueError):
            recover(source, X, old, meta | {'clean_version': 'wrong'})


if __name__ == '__main__':
    unittest.main()
