"""Конечный UI удаляется отдельно от прозы, ссылок и видеодемонстраций."""
import unittest
from unittest.mock import patch

from bench.candidates.terminal_navigation import extract, VERSION
from bench.candidates.comment_results import extract as previous
import test_cc_clean_version as build_tests


URL = 'https://texterra.ru/blog/example-article.html'


def page(body):
    return ('<html><head><meta name="author" content="Автор Примеров"></head><body>'
            '<article><h1>Синтетическое объяснение</h1><div class="article-content">'
            '<p>Самостоятельное объяснение с важным условием.</p>' + body + '</div></article></body></html>')


def button(href='https://vk.com/example_community'):
    return ('<div class="but_pod"><a class="btn_share" href="' + href
            + '" target="_blank">Открыть сообщество</a></div>')


class TerminalNavigationTest(unittest.TestCase):
    def unchanged(self, source, url=URL):
        before, _ = previous(source, url)
        clean, meta = extract(source, url)
        self.assertEqual(clean, before)
        self.assertEqual(meta['removed_terminal_community_buttons'], 0)
        self.assertEqual(meta['clean_version'], VERSION)

    def test_terminal_typed_community_button_removed_without_losing_author_data(self):
        body = ('<p>Нажмите <Alt + Tab>, затем проверьте результат.</p>'
                '<pre><code>print(1)</code></pre>'
                '<table><tr><th>Параметр</th><th>Значение</th></tr><tr><td>Расход</td><td>8</td></tr></table>'
                '<p>Здесь заканчивается собственный вывод.</p>' + button())
        source = page(body)
        before, old = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertIn('Открыть сообщество', before.raw)
        self.assertNotIn('Открыть сообщество', clean.raw)
        for value in ['важным условием', '<Alt + Tab>', '[КОД]', 'Расход', '8', 'собственный вывод']:
            self.assertIn(value, clean.raw)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method', 'recovered_keyboard_chord_markup']:
            self.assertEqual(meta.get(key), old.get(key))
        self.assertEqual(clean.code_blocks, before.code_blocks)
        self.assertEqual(meta['removed_terminal_community_buttons'], 1)
        self.assertEqual(meta['unresolved_terminal_community_buttons'], 0)
        self.assertEqual(meta['quality_review'], 'pending')

    def test_only_tracking_query_and_ordinary_community_destinations_are_supported(self):
        for href in ['https://vk.com/club123', '//www.vk.com/example_community/',
                     'https://vk.com/example_community?utm_source=article']:
            with self.subTest(href=href):
                clean, meta = extract(page(button(href)), URL)
                self.assertNotIn('Открыть сообщество', clean.raw)
                self.assertEqual(meta['removed_terminal_community_buttons'], 1)

    def test_unknown_destinations_do_not_authorize_removal(self):
        for href in ['https://foreign.test/example_community', 'https://vk.com:443/example_community',
                     'https://@vk.com/example_community', 'https://vk.com@foreign.test/example_community',
                     'https://vk.com/example_community?redirect=other', 'https://vk.com/example_community#example',
                     'https://vk.com/example_community/other', 'javascript:example()', '/blog/other.html']:
            with self.subTest(href=href):
                self.unchanged(page(button(href)))

    def test_nonterminal_mixed_and_nested_roles_keep_all_author_text(self):
        for body in [button() + '<p>Собственное дальнейшее объяснение.</p>',
                     button() + 'Собственный внешний хвост.',
                     button() + '<img src="own-diagram.png">',
                     button().replace('<a ', 'Своя оговорка.<a '),
                     button().replace('</a>', '</a> Своя мысль.'),
                     button().replace('</a>', '<strong>Содержательное уточнение.</strong></a>'),
                     '<section>' + button() + '</section>', '<blockquote>' + button() + '</blockquote>',
                     button().replace('but_pod', 'but_pod author-note'),
                     button().replace('btn_share', 'ordinary-link'),
                     button().replace('<a ', '<a onclick="example()" '),
                     button().replace('<div ', '<div style="display:block" ')]:
            with self.subTest(body=body):
                self.unchanged(page(body))

    def test_videos_and_ordinary_links_are_preserved(self):
        video = ('<div class="readblogmore video" data-img="example.jpg">'
                 '<a href="https://www.youtube.com/watch?v=example">Демонстрация процесса</a></div>')
        ordinary = '<p>Автор предлагает <a href="https://vk.com/example_community">пример из сообщества</a>.</p>'
        source = page(video + ordinary + '<p>Объяснение результата.</p>' + button())
        clean, meta = extract(source, URL)
        for value in ['Демонстрация процесса', 'пример из сообщества', 'Объяснение результата.']:
            self.assertIn(value, clean.raw)
        self.assertNotIn('Открыть сообщество', clean.raw)
        self.assertEqual(meta['removed_terminal_community_buttons'], 1)

    def test_other_publisher_ambiguous_or_different_body_preserves_previous_result(self):
        source = page(button())
        self.unchanged(source, 'https://example.test/article')
        self.unchanged(source.replace('class="article-content"', 'itemprop="articleBody"'))
        self.unchanged(source.replace('</article>', '<div class="article-content">Другая область.</div></article>'))

    def test_reextraction_method_change_returns_previous_bytes(self):
        source = page(button())
        before, meta = previous(source, URL)
        with patch('bench.candidates.terminal_navigation.previous',
                   side_effect=[(before, meta), (before, meta | {'extraction_method': 'other'})]):
            clean, result = extract(source, URL)
        self.assertEqual(clean, before)
        self.assertEqual(result['removed_terminal_community_buttons'], 0)
        self.assertEqual(result['unresolved_terminal_community_buttons'], 1)

    def test_real_builder_records_explicit_version_and_applies_cleaner(self):
        source = page('<p>Собственный итог статьи.</p>' + button())
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest.run_build(
            self, VERSION, host='texterra.ru', source=source,
            config_extra={'completeness_policy': 'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertNotIn('Открыть сообщество', raw[0])
        self.assertIn('Собственный итог статьи.', raw[0])
        self.assertEqual(selected[0]['clean_version'], VERSION)
        self.assertEqual(summary['clean_version'], VERSION)
        self.assertEqual(selected[0]['extraction_metadata']['removed_terminal_community_buttons'], 1)
