"""Синтетические смешанные подписи, цитаты, защита содержания и сборщик."""
import unittest
from unittest.mock import patch

from bench.candidates.caption_credits import extract, recover, only_removed, VERSION
from bench.candidates.article_captions import extract as previous
from test_struck_text import page, URL
import test_cc_clean_version as build_tests


class CaptionCreditsTest(unittest.TestCase):
    def test_mixed_caption_keeps_substance_and_removes_only_credit(self):
        source = page('<p>Перед иллюстрацией.</p><figure><img src="image.png">'
                      '<figcaption>Устройство после установки. Фото: Анна Примерова для «Команда примера».</figcaption>'
                      '</figure><p>Далее разбираем результат.</p>')
        old = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertIn('Устройство после установки.', clean.raw)
        self.assertNotIn('Фото:', clean.raw)
        self.assertNotIn('Анна Примерова', clean.raw)
        self.assertLess(clean.raw.index('Перед иллюстрацией'), clean.raw.index('Устройство после установки.'))
        self.assertLess(clean.raw.index('Устройство после установки.'), clean.raw.index('Далее разбираем'))
        self.assertEqual(meta['separated_caption_credits'], 1)
        self.assertEqual(meta['unresolved_caption_credit_cleanup'], 0)
        self.assertEqual(meta['clean_version'], VERSION)
        self.assertEqual(previous(source, URL), old)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(meta.get(key), old[1].get(key))

    def test_credit_spellings_keep_identifying_prefix(self):
        for credit in ['Фото:Анна Примерова', 'Фото: Анна Примерова / ExampleAgency',
                       'Фото ТестГУ', 'Фото: архив проекта.', 'Фото: архив фонда «Пример».',
                       'Источник: example.org']:
            with self.subTest(credit=credit):
                clean, meta = extract(page(f'<figcaption>Место встречи — {credit}</figcaption>'), URL)
                self.assertIn('Место встречи', clean.raw)
                self.assertNotIn(credit.rstrip('.'), clean.raw)
                self.assertEqual(meta['unresolved_caption_credit_cleanup'], 0)

    def test_generic_source_only_caption_and_invisible_caption_removed(self):
        source = page('<figcaption>Логотип компании, взят с официального сайта\u200b</figcaption>'
                      '<p>Самостоятельный текст.</p><figcaption>\u200b</figcaption>')
        clean, meta = extract(source, URL)
        self.assertNotIn('Логотип компании', clean.raw)
        self.assertNotIn('\u200b', clean.raw)
        self.assertIn('Самостоятельный текст.', clean.raw)
        self.assertEqual(meta['separated_caption_credits'], 1)
        self.assertEqual(meta['removed_blank_captions'], 1)
        self.assertEqual(meta['unresolved_caption_credit_cleanup'], 0)

    def test_names_work_attributions_and_visual_subjects_are_not_credits(self):
        labels = ['IMDB', 'Концепт логотипа от студии Example',
                  'Логотип «Пример» от Example Studio', 'Автор: Анна Примерова',
                  '«Реплика» ©', 'Знак © показан справа', 'Фото: Снято после ремонта',
                  'На фото: Анна Примерова', 'Логотип компании после обновления',
                  'Логотип Example, взят с официального сайта']
        for label in labels:
            with self.subTest(label=label):
                source = page(f'<figcaption>{label}</figcaption>')
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_speaker_attribution_inside_quotation_figure_is_untouched(self):
        source = page('<figure><blockquote>Реплика участника.</blockquote>'
                      '<figcaption>Фото: Анна Примерова</figcaption></figure>')
        clean, meta = extract(source, URL)
        self.assertEqual(clean, previous(source, URL)[0])
        self.assertIn('Реплика участника', clean.raw)
        self.assertEqual(meta['separated_caption_credits'], 0)

    def test_same_credit_words_in_author_prose_are_not_removed(self):
        source = page('<p>Мы указали подпись «Фото: Анна Примерова», но автор возражает.</p>'
                      '<figcaption>Схема устройства. Фото: Анна Примерова</figcaption>')
        clean, meta = extract(source, URL)
        self.assertIn('Мы указали подпись «Фото: Анна Примерова», но автор возражает.', clean.raw)
        self.assertIn('Схема устройства.', clean.raw)
        self.assertEqual(clean.raw.count('Фото: Анна Примерова'), 1)
        self.assertEqual(meta['unresolved_caption_credit_cleanup'], 0)

    def test_repeated_captions_remain_in_order_without_service_parts(self):
        source = page('<figcaption>Схема. Фото: Анна Примерова</figcaption><p>Между схемами.</p>'
                      '<figcaption>Схема. Фото: Анна Примерова</figcaption>')
        clean, meta = extract(source, URL)
        self.assertEqual(clean.raw.count('Схема.'), 2)
        self.assertNotIn('Фото:', clean.raw)
        self.assertEqual(meta['separated_caption_credits'], 2)
        self.assertEqual(meta['unresolved_caption_credit_cleanup'], 0)

    def test_inline_markup_and_typography_preserve_meaning(self):
        source = page('<figure><figcaption><em>Устройство "Example"</em> - общий вид. '
                      '<span>Фото: Анна Примерова</span></figcaption></figure>')
        clean, meta = extract(source, URL)
        self.assertIn('Устройство "Example" - общий вид.', clean.raw)
        self.assertIn('Устройство «Example» — общий вид.', clean.norm)
        self.assertNotIn('Фото:', clean.norm)
        self.assertEqual(meta['unresolved_caption_credit_cleanup'], 0)

    def test_failed_inverse_guard_preserves_exact_parent(self):
        source = page('<figcaption>Схема. Фото: Анна Примерова</figcaption>')
        before, metadata = previous(source, URL)
        with patch('bench.candidates.caption_credits.only_removed', return_value=False):
            clean, meta = recover(source, URL, before, metadata)
        self.assertEqual(clean, before)
        self.assertEqual(meta['unresolved_caption_credit_cleanup'], 1)
        self.assertEqual(meta['separated_caption_credits'], 0)

    def test_counter_and_order_guard_rejects_other_changes(self):
        self.assertTrue(only_removed('Первое. Схема. Фото: Анна. Второе.',
                                     'Первое. Схема. Второе.', ['Фото: Анна.']))
        self.assertFalse(only_removed('Первое. Второе. Фото: Анна.',
                                      'Второе. Первое.', ['Фото: Анна.']))
        self.assertFalse(only_removed('Первое. Фото: Анна.', 'Первое!', ['Фото: Анна.']))
        self.assertFalse(only_removed('Первое. Фото: Анна.', 'Первое. Лишнее.', ['Фото: Анна.']))

    def test_checked_parent_fast_path_equals_full_extraction(self):
        for body in ['<p>Обычный текст.</p>', '<figcaption>Схема устройства</figcaption>',
                     '<figcaption>Схема. Фото: Анна Примерова</figcaption>',
                     '<figcaption>Логотип компании, взят с официального сайта</figcaption>']:
            with self.subTest(body=body):
                source = page(body)
                self.assertEqual(recover(source, URL, *previous(source, URL)), extract(source, URL))
        before, _ = previous(page(''), URL)
        with self.assertRaises(ValueError):
            recover(page(''), URL, before, {'clean_version': 'future'})

    def test_prior_unresolved_recovery_is_not_overridden(self):
        source = page('<figcaption>Схема. Фото: Анна Примерова</figcaption>')
        before, metadata = previous(source, URL)
        clean, meta = recover(source, URL, before, metadata | {'unresolved_article_caption_recovery': 1})
        self.assertEqual(clean, before)
        self.assertEqual(meta['unresolved_article_caption_recovery'], 1)

    def test_real_builder_uses_v49_and_preserves_inherited_gates(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='habr.com', source=page('<figcaption>Схема. Фото: Анна Примерова</figcaption>'),
            config_extra=dict(completeness_policy='explicit-source-cut-v1',
                              residual_role_policy='article-residual-roles-v6'))
        self.assertEqual(len(selected), 1)
        self.assertIn('Схема.', raw[0])
        self.assertNotIn('Фото:', raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['separated_caption_credits'], 1)
        self.assertEqual(summary['residual_role_policy'], 'article-residual-roles-v6')

    def test_real_builder_stops_on_failed_credit_guard(self):
        with patch('bench.candidates.caption_credits.only_removed', return_value=False):
            selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(
                VERSION, host='habr.com', source=page('<figcaption>Схема. Фото: Анна Примерова</figcaption>'))
        self.assertEqual(selected, [])
        self.assertEqual(summary['caption_credit_cleanup_unresolved'], 1)

    def test_real_builder_keeps_prior_recovery_stops(self):
        source = page('<figcaption>Схема устройства</figcaption>')
        clean, metadata = extract(source, URL)
        for flag, counter in [
            ('unresolved_struck_spans', 'unresolved_struck_documents'),
            ('unresolved_terminal_article_credits', 'article_credit_recovery_unresolved'),
            ('unresolved_quotation_caption_recovery', 'quotation_caption_recovery_unresolved'),
            ('unresolved_article_caption_recovery', 'article_caption_recovery_unresolved'),
        ]:
            with self.subTest(flag=flag), patch('bench.candidates.caption_credits.extract',
                                              return_value=(clean, metadata | {flag: 1})):
                selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(
                    VERSION, host='habr.com', source=source)
            self.assertEqual(selected, [])
            self.assertEqual(summary[counter], 1)
