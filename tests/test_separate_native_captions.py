"""Нативное описание сохраняется в исходной позиции отдельно от фотокредита."""
import unittest
from unittest.mock import patch

from bench.candidates import separate_native_captions as candidate, terminal_feedback as parent

URL = 'https://vc.ru/example/article'


def caption(label='На мосту установили 12 датчиков.', credit='Фотоателье Пример'):
    return ('<figure><div class="andropov_image" style="max-width: 800px">'
            '<div style="padding-bottom: 60%; background: linear-gradient(90deg, #123, #456)"></div>'
            '</div><div class="l-island-a"><figcaption class="content-image-caption">'
            '<span class="content-image-caption__title">' + label + '</span>'
            + ('<span class="content-image-caption__author">' + credit + '</span>' if credit else '')
            + '</figcaption></div></figure>')


def page(body):
    return ('<html><head><meta name="author" content="Автор Примеров"></head><body>'
            '<h1>Проверка датчиков на мосту</h1><div class="content--full">'
            '<p>Мы измеряли нагрузку на мост в течение недели и сравнили показания.</p>'
            '<pre>print(12)</pre>' + body
            + '<p>После калибровки погрешность снизилась. Вывод зависит от условий измерения.</p>'
            '</div></body></html>')


class SeparateNativeCaptionsTest(unittest.TestCase):
    def test_description_order_numbers_code_and_parent_fields_preserved_credit_omitted(self):
        source = page(caption()); before, metadata = parent.extract(source, URL)
        after, fresh = candidate.extract(source, URL)
        self.assertNotIn('12 датчиков', before.raw)
        self.assertIn('На мосту установили 12 датчиков.', after.raw)
        self.assertNotIn('Фотоателье', after.raw)
        self.assertLess(after.raw.index('[КОД]'), after.raw.index('12 датчиков'))
        self.assertLess(after.raw.index('12 датчиков'), after.raw.index('После калибровки'))
        self.assertEqual(after.code_blocks, before.code_blocks)
        self.assertEqual(fresh['restored_separate_native_captions'], 1)
        self.assertFalse(fresh['unresolved_separate_native_captions'])
        self.assertEqual({k:v for k,v in fresh.items() if k in metadata and k != 'clean_version'},
                         {k:v for k,v in metadata.items() if k != 'clean_version'})
        self.assertEqual(candidate.recover(source, URL, before, metadata), (after, fresh))
        self.assertEqual(parent.extract(source, URL), (before, metadata))

    def test_short_numeric_quoted_and_repeated_descriptions_are_not_filtered_by_topic(self):
        labels = ['1905', '«Ответ автора»', 'Вид сверху', 'Вид сверху']
        source = page(''.join(caption(label) for label in labels))
        clean, meta = candidate.extract(source, URL)
        for label in labels:
            self.assertIn(label, clean.raw)
        self.assertEqual(clean.raw.count('Вид сверху'), 2)
        self.assertEqual(meta['restored_separate_native_captions'], len(labels))

    def test_already_present_description_and_credit_only_caption_do_not_change_bytes(self):
        source = page(caption('Автор объясняет показания.', '')
                      + '<figure><figcaption class="content-image-caption">'
                        '<span class="content-image-caption__author">Фото: Анна Примерова</span>'
                        '</figcaption></figure>')
        clean, meta = candidate.extract(source, URL)
        self.assertEqual(clean, parent.extract(source, URL)[0])
        self.assertEqual(meta['restored_separate_native_captions'], 0)
        self.assertEqual(clean.raw.count('Автор объясняет показания.'), 1)

    def test_ambiguous_active_hidden_and_quoted_layouts_preserve_parent_and_hold(self):
        variants = [caption().replace('<figcaption ', '<figcaption hidden '),
                    caption().replace('<figure>', '<figure aria-hidden="TRUE">'),
                    caption().replace('<span class="content-image-caption__title">',
                                      '<span onclick="run()" class="content-image-caption__title">'),
                    caption().replace('</figcaption>', '<span>Неопознанная подпись</span></figcaption>'),
                    '<blockquote>' + caption() + '</blockquote>']
        for body in variants:
            with self.subTest(body=body):
                source = page(body); clean, meta = candidate.extract(source, URL)
                self.assertEqual(clean, parent.extract(source, URL)[0])
                self.assertEqual(meta['restored_separate_native_captions'], 0)
                self.assertEqual(meta['unresolved_separate_native_captions'], 1)

    def test_unknown_credit_already_preserved_by_parent_is_not_removed(self):
        source = page(caption().replace('content-image-caption__author', 'unknown-credit'))
        clean, meta = candidate.extract(source, URL)
        self.assertEqual(clean, parent.extract(source, URL)[0])
        self.assertIn('Фотоателье Пример', clean.raw)
        self.assertEqual(meta['restored_separate_native_captions'], 0)

    def test_explicit_photo_source_in_title_role_is_not_a_missing_description(self):
        source = page(caption('Источник: Архив Примеров', ''))
        clean, meta = candidate.extract(source, URL)
        self.assertEqual(clean, parent.extract(source, URL)[0])
        self.assertEqual(meta['restored_separate_native_captions'], 0)
        self.assertEqual(meta['unresolved_separate_native_captions'], 0)

    def test_line_breaks_keep_word_boundaries_and_empty_media_icon_does_not_hide_caption(self):
        source = page(caption('Нагрузка:<br>12 тонн.<p>Погрешность: 2%.</p>').replace(
            '</div><div class="l-island-a">',
            '<svg><use href="#empty-icon"></use></svg></div><div class="l-island-a">'))
        clean, meta = candidate.extract(source, URL)
        self.assertIn('Нагрузка: 12 тонн. Погрешность: 2%.', clean.raw)
        self.assertEqual(meta['restored_separate_native_captions'], 1)

    def test_credit_line_breaks_and_paragraphs_do_not_remove_the_description(self):
        source = page(caption(credit='Фотоателье<br>Пример<p>Источник: архив</p>'))
        clean, meta = candidate.extract(source, URL)
        self.assertIn('На мосту установили 12 датчиков.', clean.raw)
        self.assertNotIn('Фотоателье', clean.raw)
        self.assertNotIn('Источник: архив', clean.raw)
        self.assertEqual(meta['restored_separate_native_captions'], 1)
        self.assertEqual(meta['unresolved_separate_native_captions'], 0)

    def test_synthetic_dom_flags_do_not_replace_original_flags_after_exact_addition_proof(self):
        source = page(caption()); before, metadata = parent.extract(source, URL)
        added, _ = candidate.extract(source, URL)
        flag = 'unresolved_article_caption_recovery'
        self.assertEqual(metadata[flag], 0)
        with patch.object(parent, 'extract', side_effect=[(before, metadata), (added, metadata | {flag: 1})]):
            clean, meta = candidate.extract(source, URL)
        self.assertEqual(clean, added)
        self.assertEqual(meta[flag], 0)
        self.assertEqual(meta['restored_separate_native_captions'], 1)

    def test_wrong_host_and_inherited_holds_preserve_parent_result(self):
        source = page(caption())
        clean, _ = candidate.extract(source, 'https://example.org/article')
        self.assertEqual(clean, parent.extract(source, 'https://example.org/article')[0])
        before, metadata = parent.extract(source, URL)
        for flag in parent.RECOVERY_FLAGS:
            clean, meta = candidate.recover(source, URL, before, metadata | {flag: 1})
            self.assertEqual(clean, before)
            self.assertEqual(meta[flag], 1)
            self.assertEqual(meta['restored_separate_native_captions'], 0)

    def test_reextraction_cannot_silently_change_other_prose(self):
        source = page(caption()); original = parent.extract(source, URL)
        with patch.object(parent, 'extract', side_effect=[original, original]):
            clean, meta = candidate.extract(source, URL)
        self.assertEqual(clean, original[0])
        self.assertEqual(meta['unresolved_separate_native_captions'], 1)


if __name__ == '__main__':
    unittest.main()
