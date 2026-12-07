"""Служебные переходы отделяются от документов, цитат и собственного текста."""
import unittest
from unittest.mock import patch

from bench.candidates.publisher_promotions import extract, recover, VERSION
from bench.candidates.document_references import extract as previous
from test_contextual_blocks import page
import test_cc_clean_version as build_tests

URL = 'https://journal.tinkoff.ru/example/'
LABEL = 'Акции Примера в Тинькофф Инвестициях'
SENTENCE = ('Если хотите первыми узнавать, сработала ли инвестидея, '
            'подпишитесь на Т—Ж в «Телеграме»: '
            'как только это станет известно, мы сообщим.')


def broker(label=LABEL, href='https://www.tinkoff.ru/invest/stocks/EXAMPLE/', wrapping=True):
    value = '<p class="paragraph">' + label + '</p>'
    if wrapping:
        value = '<a href="' + href + '">' + value + '</a>'
    else:
        value = '<p class="paragraph"><a href="' + href + '">' + label + '</a></p>'
    return '<aside class="aside"><div class="aside__text">' + value + '</div></aside>'


def cta(style=True, channel='https://t.me/investnique'):
    label = ('подпишитесь на <span style="white-space:nowrap;">Т—Ж</span> в «Телеграме»'
             if style else 'подпишитесь на Т—Ж в «Телеграме»')
    return ('<div class="highlight highlight--with-heading"><h2>Без гарантий</h2>'
            '<p>Содержательное пояснение риска остаётся.</p><p class="paragraph">'
            'Если хотите первыми узнавать, сработала ли инвестидея, '
            '<a href="' + channel + '">' + label + '</a>: '
            'как только это станет известно, мы сообщим.</p>'
            '<p>Любим, ценим, Инвестредакция</p></div>')


def source(body):
    return page(body, journal=True)


class PublisherPromotionsTest(unittest.TestCase):
    def test_broker_card_removed_in_both_link_shapes_and_counter_reconciled(self):
        for wrapping in [True, False]:
            value = source('<p>До перехода.</p>' + broker(wrapping=wrapping) + '<p>После перехода.</p>')
            before, _ = previous(value, URL)
            clean, meta = extract(value, URL)
            self.assertIn(LABEL, before.raw)
            self.assertNotIn(LABEL, clean.raw)
            self.assertIn('До перехода.', clean.raw)
            self.assertIn('После перехода.', clean.raw)
            self.assertEqual(meta['removed_broker_navigation'], 1)
            self.assertEqual(meta['preserved_document_references'], 0)
            self.assertEqual(meta['unresolved_publisher_promotion_cleanup'], 0)

    def test_known_subscription_with_nowrap_removed_but_editorial_context_retained(self):
        for style in [False, True]:
            clean, meta = extract(source(cta(style=style)), URL)
            self.assertNotIn('подпишитесь на', clean.raw)
            self.assertIn('Содержательное пояснение риска остаётся.', clean.raw)
            self.assertIn('Инвестредакция', clean.raw)
            self.assertEqual(meta['removed_publisher_subscription_calls'], 1)

    def test_meaningful_references_and_native_order_remain(self):
        law = ('<aside><a href="https://documents.example.org/law/">'
               '<p>Закон об условиях примера</p></a><p>ст. 7 НК РФ</p></aside>')
        value = source('<p>Сначала.</p>' + law + broker() + '<p>Завершение.</p>')
        clean, meta = extract(value, URL)
        self.assertIn('Закон об условиях примера', clean.raw)
        self.assertIn('ст. 7 НК РФ', clean.raw)
        self.assertLess(clean.raw.index('Закон об условиях примера'), clean.raw.index('ст. 7 НК РФ'))
        self.assertEqual(meta['preserved_document_references'], 1)
        self.assertEqual(meta['preserved_aside_citations'], 1)

    def test_same_words_in_author_body_are_preserved(self):
        clean, meta = extract(source('<p>' + LABEL + '</p>' + broker()), URL)
        self.assertEqual(clean.raw.count(LABEL), 1)
        self.assertEqual(meta['removed_broker_navigation'], 1)
        body = source('<p><a href="https://www.tinkoff.ru/invest/stocks/EXAMPLE/">' + LABEL + '</a></p>')
        self.assertEqual(extract(body, URL)[0], previous(body, URL)[0])

    def test_reports_and_similar_prose_are_not_broker_cards(self):
        for body in [broker(href='https://documents.example.org/report.pdf'),
                     broker(href='https://www.tinkoff.ru/invest/stocks/EXAMPLE/research/'),
                     broker(href='https://tinkoff.ru.example.org/invest/stocks/EXAMPLE/'),
                     broker(label=LABEL + '. Автор объясняет собственный пример.'),
                     broker(label='Отчёт компании об инвестициях')]:
            value = source(body)
            self.assertEqual(extract(value, URL)[0], previous(value, URL)[0])

    def test_quote_and_its_attribution_are_never_detached(self):
        for body in ['<blockquote>' + cta() + '<cite>Анна Примерова</cite></blockquote>',
                     broker().replace('<p class="paragraph">', '<p class="paragraph"><q>').replace('</p>', '</q></p>'),
                     '<aside><blockquote><p>' + LABEL + '</p></blockquote><cite>Автор реплики</cite></aside>']:
            value = source(body)
            self.assertEqual(extract(value, URL)[0], previous(value, URL)[0])

    def test_subscription_requires_full_phrase_channel_and_publisher_block(self):
        for body in [cta(channel='https://t.me/example_channel'),
                     cta().replace('highlight highlight--with-heading', 'ordinary-explanation'),
                     cta().replace('мы сообщим.', 'мы сообщим. Далее собственный разбор автора.'),
                     cta().replace('<p class="paragraph">', '<p class="paragraph"><q>').replace('</p><p>Любим', '</q></p><p>Любим')]:
            value = source(body)
            self.assertEqual(extract(value, URL)[0], previous(value, URL)[0])

    def test_author_discussion_of_same_call_is_not_a_publisher_notice(self):
        for body in [cta().replace('Без гарантий', 'Разбираем неудачный призыв'),
                     cta().replace('Любим, ценим, Инвестредакция', 'Автор обсуждает пример')]:
            value = source(body)
            self.assertEqual(extract(value, URL)[0], previous(value, URL)[0])

    def test_hidden_or_unsafe_markup_is_not_silently_removed(self):
        for body in [cta().replace('white-space:nowrap;', 'white-space:nowrap;display:none'),
                     cta().replace('white-space:nowrap;', 'color:transparent'),
                     cta().replace('<p class="paragraph">', '<p class="paragraph" hidden>'),
                     cta().replace('<p class="paragraph">', '<p class="paragraph" onclick="handler()">')]:
            value = source(body)
            self.assertEqual(extract(value, URL)[0], previous(value, URL)[0])

    def test_failed_guard_returns_exact_parent_and_builder_holds(self):
        value = source(broker())
        with patch('bench.candidates.publisher_promotions.only_removed', return_value=False):
            clean, meta = extract(value, URL)
            self.assertEqual(clean, previous(value, URL)[0])
            self.assertEqual(meta['unresolved_publisher_promotion_cleanup'], 1)
            selected, summary, *_ = build_tests.CleanVersionBuildTest().run_build(VERSION, host='journal.tinkoff.ru', source=value)
        self.assertEqual(selected, [])
        self.assertEqual(summary['publisher_promotion_cleanup_unresolved'], 1)

    def test_code_typography_metadata_and_fast_path(self):
        value = source('<pre>example()</pre><p>Своя «цитата» — с пояснением.</p>' + broker() + cta())
        before, metadata = previous(value, URL)
        clean, meta = extract(value, URL)
        self.assertEqual(recover(value, URL, before, metadata), (clean, meta))
        self.assertEqual(clean.code_blocks, before.code_blocks)
        self.assertIn('Своя «цитата» — с пояснением.', clean.norm)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(meta.get(key), metadata.get(key))
        self.assertEqual(meta['clean_version'], VERSION)
        with self.assertRaises(ValueError):
            recover(value, URL, before, {'clean_version': 'future'})

    def test_inherited_recovery_holds_and_other_hosts_keep_parent_bytes(self):
        value = source(broker());before, metadata = previous(value, URL)
        for flag in ['unresolved_article_caption_recovery', 'unresolved_quotation_caption_recovery',
                     'unresolved_caption_credit_cleanup', 'unresolved_aside_citation_recovery',
                     'unresolved_document_reference_recovery']:
            clean, meta = recover(value, URL, before, metadata | {flag: 1})
            self.assertEqual(clean, before)
            self.assertEqual(meta[flag], 1)
        self.assertEqual(extract(value, 'https://example.org/article/')[0], previous(value, 'https://example.org/article/')[0])

    def test_real_builder_keeps_editorial_article_and_law(self):
        value = source(cta() + broker() + '<aside><a href="https://documents.example.org/law/"><p>Текст закона</p></a></aside>')
        selected, _, raw, *_ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='journal.tinkoff.ru', source=value,
            config_extra=dict(completeness_policy='explicit-source-cut-v1', residual_role_policy='article-residual-roles-v6'))
        self.assertEqual(len(selected), 1)
        self.assertIn('Текст закона', raw[0])
        self.assertIn('Инвестредакция', raw[0])
        self.assertNotIn(LABEL, raw[0])
