"""Синтетические подписи: содержание, credit, сохранность и реальный сборщик."""
import unittest
from unittest.mock import patch

from bench.candidates.article_captions import extract, recover, service_credit, only_added_captions, VERSION
from bench.candidates.quoted_captions import extract as previous
from bench.cleaning import CleanText
from test_struck_text import page, URL
from test_publication_body import zavtra
import test_cc_clean_version as build_tests


class ArticleCaptionsTest(unittest.TestCase):
    def test_workflow_and_product_labels_restored_in_place(self):
        source = page('<p>Далее показаны этапы.</p>'
                      '<figure><img src="first.png"><figcaption>Сборка запускается в BuildExample</figcaption></figure>'
                      '<figcaption>EyeTracker Example</figcaption><p>Далее идут результаты.</p>')
        old = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertNotIn('BuildExample', old[0].raw)
        self.assertIn('BuildExample', clean.raw)
        self.assertIn('EyeTracker Example', clean.raw)
        self.assertLess(clean.raw.index('показаны этапы'), clean.raw.index('BuildExample'))
        self.assertLess(clean.raw.index('EyeTracker'), clean.raw.index('идут результаты'))
        self.assertEqual(meta['preserved_article_captions'], 2)
        self.assertEqual(meta['unresolved_article_caption_recovery'], 0)
        self.assertEqual(meta['clean_version'], VERSION)
        self.assertEqual(previous(source, URL), old)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(meta.get(key), old[1].get(key))

    def test_quoted_caption_and_attribution_are_not_duplicated(self):
        source = page('<figcaption>«Мой ответ» ©</figcaption>'
                      '<figure><blockquote>Реплика эксперта.</blockquote>'
                      '<figcaption>Автор: Анна Примерова</figcaption></figure>'
                      '<figcaption>Схема соединений</figcaption>')
        clean, meta = extract(source, URL)
        self.assertEqual(clean.raw.count('«Мой ответ» ©'), 1)
        self.assertEqual(clean.raw.count('Автор: Анна Примерова'), 1)
        self.assertEqual(clean.raw.count('Схема соединений'), 1)
        self.assertEqual(meta['preserved_quotation_captions'], 1)
        self.assertEqual(meta['preserved_article_captions'], 1)

    def test_explicit_credits_excluded_and_ambiguous_prose_preserved(self):
        credits = ['Фото: Анна Примерова', 'Источник: Example',
                   'Автор фото: Анна Примерова', 'Автор работы Sigma3',
                   'Example Agency © Анна Примерова', '© Example Agency']
        for value in credits:
            with self.subTest(value=value):
                self.assertTrue(service_credit(value))
                source = page(f'<figure><img src="image.png"><figcaption>{value}</figcaption></figure>')
                clean, meta = extract(source, URL)
                self.assertEqual(clean, previous(source, URL)[0])
                self.assertEqual(meta['preserved_article_captions'], 0)
        for value in ['Автор: Анна Примерова', 'Автор работы объясняет результат.',
                      'Знак © показан справа', '«Нет» ©', 'Общий вид устройства']:
            with self.subTest(value=value):
                self.assertFalse(service_credit(value))
                self.assertIn(value, extract(page(f'<figcaption>{value}</figcaption>'), URL)[0].raw)

    def test_repeated_adjacent_and_prefix_captions_preserve_multiplicity(self):
        source = page('<div><figcaption>Схема</figcaption><figcaption>Схема устройства</figcaption>'
                      '<figcaption>Схема</figcaption></div><p>Схема также описана выше.</p>')
        clean, meta = extract(source, URL)
        self.assertEqual(clean.raw.count('Схема'), 4)
        self.assertEqual(meta['preserved_article_captions'], 3)
        self.assertEqual(meta['unresolved_article_caption_recovery'], 0)

    def test_typography_is_normalized_without_changing_raw_caption(self):
        clean, meta = extract(page('<figcaption>Устройство "Example" - результат</figcaption>'), URL)
        self.assertIn('Устройство "Example" - результат', clean.raw)
        self.assertIn('Устройство «Example» — результат', clean.norm)
        self.assertEqual(meta['preserved_article_captions'], 1)

    def test_navigation_hidden_style_and_unsafe_markup_are_not_restored(self):
        for body in ['<nav><figcaption>Схема</figcaption></nav>',
                     '<aside><figcaption>Схема</figcaption></aside>',
                     '<div hidden><figcaption>Схема</figcaption></div>',
                     '<figcaption style="color:red">Схема</figcaption>',
                     '<figcaption><span onclick="handler()">Схема</span></figcaption>',
                     '<figcaption>Первая<br>вторая строка</figcaption>']:
            with self.subTest(body=body):
                source = page(body)
                clean, meta = extract(source, URL)
                self.assertEqual(clean, previous(source, URL)[0])
                self.assertEqual(meta['preserved_article_captions'], 0)
                self.assertGreater(meta['article_caption_layout_notes'], 0)
        source = page('<p>Тело.</p>').replace('</body>', '<figcaption>За пределами статьи</figcaption></body>')
        self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_failed_scope_and_inverse_guard_return_exact_parent(self):
        source = page('<figcaption>Подпись</figcaption>')
        old = previous(source, URL)
        with patch('bench.candidates.article_captions.only_added_captions', return_value=False):
            clean, meta = extract(source, URL)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['unresolved_article_caption_recovery'], 1)
        with patch('bench.candidates.article_captions.bind', return_value=None), \
             patch('bench.candidates.article_captions.choose_main', return_value=(None, 'none')), \
             patch('bench.candidates.article_captions.choose_editorial_main', return_value=(None, 'none')):
            clean, meta = extract(source, URL)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['article_caption_layout_notes'], 1)

    def test_counter_guard_rejects_missing_or_duplicated_words(self):
        source = page('<figcaption>Схема устройства</figcaption>')
        old, metadata = previous(source, URL)
        for suffix in ['Схема', 'Схема устройства Схема устройства']:
            bad = CleanText(old.raw + suffix + '\n', old.norm + suffix + '\n', old.code_blocks)
            with self.subTest(suffix=suffix), \
                 patch('bench.candidates.article_captions.previous', return_value=(bad, metadata)):
                clean, meta = recover(source, URL, old, metadata)
            self.assertEqual(clean, old)
            self.assertEqual(meta['unresolved_article_caption_recovery'], 1)

    def test_inverse_guard_rejects_reordering_old_words_and_changed_punctuation(self):
        self.assertFalse(only_added_captions('Первое. Второе.', 'Второе. Первое. Схема.', ['Схема.']))
        self.assertFalse(only_added_captions('Первое.', 'Первое! Схема.', ['Схема.']))
        self.assertTrue(only_added_captions('Первое. Второе.', 'Первое. Схема. Второе.', ['Схема.']))

    def test_checked_parent_fast_path_equals_full_extraction(self):
        for body in ['<p>Текст без подписей.</p>', '<figcaption>Техническое пояснение</figcaption>',
                     '<figcaption>«Реплика»</figcaption><figcaption>Название модели</figcaption>',
                     '<figure><blockquote>Ответ.</blockquote><figcaption>Имя говорящего</figcaption></figure>']:
            with self.subTest(body=body):
                source = page(body)
                self.assertEqual(recover(source, URL, *previous(source, URL)), extract(source, URL))
        with self.assertRaises(ValueError):
            recover(page(''), URL, CleanText('', ''), {'clean_version': 'future'})

    def test_parent_code_struck_superscript_and_terminal_credit_repairs_retained(self):
        source = zavtra('<p>Уточнение: <s>первое</s> второе; x<sup>2</sup>.</p>'
                        '<pre><code>print("test")</code></pre>'
                        '<figcaption>Пояснение к примеру</figcaption><p>Вывод.</p>'
                        '<p>Фото: Борис Тестов</p>')
        url = 'https://zavtra.ru/blogs/example'
        old, _ = previous(source, url)
        clean, meta = extract(source, url)
        self.assertEqual(clean.code_blocks, old.code_blocks)
        self.assertEqual(clean.raw.replace('Пояснение к примеру\n\n', ''), old.raw)
        self.assertNotIn('Фото: Борис', clean.raw)
        self.assertEqual(meta['removed_terminal_article_credits'], 1)

    def test_real_builder_uses_v48_and_v6_together(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='habr.com', source=page('<figcaption>Схема устройства</figcaption>'),
            config_extra=dict(completeness_policy='explicit-source-cut-v1',
                              residual_role_policy='article-residual-roles-v6'))
        self.assertEqual(len(selected), 1)
        self.assertIn('Схема устройства', raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['preserved_article_captions'], 1)
        self.assertEqual(summary['residual_role_policy'], 'article-residual-roles-v6')
        self.assertEqual(selected[0]['residual_role_review']['status'], 'no-explicit-residue')

    def test_real_builder_stops_on_failed_recovery(self):
        with patch('bench.candidates.article_captions.only_added_captions', return_value=False):
            selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(
                VERSION, host='habr.com', source=page('<figcaption>Схема устройства</figcaption>'))
        self.assertEqual(selected, [])
        self.assertEqual(summary['article_caption_recovery_unresolved'], 1)
