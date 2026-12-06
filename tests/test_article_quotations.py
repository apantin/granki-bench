from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch

from bench.candidates.article_quotations import extract, VERSION
from bench.candidates.bound_struck_text import extract as previous
from bench.quotation_policy import retaining_quotations
from test_struck_text import page, URL
from test_publication_body import zavtra
from test_contextual_blocks import page as publisher, definition, speaker, promo as publisher_promo
from test_signed_inserts import page as signed, comment, promo
import test_cc_clean_version as build_tests


class ArticleQuotationsTest(unittest.TestCase):
    def test_attributed_quote_and_cite_remain_with_context_while_legacy_stays_exact(self):
        source = page('<p>Исходный тезис.</p><blockquote cite="https://example.test/a">'
                      '<p>Цитируемое объяснение.</p><cite>Анна Примерова</cite></blockquote>'
                      '<p>Мой разбор приведённого тезиса.</p>')
        before, metadata = previous(source, URL)
        self.assertNotIn('Цитируемое объяснение.', before.raw)
        clean, after = extract(source, URL)
        for text in ['Исходный тезис.', 'Цитируемое объяснение.', 'Анна Примерова', 'Мой разбор приведённого тезиса.']:
            self.assertEqual(clean.raw.count(text), 1)
        self.assertEqual(previous(source, URL), (before, metadata))
        self.assertEqual(after['clean_version'], VERSION)
        self.assertFalse(retaining_quotations())

    def test_figure_quote_retains_caption_attribution_but_image_caption_does_not_enter_prose(self):
        source = page('<figure><blockquote cite="https://example.test/a"><p>Цитата документа.</p>'
                      '</blockquote><figcaption>Документ организации</figcaption></figure>'
                      '<figure><img src="a.png"><figcaption>Подпись иллюстрации</figcaption></figure>')
        clean, _ = extract(source, URL)
        self.assertIn('Цитата документа.', clean.raw)
        self.assertIn('Документ организации', clean.raw)
        self.assertNotIn('Подпись иллюстрации', clean.raw)

    def test_definitions_and_named_speaker_boxes_are_kept_but_promos_still_removed(self):
        source = publisher(definition() + publisher_promo())
        clean, metadata = extract(source, 'https://selectel.ru/blog/example/')
        self.assertIn('Чужое определение термина', clean.raw)
        self.assertNotIn('Создайте свой пробный проект', clean.raw)
        self.assertEqual(metadata['removed_contextual_definitions'], 0)
        source = publisher(speaker() + '<p>Мой вывод.</p>', journal=True)
        clean, metadata = extract(source, 'https://journal.tinkoff.ru/example/')
        self.assertIn('Речь другого автора.', clean.raw)
        self.assertIn('Анна Примерова', clean.raw)
        self.assertIn('Мой вывод.', clean.raw)
        self.assertEqual(metadata['removed_named_speaker_boxes'], 0)

    def test_cms_guest_text_keeps_its_published_name_and_position(self):
        source = signed(comment() + promo())
        before, old = previous(source, 'https://texterra.ru/blog/example.html')
        clean, metadata = extract(source, 'https://texterra.ru/blog/example.html')
        for text in ['Отдельная подписанная реплика.', 'Борис Тестов', 'Инженер команды',
                     'Собственная вводная.', 'Собственное заключение.']:
            self.assertEqual(clean.raw.count(text), 1)
        self.assertNotIn('Отдельное предложение услуги.', clean.raw)
        self.assertEqual(metadata['removed_signed_guest_insertions'], 0)
        self.assertEqual(metadata['restored_guest_attributions'], 1)
        self.assertEqual(metadata['author'], old['author'])
        self.assertEqual(previous(source, 'https://texterra.ru/blog/example.html'), (before, old))

    def test_quoted_code_and_scientific_notation_keep_regular_technical_rules(self):
        source = page('<blockquote cite="https://example.test/a"><p>Требуется x<sup>2</sup>.</p>'
                      '<pre><code>private_program()</code></pre><cite>Документ</cite></blockquote>')
        clean, _ = extract(source, URL)
        self.assertIn('x^(2)', clean.raw)
        self.assertIn('Документ', clean.raw)
        self.assertNotIn('private_program', clean.raw)
        self.assertEqual(clean.raw.count('[КОД]'), 1)
        self.assertEqual(clean.code_blocks, 1)

    def test_struck_words_inside_an_attributed_quote_keep_their_status(self):
        source = page('<blockquote cite="https://example.test/a"><p>Было <s>12</s> 14 объектов.</p></blockquote>')
        clean, metadata = extract(source, URL)
        self.assertIn('~~12~~ 14 объектов', clean.raw)
        self.assertEqual(metadata['preserved_struck_spans'], 1)
        self.assertEqual(metadata['unresolved_struck_spans'], 0)

    def test_mixed_figure_keeps_quotation_but_records_unresolved_caption_role(self):
        source = page('<figure><img src="photo.png"><blockquote cite="https://example.test/a">'
                      '<p>Цитируемое объяснение.</p></blockquote><figcaption>Неясная подпись</figcaption></figure>')
        clean, metadata = extract(source, URL)
        self.assertIn('Цитируемое объяснение.', clean.raw)
        self.assertEqual(metadata['quotation_scope_review_required'], 1)

    def test_only_separate_terminal_credit_is_removed_and_quoted_or_discussed_credit_is_kept(self):
        url = 'https://zavtra.ru/blogs/example'
        for credit in ['Фото: Анна Примерова/ТАСС', 'Илл. Борис Тестов-Примеров']:
            source = zavtra('<p>Содержательный вывод.</p><p>' + credit + '</p>')
            clean, metadata = extract(source, url)
            self.assertIn('Содержательный вывод.', clean.raw)
            self.assertNotIn(credit, clean.raw)
            self.assertEqual(metadata['removed_terminal_article_credits'], 1)
            for body in ['<p>Пример подписи:</p><p>' + credit + '</p>',
                         '<blockquote cite="https://example.test/a"><p>' + credit + '</p></blockquote>',
                         '<p>' + credit + ' рассказал о съёмке.</p>',
                         '<p>' + credit + '</p><p>Продолжение авторской мысли.</p>']:
                with self.subTest(body=body):
                    self.assertIn(credit, extract(zavtra(body), url)[0].raw)

    def test_policy_is_scoped_to_call_including_failures_and_concurrent_legacy_calls(self):
        source = page('<blockquote cite="https://example.test/a">Цитата.</blockquote>')
        before = previous(source, URL)
        with patch('bench.candidates.article_quotations.previous', side_effect=ValueError('fixture')):
            with self.assertRaises(ValueError):
                extract(source, URL)
        self.assertFalse(retaining_quotations())
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(extract if i % 2 else previous, source, URL) for i in range(12)]
            results = [job.result() for job in jobs]
        for i, result in enumerate(results):
            if i % 2:
                self.assertIn('Цитата.', result[0].raw)
            else:
                self.assertEqual(result, before)
        self.assertFalse(retaining_quotations())

    def test_real_builder_uses_new_extractor_and_quote_policy(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='habr.com', source=page('<blockquote cite="https://example.test/a">Цитируемый тезис.</blockquote>'),
            config_extra=dict(residual_role_policy='article-residual-roles-v4'))
        self.assertEqual(len(selected), 1)
        self.assertIn('Цитируемый тезис.', raw[0])
        self.assertEqual(selected[0]['clean_version'], VERSION)
        self.assertEqual(summary['residual_role_policy'], 'article-residual-roles-v4')

    def test_real_builder_records_mixed_quote_layout_without_early_refusal(self):
        selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='habr.com', source=page('<figure><img src="photo.png">'
                '<blockquote cite="https://example.test/a">Цитата.</blockquote><figcaption>Подпись</figcaption></figure>'))
        self.assertEqual(len(selected), 1)
        self.assertEqual(summary['article_quotation_layout_notes'], 1)
        self.assertEqual(selected[0]['extraction_metadata']['quotation_scope_review_required'], 1)

    def test_real_builder_still_stops_if_credit_cleanup_changes_unrelated_words(self):
        with patch('bench.candidates.article_quotations.only_removed_labels',return_value=False):
            selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(
                VERSION,host='zavtra.ru',source=zavtra('<p>Авторский вывод.</p><p>Фото: Анна Примерова</p>'))
        self.assertEqual(selected, [])
        self.assertEqual(summary['article_credit_recovery_unresolved'], 1)


if __name__ == '__main__':
    unittest.main()
