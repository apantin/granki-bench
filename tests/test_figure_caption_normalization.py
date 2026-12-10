"""Подписи иллюстраций не становятся цитатами; нормализация и откат атомарны."""
import unittest
from unittest.mock import patch

from bench.candidates.figure_caption_normalization import extract, recover, VERSION
from bench.candidates.legacy_snob_captions import extract as previous
from bench.cleaning import CleanText
from test_struck_text import page, URL
import test_cc_clean_version as build_tests


def illustrated(caption='Схе\u00adма устрой\u00adства', *, linked=False):
    image = '<img src="diagram.png">'
    if linked:
        image = '<a href="diagram.png">' + image + '</a>'
    return page('<p>Первое пояснение.</p><figure>' + image + '<figcaption>' + caption
                + '</figcaption></figure><p>Проверяем результат.</p><pre>int result = 1;</pre>')


class FigureCaptionNormalizationTest(unittest.TestCase):
    def test_soft_hyphen_caption_restored_without_new_mixed_figure_hold(self):
        source = illustrated()
        old, old_meta = previous(source, URL)
        self.assertEqual(old_meta['unresolved_article_caption_recovery'], 1)
        clean, meta = extract(source, URL)
        self.assertIn('Схе\u00adма устрой\u00adства', clean.raw)
        self.assertIn('Схема устройства', clean.norm)
        self.assertNotIn('\u00ad', clean.norm)
        self.assertEqual(meta['restored_figure_captions'], 1)
        self.assertEqual(meta['unresolved_article_caption_recovery'], 0)
        self.assertEqual(meta['unresolved_mixed_figures'], 0)
        self.assertEqual(meta['clean_version'], VERSION)
        self.assertEqual(clean.code_blocks, old.code_blocks)
        self.assertEqual(clean.raw.replace('Схе\u00adма устрой\u00adства\n\n', ''), old.raw)
        self.assertEqual(clean.norm.replace('Схема устройства\n\n', ''), old.norm)
        self.assertEqual(previous(source, URL), (old, old_meta))

    def test_linked_image_and_inline_caption_preserve_context(self):
        source = illustrated('Схе\u00adма <strong>нового</strong> устрой\u00adства', linked=True)
        clean, meta = extract(source, URL)
        self.assertEqual(meta['restored_figure_captions'], 1)
        self.assertIn('Схема нового устройства', clean.norm)
        self.assertLess(clean.raw.index('Первое пояснение'), clean.raw.index('Схе\u00adма'))
        self.assertLess(clean.raw.index('Схе\u00adма'), clean.raw.index('Проверяем результат'))

    def test_multiple_captions_are_restored_once_and_in_order(self):
        source = illustrated().replace('<p>Проверяем результат.</p>',
            '<figure><img src="second.png"><figcaption>Вто\u00adрой результат</figcaption></figure>'
            '<p>Проверяем результат.</p>')
        clean, meta = extract(source, URL)
        self.assertEqual(meta['restored_figure_captions'], 2)
        self.assertEqual(clean.norm.count('Схема устройства'), 1)
        self.assertEqual(clean.norm.count('Второй результат'), 1)
        self.assertLess(clean.norm.index('Схема устройства'), clean.norm.index('Второй результат'))

    def test_unknown_layout_preserves_parent_bytes_and_hold(self):
        for original, replacement in [
            ('<img src="diagram.png">', '<img src="diagram.png"><img src="other.png">'),
            ('<img src="diagram.png">', '<img src="diagram.png"><p>Другие сведения.</p>'),
            ('<img src="diagram.png">', '<a href="diagram.png">Ссылка<img src="diagram.png"></a>'),
            ('<figure>', '<figure>Другой текст'),
            ('</figcaption>', '</figcaption>Другой хвост'),
        ]:
            with self.subTest(replacement=replacement):
                source = illustrated().replace(original, replacement)
                old, old_meta = previous(source, URL)
                clean, meta = extract(source, URL)
                self.assertEqual(clean, old)
                self.assertEqual(meta.get('unresolved_article_caption_recovery'),
                                 old_meta.get('unresolved_article_caption_recovery'))
                self.assertEqual(meta['restored_figure_captions'], 0)

    def test_hidden_and_unsafe_caption_or_image_are_not_restored(self):
        for source in [illustrated().replace('<figcaption>', '<figcaption hidden>'),
                       illustrated().replace('<figcaption>', '<figcaption style="display:none">'),
                       illustrated().replace('<img ', '<img onclick="handler()" '),
                       illustrated().replace('<img ', '<img hidden '),
                       illustrated().replace('<img ', '<img style="display:none" ')]:
            with self.subTest(source=source):
                old, _ = previous(source, URL)
                clean, meta = extract(source, URL)
                self.assertEqual(clean, old)
                self.assertEqual(meta['restored_figure_captions'], 0)

    def test_existing_success_credit_and_quote_figure_unchanged(self):
        for source in [illustrated('Схема устройства'), illustrated('Фото: Анна Примерова'),
                       page('<figure><blockquote>Слова эксперта.</blockquote>'
                            '<figcaption>Автор: Анна Примерова</figcaption></figure>'),
                       page('<p>Обычная публикация без иллюстрации.</p>')]:
            with self.subTest(source=source):
                old, _ = previous(source, URL)
                clean, meta = extract(source, URL)
                self.assertEqual(clean, old)
                self.assertEqual(meta['restored_figure_captions'], 0)

    def test_other_hold_is_never_discharged(self):
        source = illustrated()
        old, metadata = previous(source, URL)
        clean, meta = recover(source, URL, old, metadata | {'unresolved_console_results': 1})
        self.assertEqual(clean, old)
        self.assertEqual(meta['unresolved_console_results'], 1)
        self.assertEqual(meta['unresolved_article_caption_recovery'], 1)

    def test_existing_hold_can_remain_while_caption_is_restored(self):
        source = illustrated()
        old, metadata = previous(source, URL)

        def held_rerun(*args):
            clean, meta = previous(*args)
            return clean, meta | {'unresolved_console_results': 1}

        with patch('bench.candidates.figure_caption_normalization.previous', side_effect=held_rerun):
            clean, meta = recover(source, URL, old, metadata | {'unresolved_console_results': 1})
        self.assertIn('Схема устройства', clean.norm)
        self.assertEqual(meta['restored_figure_captions'], 1)
        self.assertEqual(meta['unresolved_console_results'], 1)
        self.assertEqual(meta['unresolved_article_caption_recovery'], 0)

    def test_wrong_parent_and_unbound_main_fail_closed(self):
        source = illustrated()
        old, metadata = previous(source, URL)
        with self.assertRaises(ValueError):
            recover(source, URL, old, metadata | {'clean_version': 'different'})
        clean, meta = recover(source, URL, old, metadata | {'extraction_method': 'different'})
        self.assertEqual(clean, old)
        self.assertEqual(meta['unresolved_article_caption_recovery'], 1)

    def test_partial_recovery_and_failed_inverse_guards_keep_hold(self):
        source = illustrated()
        old, metadata = previous(source, URL)
        clean, meta = recover(source, URL, old, metadata | {'unresolved_article_caption_recovery': 2})
        self.assertEqual(clean, old)
        self.assertEqual(meta['unresolved_article_caption_recovery'], 2)
        with patch('bench.candidates.figure_caption_normalization.only_added_captions', return_value=False):
            clean, meta = recover(source, URL, old, metadata)
        self.assertEqual(clean, old)
        self.assertEqual(meta['unresolved_article_caption_recovery'], 1)

    def test_changed_code_author_or_new_hold_are_rejected(self):
        source = illustrated()
        old, metadata = previous(source, URL)
        good, fresh = extract(source, URL)
        for clean, extra in [(CleanText(good.raw, good.norm, good.code_blocks + 1), {}),
                             (good, {'author': 'Другой Автор'}),
                             (good, {'unresolved_mixed_figures': 1})]:
            with self.subTest(extra=extra), patch(
                'bench.candidates.figure_caption_normalization.previous',
                return_value=(clean, fresh | {'clean_version': metadata['clean_version']} | extra)):
                result, meta = recover(source, URL, old, metadata)
            self.assertEqual(result, old)
            self.assertEqual(meta['unresolved_article_caption_recovery'], 1)

    def test_real_builder_and_v7_roles_accept_restored_caption(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='habr.com', source=illustrated(),
            config_extra=dict(completeness_policy='explicit-source-cut-v1',
                              residual_role_policy='article-residual-roles-v7'))
        self.assertEqual(len(selected), 1)
        self.assertIn('Схе\u00adма устрой\u00adства', raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['restored_figure_captions'], 1)
        self.assertEqual(summary['residual_role_policy'], 'article-residual-roles-v7')

    def test_real_builder_keeps_unsupported_caption_hold(self):
        source = illustrated().replace('<img src="diagram.png">',
                                       '<img src="diagram.png"><img src="other.png">')
        selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='habr.com', source=source)
        self.assertEqual(selected, [])
        self.assertEqual(summary['article_caption_recovery_unresolved'], 1)
