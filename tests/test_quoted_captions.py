"""Синтетические публикации: цитата в подписи не равна фотокредиту."""
import unittest
from unittest.mock import patch

from bench.candidates.article_quotations import extract as previous
from bench.candidates.quoted_captions import extract, VERSION
from test_struck_text import page, URL
from test_publication_body import zavtra
import test_cc_clean_version as build_tests


class QuotedCaptionsTest(unittest.TestCase):
    def test_orphan_caption_preserves_quote_in_place_and_legacy_bytes(self):
        source = page('<p>Я записал ответ собеседника.</p>'
                      '<div><figcaption>«Как вы получили такой результат?» (c)</figcaption></div>'
                      '<p>Здесь я объясняю свой ответ.</p>')
        old = previous(source, URL)
        self.assertNotIn('Как вы получили', old[0].raw)
        clean, meta = extract(source, URL)
        self.assertEqual(clean.raw.count('«Как вы получили такой результат?» (c)'), 1)
        self.assertLess(clean.raw.index('ответ собеседника'), clean.raw.index('Как вы получили'))
        self.assertLess(clean.raw.index('Как вы получили'), clean.raw.index('Здесь я объясняю'))
        self.assertEqual(previous(source, URL), old)
        self.assertEqual(meta['clean_version'], VERSION)
        self.assertEqual(meta['preserved_quotation_captions'], 1)
        self.assertEqual(meta['unresolved_quotation_caption_recovery'], 0)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(meta.get(key), old[1].get(key))

    def test_quoted_caption_in_media_figure_keeps_words_but_not_other_credits(self):
        source = page('<figure><img src="illustration.png">'
                      '<figcaption>«Это мой ответ»</figcaption></figure>'
                      '<figure><img src="another.png"><figcaption>Фото: Борис Тестов</figcaption></figure>')
        clean, meta = extract(source, URL)
        self.assertIn('«Это мой ответ»', clean.raw)
        self.assertNotIn('Фото: Борис Тестов', clean.raw)
        self.assertEqual(meta['preserved_quotation_captions'], 1)
        self.assertEqual(meta['quotation_scope_review_required'], 1)

    def test_existing_quote_attribution_and_service_captions_stay_exact(self):
        for body in [
                '<figure><blockquote>Чужое объяснение.</blockquote>'
                '<figcaption>«Имя говорящего»</figcaption></figure>',
                '<figure><img src="image.png"><figcaption>Общий вид устройства</figcaption></figure>',
                '<figcaption>Фото: Анна Примерова</figcaption>',
                '<figcaption>Источник: «Издание»</figcaption>']:
            with self.subTest(body=body):
                source = page(body)
                old = previous(source, URL)
                clean, meta = extract(source, URL)
                self.assertEqual(clean, old[0])
                self.assertEqual(meta['preserved_quotation_captions'], 0)

    def test_inline_markup_and_quote_conventions_keep_original_words(self):
        for quote in ['«<b>Новый</b> ответ»', '“Другой ответ”', '„Иной ответ“', '"Да" (С)', '«Нет» ©']:
            with self.subTest(quote=quote):
                clean, meta = extract(page('<figcaption>' + quote + '</figcaption>'), URL)
                self.assertEqual(meta['preserved_quotation_captions'], 1)
                self.assertIn(quote.replace('<b>', '').replace('</b>', '').split(' ')[0], clean.raw)

    def test_uncertain_or_unsafe_layout_is_diagnostic_and_does_not_change_text(self):
        for body in ['<figcaption>«Тема» — Фото: Анна Примерова</figcaption>',
                     '<figcaption>«Незакрытая реплика</figcaption>',
                     '<figcaption hidden>«Скрытые слова»</figcaption>',
                     '<div style="display:none"><figcaption>«Скрытые слова»</figcaption></div>',
                     '<figcaption>«<span onclick="handler()">Слова</span>»</figcaption>',
                     '<figcaption>«Строка<br>продолжение»</figcaption>',
                     '<nav><figcaption>«Кнопка»</figcaption></nav>',
                     '<aside><figcaption>«Соседняя реплика»</figcaption></aside>']:
            with self.subTest(body=body):
                source = page(body)
                clean, meta = extract(source, URL)
                self.assertEqual(clean, previous(source, URL)[0])
                self.assertEqual(meta['preserved_quotation_captions'], 0)
                self.assertEqual(meta['unresolved_quotation_caption_recovery'], 0)

    def test_unrelated_changes_are_rejected_and_previous_extraction_returned(self):
        source = page('<figcaption>«Слова собеседника»</figcaption>')
        old = previous(source, URL)
        with patch('bench.candidates.quoted_captions.only_removed_labels', return_value=False):
            clean, meta = extract(source, URL)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['preserved_quotation_captions'], 0)
        self.assertEqual(meta['unresolved_quotation_caption_recovery'], 1)

    def test_upstream_removal_cannot_be_reported_as_successful_recovery(self):
        source = page('<figcaption>«Слова собеседника»</figcaption>')
        old = previous(source, URL)
        with patch('bench.candidates.quoted_captions.previous', side_effect=[old, old]):
            clean, meta = extract(source, URL)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['preserved_quotation_captions'], 0)
        self.assertEqual(meta['unresolved_quotation_caption_recovery'], 1)

    def test_repeated_and_prefix_matching_captions_keep_each_occurrence(self):
        clean, meta = extract(page('<figcaption>«Да»</figcaption>'
            '<figcaption>«Да» ©</figcaption><figcaption>«Да»</figcaption>'), URL)
        self.assertEqual(clean.raw.count('«Да»'), 3)
        self.assertEqual(meta['preserved_quotation_captions'], 3)

    def test_body_binding_failure_does_not_guess_at_scope(self):
        source = page('<figcaption>«Слова собеседника»</figcaption>')
        old = previous(source, URL)
        with patch('bench.candidates.quoted_captions.bind', return_value=None), \
             patch('bench.candidates.quoted_captions.choose_main', return_value=(None, 'none')), \
             patch('bench.candidates.quoted_captions.choose_editorial_main', return_value=(None, 'none')):
            clean, meta = extract(source, URL)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['quotation_caption_layout_notes'], 1)

    def test_real_builder_uses_new_version_and_existing_completeness_policy(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='habr.com', source=page('<figcaption>«Краткая реплика»</figcaption>'),
            config_extra=dict(completeness_policy='explicit-source-cut-v1',
                              residual_role_policy='article-residual-roles-v5'))
        self.assertEqual(len(selected), 1)
        self.assertIn('Краткая реплика', raw[0])
        self.assertEqual(selected[0]['clean_version'], VERSION)
        self.assertEqual(selected[0]['extraction_metadata']['preserved_quotation_captions'], 1)
        self.assertEqual(summary['residual_role_policy'], 'article-residual-roles-v5')
        self.assertEqual(selected[0]['residual_role_review']['status'], 'no-explicit-residue')

    def test_real_builder_stops_on_failed_insertion_guard(self):
        with patch('bench.candidates.quoted_captions.only_removed_labels', return_value=False):
            selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(
                VERSION, host='habr.com', source=page('<figcaption>«Реплика»</figcaption>'))
        self.assertEqual(selected, [])
        self.assertEqual(summary['quotation_caption_recovery_unresolved'], 1)

    def test_real_builder_records_caption_layout_without_refusing_article(self):
        selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='habr.com',
            source=page('<figcaption>«Название» — источник иллюстрации</figcaption>'))
        self.assertEqual(len(selected), 1)
        self.assertEqual(summary['quotation_caption_layout_notes'], 1)
        self.assertEqual(selected[0]['extraction_metadata']['preserved_quotation_captions'], 0)

    def test_terminal_credit_cleanup_and_other_parent_repairs_are_retained(self):
        source = zavtra('<p>Начало.</p><figcaption>«Реплика»</figcaption>'
                        '<p>Вывод.</p><p>Фото: Борис Тестов</p>')
        clean, meta = extract(source, 'https://zavtra.ru/blogs/example')
        self.assertIn('Реплика', clean.raw)
        self.assertNotIn('Фото: Борис Тестов', clean.raw)
        self.assertEqual(meta['removed_terminal_article_credits'], 1)


if __name__ == '__main__':
    unittest.main()
