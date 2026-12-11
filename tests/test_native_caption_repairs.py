"""Содержательная подпись, фотокредит и ссылка: синтетические проверки сохранности."""
from html import escape
import unittest
from unittest.mock import patch

from bench.candidates.norm_extraction import extract, _extract_service, recover as recover_all
from bench.candidates.native_caption_repairs import recover
from bench.candidates.caption_tables import extract as previous
from test_publication_body import xakep
from test_struck_text import page, URL

T = 'https://texterra.ru/blog/example'
X = 'https://xakep.ru/example'


def figure(label='Вид пристани. Автор: Анна Примерова', *, alt=None, extra='', image_extra=''):
    alt = label if alt is None else alt
    return ('<figure><img src="image.png" alt="' + escape(alt, quote=True) + '"' + image_extra + '>'
            '<figcaption>' + label + '</figcaption>' + extra + '</figure>')


def gallery(label='Слева исходный экран, справа — изменённый.'):
    return ('<div style="margin-bottom: 20px;"><div><img src="one.png" alt="' + escape(label, quote=True) + '"></div>'
            '<div><img src="two.png" title="' + escape(label, quote=True) + '"></div></div>'
            '<p class="text_under_video">' + label + '</p>')


def texterra(body):
    return ('<html><body><h1>Проверка интерфейса</h1><div class="article-content">'
            '<p>До сравнения.</p>' + body + '<p>После сравнения.</p><pre>print(1)</pre></div></body></html>')


class NativeCaptionRepairsTest(unittest.TestCase):
    def test_native_author_credit_keeps_description_and_every_other_word(self):
        source = page('<p>До фото.</p>' + figure(image_extra=' style="max-width: 700px; height: auto"')
                      + '<p>После фото.</p>')
        old, meta = previous(source, URL)
        clean, new = extract(source, URL)
        self.assertIn('Вид пристани.', clean.raw)
        self.assertNotIn('Автор: Анна Примерова', clean.raw)
        self.assertEqual(clean.raw, old.raw.replace(' Автор: Анна Примерова', ''))
        self.assertEqual(clean.norm, old.norm.replace(' Автор: Анна Примерова', ''))
        self.assertEqual(new['separated_native_caption_credits'], 1)
        self.assertEqual(new['unresolved_native_caption_repairs'], 0)
        self.assertEqual(previous(source, URL), (old, meta))

    def test_comma_source_credit_with_inline_description(self):
        source = page(figure('<span>Схема <em>навыков</em> команды, источник: LAB</span>', alt='Другая подпись'))
        old, _ = previous(source, URL)
        clean, new = extract(source, URL)
        self.assertIn('Схема навыков команды', clean.raw)
        self.assertNotIn('источник: LAB', clean.raw)
        self.assertEqual(clean.raw, old.raw.replace(', источник: LAB', ''))
        self.assertEqual(new['separated_native_caption_credits'], 1)

    def test_quotation_unmatched_author_and_ordinary_prose_are_not_credits(self):
        for body in [figure(alt='Только вид пристани'),
                     '<blockquote>' + figure() + '</blockquote>',
                     figure(extra='<blockquote>Слова автора.</blockquote>'),
                     '<p>Вид пристани. Автор: Анна Примерова</p>',
                     figure('Автор: Анна Примерова'),
                     figure('Схема, источник: пояснение автора после измерения')]:
            with self.subTest(body=body):
                source = page(body)
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])
                self.assertEqual(extract(source, URL)[1]['separated_native_caption_credits'], 0)

    def test_hidden_or_unsafe_caption_figure_and_image_are_untouched(self):
        for old, new in [('<figure>', '<figure hidden>'),
                         ('<figcaption>', '<figcaption style="display:none">'),
                         ('<img ', '<img onclick="handler()" '),
                         ('<img ', '<img hidden '),
                         ('<img ', '<img style="display:none" ')]:
            with self.subTest(new=new):
                source = page(figure().replace(old, new))
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])
                self.assertEqual(extract(source, URL)[1]['separated_native_caption_credits'], 0)

    def test_comparison_caption_restored_with_exact_context_and_code(self):
        label = 'После кнопки «Далее» первый экран меняется, второй остаётся прежним.'
        source = texterra(gallery(label))
        old, _ = previous(source, T)
        self.assertNotIn(label, old.raw)
        clean, meta = extract(source, T)
        self.assertIn(label, clean.raw)
        self.assertEqual(clean.raw.replace(label + '\n\n', ''), old.raw)
        self.assertEqual(clean.code_blocks, old.code_blocks)
        self.assertEqual(meta['restored_native_image_captions'], 1)
        self.assertEqual(meta['unresolved_native_caption_repairs'], 0)

    def test_wrong_image_group_quote_hidden_and_source_only_caption_not_restored(self):
        for source in [texterra(gallery().replace('title="Слева', 'title="Другая сторона. Слева')),
                       texterra('<blockquote>' + gallery() + '</blockquote>'),
                       texterra(gallery().replace('<p class=', '<p hidden class=')),
                       texterra(gallery('Источник: LAB')),
                       texterra(gallery().replace('<div><img src="one.png"', '<div>Дополнительная проза.<img src="one.png"')),
                       texterra('<p class="text_under_video">Подпись без изображения.</p>')]:
            with self.subTest(source=source):
                self.assertEqual(extract(source, T)[0], previous(source, T)[0])
                self.assertEqual(extract(source, T)[1]['restored_native_image_captions'], 0)

    def test_only_nonnegative_bottom_spacing_is_allowed_in_image_group(self):
        for style in ['margin-bottom: -20px;', 'margin-bottom: 20px; display:none',
                      'opacity:0', 'height:0', 'margin-bottom: 20vh;', 'position:absolute']:
            with self.subTest(style=style):
                source = texterra(gallery().replace('margin-bottom: 20px;', style))
                self.assertEqual(extract(source, T)[0], previous(source, T)[0])
                self.assertEqual(extract(source, T)[1]['restored_native_image_captions'], 0)

    def test_image_link_preserves_label_position_and_all_other_content(self):
        label = 'Учебная плата с установленным процессором'
        source = xakep('<p>До схемы.</p><p><a href="/wp-content/uploads/example.png">' + label
                       + '</a></p><p>После схемы.</p><pre>print(1)</pre>')
        old, _ = previous(source, X)
        self.assertNotIn(label, old.raw)
        clean, meta = extract(source, X)
        self.assertIn(label, clean.raw)
        self.assertEqual(clean.raw.replace(label + '\n\n', ''), old.raw)
        self.assertEqual(clean.code_blocks, old.code_blocks)
        self.assertEqual(meta['restored_native_image_links'], 1)
        self.assertEqual(meta['unresolved_native_caption_repairs'], 0)

    def test_service_label_quote_external_target_and_filename_not_restored(self):
        for label, href, wrapper in [('Увеличить', '/wp-content/uploads/example.png', '{}'),
                                     ('Открыть в полном размере', '/wp-content/uploads/example.png', '{}'),
                                     ('Полный размер', '/wp-content/uploads/example.png', '{}'),
                                     ('example.png', '/wp-content/uploads/example.png', '{}'),
                                     ('Описание рисунка', 'https://elsewhere.test/wp-content/uploads/example.png', '{}'),
                                     ('Описание рисунка', '/wp-content/uploads/example.png', '<blockquote>{}</blockquote>')]:
            with self.subTest(label=label, href=href, wrapper=wrapper):
                source = xakep(wrapper.format('<p><a href="' + href + '">' + label + '</a></p>'))
                self.assertEqual(extract(source, X)[0], previous(source, X)[0])
                self.assertEqual(extract(source, X)[1]['restored_native_image_links'], 0)

    def test_multiple_repairs_and_prior_shortcode_preserve_each_other(self):
        source = xakep('<p>Проза.</p>' + figure('Схема, источник: LAB', alt='Схема')
                       + '<p><a href="/wp-content/uploads/example.png">Схема включения устройства</a></p>'
                       '<p>Заключение.<br>[authors tempalte="compact"]</p>')
        clean, meta = extract(source, X)
        self.assertIn('Схема\n', clean.raw)
        self.assertIn('Схема включения устройства', clean.raw)
        self.assertIn('Заключение.', clean.raw)
        self.assertNotIn('источник: LAB', clean.raw)
        self.assertNotIn('[authors', clean.raw)
        self.assertEqual(meta['removed_terminal_author_shortcodes'], 1)
        self.assertEqual(meta['separated_native_caption_credits'], 1)
        self.assertEqual(meta['restored_native_image_links'], 1)
        self.assertEqual(meta['unresolved_native_caption_repairs'], 0)

    def test_verified_v57_recovery_matches_extract_without_repeating_initial_extraction(self):
        source = page(figure())
        before, metadata = previous(source, URL)
        with patch('bench.candidates.norm_extraction.previous', wraps=previous) as replay:
            cached = recover_all(source, URL, before, metadata)
        self.assertEqual(replay.call_count, 1)  # Только преобразованный DOM для доказательства разницы.
        self.assertEqual(cached, extract(source, URL))
        unchanged = page('<p>Обычная проза.</p>')
        before, metadata = previous(unchanged, URL)
        with patch('bench.candidates.norm_extraction.previous', side_effect=AssertionError('unexpected initial re-extraction')):
            cached = recover_all(unchanged, URL, before, metadata)
        self.assertEqual(cached, extract(unchanged, URL))

    def test_failed_second_phase_rolls_back_first_phase_as_well(self):
        source = xakep(figure('Схема, источник: LAB', alt='Схема')
                       + '<p><a href="/wp-content/uploads/example.png">Схема включения устройства</a></p>')
        before, metadata = _extract_service(source, X)
        calls = []
        def broken(content, url):
            calls.append(content)
            if len(calls) == 1:
                return _extract_service(content, url)
            return before, metadata
        clean, meta = recover(source, X, before, metadata, extractor=broken)
        self.assertEqual(len(calls), 2)
        self.assertEqual(clean, before)
        self.assertEqual(meta['separated_native_caption_credits'], 0)
        self.assertEqual(meta['unresolved_native_caption_repairs'], 1)


if __name__ == '__main__':
    unittest.main()
