"""Служебная кнопка удаляется только вместе с доказанным хвостом UI."""
from dataclasses import replace
import unittest

from bench.candidates import terminal_feedback as candidate, caption_entities as parent

URL = 'https://journal.tinkoff.ru/article/example'
DESCRIPTION = 'Есть вопрос по работе сайта? Напишите редакции.'
LABEL = 'Отправить сообщение'


def panel():
    return ('<div class="panel feedback_button" style="background: #eee">'
            '<div class="panel__inner"><p class="paragraph"><strong>Есть вопрос '
            'по работе сайта?</strong> Напишите редакции.</p>'
            '<div class="panel__button-wrapper"><a class="button button--smooth" '
            'href="https://example.org/contact">' + LABEL + '</a></div></div></div>')


def page(body):
    return ('<html><head><meta name="author" content="Автор Примеров"></head><body>'
            '<article><h1>Как мы проверяли показания датчиков</h1>'
            '<div class="article-content"><p>Мы измерили температуру и влажность '
            'в четырёх комнатах. Результат зависит от времени и места измерения.</p>'
            '<pre>print(7)</pre><p>Средняя температура составила 21 градус. '
            'Перед повтором стоит проверить точность прибора.</p>' + body
            + '</div></article></body></html>')


class TerminalFeedbackTest(unittest.TestCase):
    def unchanged(self, source, url=URL):
        before, metadata = parent.extract(source, url)
        after, fresh = candidate.extract(source, url)
        self.assertEqual(after, before)
        self.assertEqual(fresh['removed_terminal_feedback_panels'], 0)
        return before, metadata, fresh

    def test_only_ui_suffix_removed_other_bytes_code_metadata_and_old_version_stay(self):
        source = page('<p class="paragraph-editorial">Методика опубликована автором.</p>' + panel())
        before, metadata = parent.extract(source, URL)
        after, fresh = candidate.extract(source, URL)
        self.assertIn(DESCRIPTION, ' '.join(before.raw.split()))
        self.assertNotIn(LABEL, after.raw)
        self.assertNotIn(DESCRIPTION, ' '.join(after.raw.split()))
        self.assertTrue(before.raw.startswith(after.raw))
        self.assertTrue(before.norm.startswith(after.norm))
        self.assertIn('Методика опубликована автором.', after.raw)
        self.assertEqual(after.code_blocks, before.code_blocks)
        self.assertEqual(fresh['removed_terminal_feedback_panels'], 1)
        self.assertEqual(fresh['unresolved_terminal_feedback'], 0)
        self.assertEqual({k:v for k,v in fresh.items() if k in metadata and k != 'clean_version'},
                         {k:v for k,v in metadata.items() if k != 'clean_version'})
        self.assertEqual(candidate.recover(source, URL, before, metadata), (after, fresh))
        self.assertEqual(parent.extract(source, URL), (before, metadata))

    def test_editorial_predecessor_and_fixed_button_words_not_required(self):
        for body in [panel(), panel().replace(LABEL, 'Связаться с поддержкой')]:
            _, metadata = candidate.extract(page(body), URL)
            self.assertEqual(metadata['removed_terminal_feedback_panels'], 1)

    def test_quotes_code_hidden_nested_and_nonterminal_panels_are_preserved(self):
        for body in ['<blockquote>' + panel() + '</blockquote>',
                     '<pre>' + panel() + '</pre>', '<div>' + panel() + '</div>',
                     panel() + '<p>Продолжение авторской статьи.</p>',
                     panel().replace('panel feedback_button', 'author-feedback'),
                     panel().replace('<div class="panel ', '<div hidden class="panel '),
                     panel().replace('<p class="paragraph">', '<p aria-hidden="true">')]:
            with self.subTest(body=body):
                self.unchanged(page(body))

    def test_ordinary_calls_to_action_and_same_words_outside_publisher_preserved(self):
        self.unchanged(page('<p>' + DESCRIPTION + ' ' + LABEL + '</p>'))
        self.unchanged(page(panel()), 'https://example.org/article/example')

    def test_primary_scope_inside_quoted_or_code_context_preserved(self):
        for tag in ['blockquote', 'q', 'cite', 'pre', 'code']:
            source = page(panel()).replace('<article>', '<' + tag + '><article>')
            source = source.replace('</article>', '</article></' + tag + '>')
            with self.subTest(tag=tag):
                self.unchanged(source)

    def test_extra_content_figures_unsafe_markup_and_extra_links_preserved(self):
        for change in ['<img alt="Описание прибора">', '<p>Пояснение автора.</p>',
                       '<a href="/other">Другой источник</a>', '<cite>Подпись эксперта</cite>',
                       '<span>Дополнительный текст.</span>']:
            self.unchanged(page(panel().replace('</div></div></div>', change + '</div></div></div>')))
        self.unchanged(page(panel().replace('<strong>', '<strong onclick="run()">')))
        self.unchanged(page(panel().replace('https://example.org/contact', 'javascript:run()')))

    def test_mismatching_raw_or_norm_suffix_sets_hold_without_any_removal(self):
        source = page(panel());before, metadata = parent.extract(source, URL)
        for field in ['raw', 'norm']:
            altered = replace(before, **{field: getattr(before, field) + '\nАвторское продолжение.'})
            after, fresh = candidate.recover(source, URL, altered, metadata)
            self.assertEqual(after, altered)
            self.assertEqual(fresh['unresolved_terminal_feedback'], 1)
            self.assertEqual(fresh['removed_terminal_feedback_panels'], 0)

    def test_each_inherited_hold_is_preserved_and_prevents_repair(self):
        source = page(panel());before, metadata = parent.extract(source, URL)
        for flag in parent.RECOVERY_FLAGS:
            after, fresh = candidate.recover(source, URL, before, metadata | {flag: 1})
            self.assertEqual(after, before)
            self.assertEqual(fresh[flag], 1)
            self.assertEqual(fresh['removed_terminal_feedback_panels'], 0)

    def test_requires_exact_parent_version(self):
        source = page(panel());before, metadata = parent.extract(source, URL)
        with self.assertRaises(ValueError):
            candidate.recover(source, URL, before, metadata | dict(clean_version=candidate.VERSION))
