"""Синтетические native-виджеты и фотокредит, включая сохранение авторской прозы."""
import unittest
from unittest.mock import patch

from bench.candidates.blog_residue import extract, VERSION
from bench.candidates.terminal_navigation import extract as previous
import test_cc_clean_version as build_tests

URL = 'https://example-author.livejournal.com/123.html'


def panel():
    return ('<section class="category-panel" nglj-cat-suggester="" '
            'ng-show="catSuggester.isShown()" ng-cloak="">'
            '<span class="category-panel__caption">Category:</span><ul class="category-panel__list">'
            '<li class="category-panel__item js--cat-item" data-human-name="пример" '
            'ng-show="catSuggester.catIsShown({ humanName: \'пример\' })">'
            '<span class="tag"><a class="tag__link" href="https://www.livejournal.com/category/example?utm_source=post">пример</a></span></li>'
            '<li class="category-panel__item" ng-show="catSuggester.getCancelledCats().length &gt; 0" '
            'ng-click="catSuggester.reacceptAll()"><a class="category-panel__link" href="">Cancel</a></li>'
            '</ul></section>')


def page(body='', widget='', fallback=False):
    content = ('<h1>Синтетическая публикация</h1><p>Первый собственный абзац с важным условием.</p>'
               '<p>Категория примера не меняет смысл авторской фразы.</p>' + body)
    if not fallback:
        content = '<article class="b-singlepost-body entry-content">' + content + '</article>'
    return ('<html><head><meta name="author" content="Автор Примеров"></head><body>'
            '<article class="aentry-post">' + content + widget + '</article></body></html>')


class BlogResidueTests(unittest.TestCase):
    def unchanged(self, source, url=URL):
        before, _ = previous(source, url)
        clean, meta = extract(source, url)
        self.assertEqual(clean, before)
        self.assertEqual(meta['removed_native_category_panels'], 0)
        self.assertEqual(meta['removed_terminal_photo_credits'], 0)
        self.assertEqual(meta['clean_version'], VERSION)

    def test_native_panel_is_removed_in_fallback_without_losing_prose(self):
        source = page('<p>Второй собственный абзац объясняет полученный результат.</p>', panel(), True)
        before, _ = previous(source, URL)
        self.assertIn('Cancel', before.raw)
        clean, meta = extract(source, URL)
        self.assertNotIn('Cancel', clean.raw)
        for value in ['важным условием', 'Категория примера', 'полученный результат']:
            self.assertIn(value, clean.raw)
        self.assertEqual(meta['removed_native_category_panels'], 1)
        self.assertEqual(meta['unresolved_blog_residue'], 0)

    def test_panel_outside_bound_body_does_not_change_its_bytes(self):
        source = page('<p>Собственный вывод.</p>', panel())
        before, _ = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertEqual(clean, before)
        self.assertEqual(meta['removed_native_category_panels'], 1)

    def test_unknown_widget_and_nested_author_examples_are_not_deleted(self):
        variants = [panel().replace('nglj-cat-suggester=""', ''),
                    panel().replace('class="tag__link"', 'class="ordinary-link"'),
                    panel().replace('www.livejournal.com/category/example', 'foreign.test/category/example'),
                    panel().replace('utm_source=post', 'redirect=article'),
                    panel().replace('</ul>', '<li>Собственное объяснение.</li></ul>'),
                    panel().replace('>Cancel<', '><b>Cancel</b><'),
                    panel().replace('class="category-panel"', 'class="category-panel author-note"')]
        for widget in variants:
            with self.subTest(widget=widget):
                self.unchanged(page('', widget, True))
        self.unchanged(page('<blockquote><article class="aentry-post">' + panel() + '</article></blockquote>'))
        self.unchanged(page('<article class="aentry-post">' + panel() + '</article>'))
        self.unchanged(page('', panel(), True), 'https://example.test/article')

    def test_terminal_photo_credit_is_separate_from_text_code_and_identity(self):
        source = page('<pre><code>print(1)</code></pre><img src="image.jpg">'
                      '<br>Собственный вывод.<br>Фотографии Анны Примеровой (Город)')
        before, old = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertIn('Фотографии Анны', before.raw)
        self.assertNotIn('Фотографии Анны', clean.raw)
        for value in ['Собственный вывод.', '[КОД]', 'важным условием']:
            self.assertIn(value, clean.raw)
        self.assertEqual(clean.code_blocks, before.code_blocks)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(meta.get(key), old.get(key))
        self.assertEqual(meta['removed_terminal_photo_credits'], 1)

    def test_credit_like_prose_and_incomplete_context_are_kept(self):
        for tail in ['Фотографии Анны Примеровой помогли нам уточнить детали.',
                     'Фотографии Анны Примеровой<br>Дальнейшая собственная мысль.',
                     'Фотографии Анны Примеровой<img src="second.jpg">',
                     'Фотографии с места события.', 'Фотографии Анны',
                     '<span>Фотографии Анны Примеровой</span>']:
            with self.subTest(tail=tail):
                self.unchanged(page('<img src="image.jpg"><br>' + tail))
        self.unchanged(page('<br>Фотографии Анны Примеровой'))

    def test_unrelated_reextraction_changes_roll_back(self):
        source = page('<img src="image.jpg"><br>Фото: Анна Примерова')
        before, meta = previous(source, URL)
        for changed, metadata in [(before, meta | {'extraction_method': 'other'}),
                                  (type(before)(before.raw + 'Новая проза.', before.norm), meta),
                                  (type(before)('Первый собственный абзац.\n', 'Первый собственный абзац.\n'), meta)]:
            with patch('bench.candidates.blog_residue.previous', side_effect=[(before, meta), (changed, metadata)]):
                clean, result = extract(source, URL)
            self.assertEqual(clean, before)
            self.assertEqual(result['unresolved_blog_residue'], 1)
            self.assertEqual(result['removed_terminal_photo_credits'], 0)

    def test_real_builder_records_new_version(self):
        source = page('<p>Содержательный итог объяснения.</p><img src="image.jpg"><br>Фото: Анна Примерова')
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest.run_build(
            self, VERSION, host='example-author.livejournal.com', source=source,
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertNotIn('Фото:', raw[0])
        self.assertIn('Содержательный итог', raw[0])
        self.assertEqual(summary['clean_version'], VERSION)


if __name__ == '__main__':
    unittest.main()
