"""Композиция исправлений v44 и нативного зачёркивания без потери слов."""
import unittest
from unittest.mock import patch

from bench.candidates import bound_struck_text as candidate
from bench.candidates.bound_introductions import extract as parent, VERSION as PARENT
from bench.candidates.struck_text import extract as old_struck
from test_struck_text import page, URL
from test_blog_residue import page as blog, panel, URL as BLOG_URL
from test_editorial_roles import netology
import test_cc_clean_version as build_tests


class BoundStruckTextTest(unittest.TestCase):
    def test_native_tags_preserve_all_words_identity_and_cached_result(self):
        for tag in ['s', 'strike', 'del']:
            with self.subTest(tag=tag):
                source = page(f'<p>Это <{tag}><b>старое</b> объяснение</{tag}>, теперь точнее.</p>')
                before, metadata = parent(source, URL)
                original = dict(metadata)
                clean, after = candidate.extract(source, URL)
                self.assertEqual(candidate.from_v44(source, URL, before, metadata), (clean, after))
                self.assertEqual(metadata, original)
                self.assertIn('~~старое объяснение~~, теперь точнее.', clean.raw)
                self.assertEqual(clean.raw.replace('~~', ''), before.raw)
                self.assertEqual(clean.norm.replace('~~', ''), before.norm)
                self.assertEqual(clean.code_blocks, before.code_blocks)
                for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
                    self.assertEqual(after.get(key), metadata.get(key))
                self.assertEqual(after['preserved_struck_spans'], 1)
                self.assertEqual(after['unresolved_struck_spans'], 0)
                self.assertEqual(after['struck_scope_review_required'], 0)
                self.assertEqual(after['clean_version'], candidate.VERSION)
                self.assertEqual(parent(source, URL), (before, metadata))

    def test_composition_keeps_editorial_intro_removal(self):
        lead = 'Юрист компании Иван Петров рассказал «Нетологии», как защитить документы.'
        source = netology('<p>' + lead + '</p><p>Это <s>старое</s> уточнённое объяснение.</p>')
        url = 'https://netology.ru/blog/example'
        clean, metadata = candidate.extract(source, url)
        before, _ = parent(source, url)
        self.assertNotIn(lead, clean.raw)
        self.assertIn('~~старое~~ уточнённое', clean.raw)
        self.assertEqual(clean.raw.replace('~~', ''), before.raw)
        self.assertEqual(metadata['removed_bound_editorial_introductions'], 1)

    def test_composition_keeps_native_ui_and_photo_credit_removal(self):
        source = blog('<p>Это <s>старое</s> объяснение.</p>', panel(), True)
        before, _ = parent(source, BLOG_URL)
        clean, metadata = candidate.extract(source, BLOG_URL)
        self.assertIn('~~старое~~', clean.raw)
        self.assertNotIn('Cancel', clean.raw)
        # Прежний fallback уже может сериализовать s в Markdown.
        self.assertEqual(clean.raw.replace('~~', ''), before.raw.replace('~~', ''))
        self.assertEqual(metadata['removed_native_category_panels'], 1)
        self.assertIn('Cancel', old_struck(source, BLOG_URL)[0].raw)
        source = blog('<p>Это <s>старое</s> объяснение.</p><img src="image.jpg">'
                      '<br>Собственный вывод.<br>Фото: Анна Примерова')
        before, _ = parent(source, BLOG_URL)
        clean, metadata = candidate.extract(source, BLOG_URL)
        self.assertIn('~~старое~~', clean.raw)
        self.assertNotIn('Фото:', clean.raw)
        self.assertEqual(clean.raw.replace('~~', ''), before.raw)
        self.assertEqual(metadata['removed_terminal_photo_credits'], 1)

    def test_code_foreign_quote_and_navigation_are_excluded_own_callout_preserved(self):
        source = page('<pre><code><s>Программа</s></code></pre>'
                      '<blockquote cite="https://example.test/quote"><s>Чужое.</s></blockquote>'
                      '<nav><s>Меню.</s></nav><blockquote>Это <s>старое</s> объяснение.</blockquote>')
        before, _ = parent(source, URL)
        clean, metadata = candidate.extract(source, URL)
        self.assertIn('~~старое~~', clean.raw)
        self.assertEqual(clean.raw.replace('~~', ''), before.raw)
        self.assertEqual(metadata['preserved_struck_spans'], 1)
        self.assertEqual(metadata['unresolved_struck_spans'], 0)

    def test_uncertain_structure_and_literal_markers_are_held(self):
        for body in ['<p><s>Старое <del>ещё старше</del></s> новое.</p>',
                     '<del><p>Удалённый абзац.</p></del>',
                     '<p><s hidden>Невидимое.</s> Видимое.</p>',
                     '<p><s style="color:red">Уточнение.</s></p>',
                     '<p>Литерал ~~старое~~; <s>другая мысль</s>.</p>']:
            with self.subTest(body=body):
                source = page(body)
                before, _ = parent(source, URL)
                clean, metadata = candidate.extract(source, URL)
                self.assertEqual(clean, before)
                self.assertGreater(metadata['unresolved_struck_spans'], 0)

    def test_wrong_parent_version_is_rejected(self):
        source = page('<p>Объяснение.</p>')
        before, metadata = parent(source, URL)
        with self.assertRaises(ValueError):
            candidate.from_v44(source, URL, before, metadata | {'clean_version': 'other'})

    def test_missing_native_scope_needs_review_only_when_struck_tag_exists(self):
        for body, expected in [('<p><s>Старое</s> новое.</p>', 1), ('<p>Объяснение.</p>', 0)]:
            source = page(body)
            before, metadata = parent(source, URL)
            with patch.object(candidate, 'bind', return_value=None), \
                 patch.object(candidate, 'choose_main', return_value=(None, 'none')), \
                 patch.object(candidate, 'choose_editorial_main', return_value=(None, 'none')):
                clean, after = candidate.from_v44(source, URL, before, metadata)
            self.assertEqual(clean, before)
            self.assertEqual(after['struck_scope_review_required'], expected)

    def test_reextraction_rolls_back_words_attribution_and_code_changes(self):
        source = page('<p><s>Старое</s> новое.</p>')
        before, metadata = parent(source, URL)
        for changed, after in [(type(before)('Другая мысль.', 'Другая мысль.'), metadata),
                               (before, metadata | {'author': 'Другой Автор'}),
                               (type(before)(before.raw, before.norm, before.code_blocks + 1), metadata)]:
            with self.subTest(after=after.get('author')):
                with patch.object(candidate, 'previous', return_value=(changed, after)):
                    clean, result = candidate.from_v44(source, URL, before, metadata)
                self.assertEqual(clean, before)
                self.assertEqual(result['unresolved_struck_spans'], 1)

    def test_builder_explicit_version_and_unresolved_hold_before_selection(self):
        source = page('<p>Это <s>старое</s> уточнённое объяснение.</p>')
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest.run_build(
            self, candidate.VERSION, host='habr.com', source=source,
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertIn('~~старое~~', raw[0])
        self.assertEqual(summary['clean_version'], candidate.VERSION)
        source = page('<p><s style="color:red">Старое</s> новое объяснение.</p>')
        selected, summary, _, _, _ = build_tests.CleanVersionBuildTest.run_build(
            self, candidate.VERSION, host='habr.com', source=source)
        self.assertEqual(selected, [])
        self.assertEqual(summary['unresolved_struck_documents'], 1)
        selected, _, _, _, _ = build_tests.CleanVersionBuildTest.run_build(
            self, PARENT, host='habr.com', source=source)
        self.assertEqual(len(selected), 1)


if __name__ == '__main__':
    unittest.main()
