"""Статус исправления сохраняется отдельно от самих слов и кода."""
import unittest
from unittest.mock import patch

from bench.candidates.struck_text import extract, VERSION
from bench.candidates.terminal_navigation import extract as previous
import test_cc_clean_version as build_tests

URL = 'https://habr.com/ru/articles/123/'


def page(body):
    return ('<html><head><meta name="author" content="Автор Примеров"></head><body>'
            '<h1>Проверка исправления</h1><div id="post-content-body">'
            '<p>Самостоятельное объяснение результата.</p>' + body + '</div></body></html>')


class StruckTextTest(unittest.TestCase):
    def test_native_tags_preserve_both_readings_and_tail(self):
        for tag in ['s', 'strike', 'del']:
            with self.subTest(tag=tag):
                source = page(f'<p>Скорость в <{tag}>12 раз</{tag}> сотни раз выше.</p>')
                before, old = previous(source, URL)
                clean, meta = extract(source, URL)
                self.assertIn('в ~~12 раз~~ сотни раз выше.', clean.raw)
                self.assertEqual(clean.raw.replace('~~', ''), before.raw)
                self.assertEqual(clean.norm.replace('~~', ''), before.norm)
                self.assertEqual(meta['preserved_struck_spans'], 1)
                self.assertEqual(meta['unresolved_struck_spans'], 0)
                for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
                    self.assertEqual(meta.get(key), old.get(key))
                self.assertEqual(meta['clean_version'], VERSION)
                self.assertEqual(previous(source, URL), (before, old))

    def test_inline_children_and_external_tail_keep_order_without_added_words(self):
        source = page('<p>Это <s><b>старое</b> <a href="/example">объяснение</a></s>, теперь точнее.</p>')
        before, _ = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertIn('~~старое объяснение~~, теперь точнее.', clean.raw)
        self.assertEqual(clean.raw.replace('~~', ''), before.raw)
        self.assertEqual(meta['preserved_struck_spans'], 1)

    def test_previously_retained_unattributed_callout_preserves_correction_status(self):
        source = page('<blockquote>Нужно <s>12</s> сотни операций.</blockquote>')
        before, _ = previous(source, URL)
        self.assertIn('12 сотни операций', before.raw)
        clean, meta = extract(source, URL)
        self.assertIn('~~12~~ сотни операций', clean.raw)
        self.assertEqual(clean.raw.replace('~~', ''), before.raw)
        self.assertEqual(meta['preserved_struck_spans'], 1)

    def test_multiple_spans_and_keyboard_markup_preserve_existing_repairs(self):
        source = page('<p>Нажмите <Alt + Tab>: <s>первое</s> и <del>второе</del>, затем третье.</p>')
        before, old = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertIn('~~первое~~ и ~~второе~~', clean.raw)
        self.assertIn('<Alt + Tab>', clean.raw)
        self.assertEqual(meta['preserved_struck_spans'], 2)
        self.assertEqual(meta['recovered_keyboard_chord_markup'], old['recovered_keyboard_chord_markup'])
        self.assertEqual(clean.raw.replace('~~', ''), before.raw)

    def test_foreign_quote_code_navigation_and_unrelated_page_are_untouched(self):
        for body in ['<blockquote cite="https://example.test/quote"><s>Чужое исправление.</s></blockquote>',
                     '<pre><code><s>Строка программы.</s></code></pre>',
                     '<p><code><s>Встроенный код.</s></code></p>',
                     '<nav><s>Навигация.</s></nav>', '<p>Своя мысль.</p>']:
            with self.subTest(body=body):
                source = page(body)
                before, _ = previous(source, URL)
                clean, meta = extract(source, URL)
                self.assertEqual(clean, before)
                self.assertEqual(meta['preserved_struck_spans'], 0)

    def test_nested_block_hidden_and_styled_nodes_are_unresolved(self):
        for body in ['<p><s>Старое <del>ещё старше</del></s> новое.</p>',
                     '<del><p>Удалённый абзац.</p></del>',
                     '<p><s hidden>Невидимое.</s> Видимое.</p>',
                     '<p><span style="display:none"><s>Невидимое.</s></span></p>',
                     '<p><s style="color:red">Уточнение.</s></p>',
                     '<p><s><span onclick="example()">Событие.</span></s></p>',
                     '<p><s>Первая<br>вторая строка.</s></p>']:
            with self.subTest(body=body):
                source = page(body)
                before, _ = previous(source, URL)
                clean, meta = extract(source, URL)
                self.assertEqual(clean, before)
                self.assertEqual(meta['preserved_struck_spans'], 0)
                self.assertGreater(meta['unresolved_struck_spans'], 0)

    def test_literal_markers_are_not_confused_with_added_markup(self):
        source = page('<p>Литерал ~~старое~~; <s>другая мысль</s>.</p>')
        before, _ = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertEqual(clean, before)
        self.assertEqual(meta['unresolved_struck_spans'], 1)

    def test_unbound_body_returns_exact_previous_result(self):
        source = page('<p><s>Прежнее.</s> Новое.</p>')
        before, old = previous(source, URL)
        with patch('bench.candidates.struck_text.choose_main', return_value=(None, 'none')), \
             patch('bench.candidates.struck_text.choose_editorial_main', return_value=(None, 'none')):
            clean, meta = extract(source, URL)
        self.assertEqual(clean, before)
        self.assertEqual(meta['preserved_struck_spans'], 0)

    def test_unexpected_reextraction_change_returns_exact_previous_result(self):
        source = page('<p><s>Прежнее.</s> Новое.</p>')
        before, old = previous(source, URL)
        for changed, metadata in [(before.__class__('Изменилось.\n', 'Изменилось.\n'), old),
                                  (before, old | {'extraction_method': 'other'}),
                                  (before.__class__(before.raw, before.norm, before.code_blocks + 1), old)]:
            with self.subTest(metadata=metadata.get('extraction_method')):
                with patch('bench.candidates.struck_text.previous', side_effect=[(before, old), (changed, metadata)]):
                    clean, meta = extract(source, URL)
                self.assertEqual(clean, before)
                self.assertEqual(meta['preserved_struck_spans'], 0)
                self.assertEqual(meta['unresolved_struck_spans'], 1)

    def test_real_builder_records_explicit_candidate(self):
        source = page('<p>Это <s>старое</s> уточнённое объяснение.</p>')
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest.run_build(
            self, VERSION, host='habr.com', source=source,
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertIn('~~старое~~ уточнённое', raw[0])
        self.assertEqual(selected[0]['clean_version'], VERSION)
        self.assertEqual(summary['clean_version'], VERSION)
        self.assertEqual(selected[0]['extraction_metadata']['preserved_struck_spans'], 1)
