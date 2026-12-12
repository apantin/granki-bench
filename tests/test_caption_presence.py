"""Пустое поле и отделённый кредит не становятся утратой описания."""
import unittest
from dataclasses import replace
from unittest.mock import patch

from bench.candidates import caption_presence as candidate, separate_native_captions as old
from test_separate_native_captions import URL, caption, page


class CaptionPresenceTest(unittest.TestCase):
    def test_format_only_fields_do_not_insert_empty_paragraphs(self):
        for label in ['', ' ', '\u200b', '\u200b \ufeff\u200e']:
            with self.subTest(label=label):
                source = page(caption(label, ''))
                before, _ = candidate.parent.extract(source, URL)
                after, meta = candidate.extract(source, URL)
                self.assertEqual(after, before)
                self.assertEqual(meta['restored_separate_native_captions'], 0)
                self.assertEqual(meta['unresolved_separate_native_captions'], 0)
        source = page(caption('\u200b', ''))
        self.assertEqual(old.extract(source, URL)[1]['restored_separate_native_captions'], 1)

    def test_already_present_description_with_removed_credit_does_not_hold(self):
        description = 'На мосту установили 12 датчиков.'
        source = page(caption(description + ' Фото: Анна Примерова', ''))
        before, _ = candidate.parent.extract(source, URL)
        after, meta = candidate.extract(source, URL)
        self.assertEqual(after, before)
        self.assertEqual(after.raw.count(description), 1)
        self.assertFalse(meta['unresolved_separate_native_captions'])
        self.assertEqual(meta['restored_separate_native_captions'], 0)
        self.assertTrue(old.extract(source, URL)[1]['unresolved_separate_native_captions'])

    def test_missing_mixed_description_is_restored_without_credit(self):
        label = 'Нагрузка составила 12 тонн.'
        source = page(caption(label + ' Фото: Анна Примерова', ''))
        before, metadata = candidate.parent.extract(source, URL)
        # Snapshot без описания: проверяем прибавку именно сохраняемой части.
        before = replace(before, raw=before.raw.replace(label, ''), norm=before.norm.replace(label, ''))
        clean, meta = candidate.recover(source, URL, before, metadata)
        self.assertIn('Нагрузка составила 12 тонн.', clean.raw)
        self.assertNotIn('Анна Примерова', clean.raw)
        self.assertEqual(meta['restored_separate_native_captions'], 1)
        self.assertFalse(meta['unresolved_separate_native_captions'])

    def test_existing_explicit_service_only_rule_also_applies_to_title(self):
        for label in ['Логотип компании, взят с официального сайта',
                      'Фото: Анна Примерова', 'Источник: Архив Примеров']:
            with self.subTest(label=label):
                source = page(caption(label, ''))
                clean, meta = candidate.extract(source, URL)
                self.assertEqual(clean, candidate.parent.extract(source, URL)[0])
                self.assertEqual(meta['restored_separate_native_captions'], 0)
                self.assertFalse(meta['unresolved_separate_native_captions'])

    def test_ordinary_quoted_numeric_and_ambiguous_photo_prose_are_retained(self):
        labels = ['«Ответ автора»', '1905', 'Вид сверху', 'Вид сверху',
                  'Фото помогает понять, как датчики работают на мосту.']
        source = page(''.join(caption(label) for label in labels))
        clean, meta = candidate.extract(source, URL)
        self.assertEqual(meta['restored_separate_native_captions'], len(labels))
        self.assertEqual(clean.raw.count('Вид сверху'), 2)
        for label in labels:
            self.assertIn(label, clean.raw)

    def test_hidden_active_quoted_and_unknown_layouts_still_hold(self):
        for body in [caption().replace('<figcaption ', '<figcaption hidden '),
                     caption().replace('<span class=', '<span onclick="run()" class=', 1),
                     '<blockquote>' + caption() + '</blockquote>',
                     caption().replace('</figcaption>', '<span>Другая роль</span></figcaption>')]:
            with self.subTest(body=body):
                source = page(body)
                clean, meta = candidate.extract(source, URL)
                self.assertEqual(clean, candidate.parent.extract(source, URL)[0])
                self.assertTrue(meta['unresolved_separate_native_captions'])

    def test_original_metadata_code_and_inherited_holds_preserved(self):
        source = page(caption()); before, metadata = candidate.parent.extract(source, URL)
        after, meta = candidate.extract(source, URL)
        self.assertEqual(after.code_blocks, before.code_blocks)
        self.assertEqual({k:v for k,v in meta.items() if k in metadata and k != 'clean_version'},
                         {k:v for k,v in metadata.items() if k != 'clean_version'})
        for flag in candidate.parent.RECOVERY_FLAGS:
            clean, fresh = candidate.recover(source, URL, before, metadata | {flag: 1})
            self.assertEqual(clean, before)
            self.assertEqual(fresh[flag], 1)

    def test_strict_addition_check_remains_active(self):
        source = page(caption()); original = candidate.parent.extract(source, URL)
        with patch.object(candidate.parent, 'extract', side_effect=[original, original]):
            clean, meta = candidate.extract(source, URL)
        self.assertEqual(clean, original[0])
        self.assertTrue(meta['unresolved_separate_native_captions'])


if __name__ == '__main__':
    unittest.main()
