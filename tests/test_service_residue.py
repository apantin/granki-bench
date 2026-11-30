"""Синтетические служебные подписи и контрпримеры собственной прозы."""
import unittest
from unittest.mock import patch

from bench.candidates.service_residue import VERSION, extract
from bench.candidates.body_tails import extract as previous
from test_body_tails import journal
from test_navigation_cleaning import page
from test_publication_body import zavtra
import test_cc_clean_version as build_tests


def image():
    return '<a href="https://images.example.test/large.jpg"><img src="small.jpg" alt="Иллюстрация"></a>'


def gallery():
    return ('Своя вводка.<br>01.<br>' + image() + '<br>02. Свой важный факт.<br>'
            + image() + '<br>03.<br>' + image() + '<br>Собственный вывод.')


def caption():
    return ('<div class="diz"><img src="picture.jpg" alt="Пример подписи">'
            '<div itemprop="caption">Пример <a href="/source/">подписи</a></div></div>')


def signed(body):
    return zavtra(body).replace('<html>', '<html><head><meta name="author" content="А Примеров"></head>')


class ServiceResidueTest(unittest.TestCase):
    lj = 'https://writer.livejournal.com/7.html'
    editor = 'https://zavtra.ru/blogs/example'
    corporate = 'https://texterra.ru/blog/example'

    def unchanged(self, source, url):
        self.assertEqual(extract(source, url)[0], previous(source, url)[0])

    def test_typed_caption_is_removed_and_surrounding_prose_kept(self):
        source = page('<p>Свой первый факт.</p>' + caption() + 'Внешний собственный хвост.'
                      '<p>Свой итог.</p>', 'texterra.ru', itemprop=True)
        before, old = previous(source, self.corporate)
        self.assertIn('Пример подписи', before.raw)
        clean, meta = extract(source, self.corporate)
        self.assertNotIn('Пример подписи', clean.raw)
        for text in ['Свой первый факт.', 'Внешний собственный хвост.', 'Свой итог.']:
            self.assertIn(text, clean.raw)
        self.assertEqual(meta['removed_typed_image_captions'], 1)
        for k in ['author', 'author_method', 'date', 'title', 'extraction_method']:
            self.assertEqual(meta.get(k), old.get(k))

    def test_caption_requires_exact_role_picture_and_independent_label(self):
        for body in [caption().replace('itemprop="caption"', 'class="caption"'),
                     caption().replace('alt="Пример подписи"', 'alt="Другое изображение"'),
                     caption().replace('<img src="picture.jpg" alt="Пример подписи">', ''),
                     caption().replace('<div class="diz">', '<div class="diz">Собственная проза.'),
                     caption().replace('</a></div>', '</a><pre>Важный код</pre></div>'),
                     caption().replace('itemprop="caption"', 'itemprop="caption author"'),
                     caption().replace('<div itemprop', '<div cite="https://foreign.example/" itemprop')]:
            with self.subTest(body=body):
                self.unchanged(page(body, 'texterra.ru', itemprop=True), self.corporate)

    def test_caption_inside_quote_and_unbound_neighbor_are_unchanged(self):
        for body in ['<blockquote>' + caption() + '</blockquote>', '<q>' + caption() + '</q>']:
            self.unchanged(page(body, 'texterra.ru', itemprop=True), self.corporate)
        source = page('<p>Своё содержание.</p>', 'texterra.ru', itemprop=True)
        self.unchanged(source.replace('</body>', caption() + '</body>'), self.corporate)

    def test_terminal_flat_signature_matches_declared_author(self):
        source = signed('<p>Важный собственный вывод.</p><br>А. ПРИМЕРОВ<br>'
                        '<div></div><script>untrusted();</script><p></p>')
        before, old = previous(source, self.editor)
        self.assertIn('А. ПРИМЕРОВ', before.raw)
        clean, meta = extract(source, self.editor)
        self.assertNotIn('А. ПРИМЕРОВ', clean.raw)
        self.assertIn('Важный собственный вывод.', clean.raw)
        self.assertEqual(meta['removed_terminal_flat_signatures'], 1)
        self.assertEqual(meta.get('author'), old.get('author'))

    def test_name_in_prose_wrong_author_continuation_and_other_host_are_kept(self):
        for body in ['<p>Собственный вывод.</p><br>Б. ПРИМЕРОВ<br>',
                     '<p>Автор объяснил решение: А. ПРИМЕРОВ</p>',
                     '<p>Вывод.</p><br>А. ПРИМЕРОВ<br>Важное продолжение.',
                     '<p>Вывод.</p><br>А. ПРИМЕРОВ<br><img alt="Собственная схема">',
                     '<p>Вывод.</p><blockquote><br>А. ПРИМЕРОВ</blockquote>',
                     '<p>Вывод.</p><br>А. ПРИМЕРОВ: выводы редакции']:
            with self.subTest(body=body):
                self.unchanged(signed(body), self.editor)
        source = signed('<p>Вывод.</p><br>А. ПРИМЕРОВ<br>')
        self.unchanged(source, 'https://elsewhere.example/post')
        self.unchanged(source.replace('content="А Примеров"', 'content=""'), self.editor)

    def test_photo_ordinals_removed_but_caption_prose_and_order_kept(self):
        source = journal(gallery())
        clean, meta = extract(source, self.lj)
        self.assertNotIn('\n01.\n', clean.raw)
        self.assertNotIn('\n03.\n', clean.raw)
        self.assertIn('02. Свой важный факт.', clean.raw)
        self.assertLess(clean.raw.index('Своя вводка.'), clean.raw.index('02. Свой важный факт.'))
        self.assertLess(clean.raw.index('02. Свой важный факт.'), clean.raw.index('Собственный вывод.'))
        self.assertEqual(meta['removed_empty_photo_ordinals'], 2)

    def test_ordinary_lists_single_number_and_nested_labels_kept(self):
        for body in ['Свои пункты:<br>01.<br>02.<br>Продолжение.',
                     'Своя проза.<br>01.<br>' + image(),
                     '<div>' + gallery() + '</div>',
                     '<ul><li>01.</li><li>02.</li></ul>' + image(),
                     gallery().replace(image(), '<a href="/reference/">Ссылка с собственным объяснением</a>')]:
            with self.subTest(body=body):
                self.unchanged(journal(body), self.lj)
        self.unchanged(journal(gallery()), 'https://other.example/post')

    def test_repeated_or_reordered_photo_numbers_and_other_numbered_prose(self):
        for body in [gallery().replace('02. Свой', '04. Свой'),
                     gallery().replace('03.<br>', '02.<br>'),
                     gallery() + '<br>04. Свой комментарий к видео.<br><iframe></iframe>']:
            with self.subTest(body=body):
                clean, meta = extract(journal(body), self.lj)
                self.assertNotIn('\n01.\n', clean.raw)
                self.assertIn('Свой важный факт.', clean.raw)
                self.assertEqual(meta['removed_empty_photo_ordinals'], 2)
                if 'комментарий' in body:
                    self.assertIn('04. Свой комментарий к видео.', clean.raw)
        self.unchanged(journal(gallery() + '<br>04.<br>Без связанного изображения.'), self.lj)

    def test_unsafe_image_or_inline_foreign_role_is_kept(self):
        for body in [gallery().replace('<img ', '<img onload="untrusted()" '),
                     gallery().replace('<img ', '<img onload="untrusted()" ', 1),
                     gallery().replace('<br>01.', '<br cite="https://other.example/">01.'),
                     caption().replace('<img ', '<img onload="untrusted()" ')]:
            with self.subTest(body=body):
                self.unchanged(journal(body) if '01.' in body else page(body, 'texterra.ru', itemprop=True),
                               self.lj if '01.' in body else self.corporate)

    def test_raw_norm_soft_hyphen_and_typed_code_stay_consistent(self):
        source = page('<p>Собст\u00adвенная проза.</p><pre>print(1)</pre>' + caption(),
                      'texterra.ru', itemprop=True)
        clean, meta = extract(source, self.corporate)
        before, _ = previous(source, self.corporate)
        self.assertIn('\u00ad', clean.raw)
        self.assertNotIn('\u00ad', clean.norm)
        self.assertEqual(clean.code_blocks, before.code_blocks)
        self.assertEqual(clean.raw.count('[КОД]'), 1)
        self.assertEqual(meta['removed_typed_image_captions'], 1)

    def test_changed_method_rolls_back_entire_cleanup(self):
        source = page(caption(), 'texterra.ru', itemprop=True)
        clean, meta = previous(source, self.corporate)
        with patch('bench.candidates.service_residue.previous', side_effect=[(clean, meta), (clean, meta | dict(extraction_method='other'))]):
            after, diagnostic = extract(source, self.corporate)
        self.assertEqual(after, clean)
        self.assertEqual(diagnostic['unresolved_service_residue'], 1)
        self.assertEqual(diagnostic['removed_typed_image_captions'], 0)

    def test_real_builder_selects_opt_in_and_completeness(self):
        source = page('<p>Собственный вывод.</p>' + caption(), 'texterra.ru', itemprop=True)
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='texterra.ru', source=source,
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]['clean_version'], VERSION)
        self.assertEqual(summary['clean_version'], VERSION)
        self.assertNotIn('Пример подписи', raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['removed_typed_image_captions'], 1)


if __name__ == '__main__':
    unittest.main()
