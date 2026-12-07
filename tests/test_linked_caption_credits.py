"""Источник графика отделяется без удаления описания, цитаты или иной прозы."""
import unittest
from unittest.mock import patch

from bench.candidates.linked_caption_credits import extract, recover, VERSION
from bench.candidates.publisher_promotions import extract as previous
from test_contextual_blocks import page
import test_cc_clean_version as build_tests

URL = 'https://journal.tinkoff.ru/example/'


def figure(label='Chartsource', href='https://www.chartsource.example/chart', prefix='Выручка за год.', tail='', attributes=''):
    return ('<figure><img src="chart.png"><figcaption ' + attributes + '>'
            + prefix + ' Источник: <a href="' + href + '">' + label + '</a>'
            + tail + '</figcaption></figure>')


class LinkedCaptionCreditTest(unittest.TestCase):
    def test_description_and_other_content_remain_in_order(self):
        source = page('<p>До графика.</p>' + figure() + '<p>После графика.</p>')
        old = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertIn('Выручка за год.', clean.raw)
        self.assertNotIn('Источник: Chartsource', clean.raw)
        self.assertLess(clean.raw.index('До графика.'), clean.raw.index('Выручка за год.'))
        self.assertLess(clean.raw.index('Выручка за год.'), clean.raw.index('После графика.'))
        self.assertEqual(meta['separated_linked_caption_credits'], 1)
        self.assertEqual(meta['unresolved_linked_caption_credit_cleanup'], 0)
        self.assertEqual(meta['clean_version'], VERSION)
        self.assertEqual(previous(source, URL), old)
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(meta.get(key), old[1].get(key))

    def test_mismatched_or_non_external_links_are_retained(self):
        for href in ['https://other.example/chart', '/chart', 'https://chartsource@other.example/chart',
                     'javascript:chartsource', 'https://chartsource.example:wrong/chart']:
            with self.subTest(href=href):
                source = page(figure(href=href))
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_description_link_cannot_impersonate_the_source_link(self):
        for ending in ['Chartsource', '<a href="https://other.example">Chartsource</a>']:
            body = ('<figure><img src="chart.png"><figcaption>Сравнили '
                    '<a href="https://chartsource.example">Chartsource</a>. Источник: '
                    + ending + '</figcaption></figure>')
            source = page(body)
            self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_arbitrary_text_after_source_is_not_a_credit(self):
        for settings in [dict(prefix='Источник энергии'), dict(tail=' объясняет рост.'),
                         dict(label='Изменение температуры'), dict(prefix='Описание без точки'),
                         dict(prefix='')]:
            with self.subTest(settings=settings):
                source = page(figure(**settings))
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_ordinary_prose_and_caption_without_image_are_retained(self):
        for body in ['<p>Выручка за год. Источник: <a href="https://chartsource.example">Chartsource</a></p>',
                     figure().replace('<img src="chart.png">', '')]:
            source = page(body)
            self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_quotation_with_image_and_speaker_attribution_is_retained(self):
        for body in ['<blockquote>' + figure() + '</blockquote>',
                     figure().replace('<img', '<blockquote>Реплика.</blockquote><img'),
                     figure().replace('Источник:', '<q>Источник:</q>'),
                     figure(attributes='itemprop="author"')]:
            with self.subTest(body=body):
                source = page(body)
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_unknown_or_hidden_markup_is_not_edited(self):
        for attrs in ['style="color:red"', 'hidden', 'aria-hidden="true"']:
            source = page(figure(attributes=attrs))
            self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_repeated_descriptions_are_not_silently_removed(self):
        source = page(figure() + '<p>Между графиками.</p>' + figure())
        clean, meta = extract(source, URL)
        self.assertEqual(clean.raw.count('Выручка за год.'), previous(source, URL)[0].raw.count('Выручка за год.'))
        self.assertNotIn('Источник: Chartsource', clean.raw)
        self.assertEqual(meta['separated_linked_caption_credits'], 2)

    def test_typography_and_inline_markup_keep_description(self):
        source = page(figure(prefix='<em>Выручка "Примера"</em> - итоги.'))
        clean, _ = extract(source, URL)
        self.assertIn('Выручка "Примера" - итоги.', clean.raw)
        self.assertIn('Выручка «Примера» — итоги.', clean.norm)

    def test_inverse_guard_failure_returns_exact_parent(self):
        source = page(figure());before, meta = previous(source, URL)
        with patch('bench.candidates.linked_caption_credits.only_removed', return_value=False):
            clean, fresh = recover(source, URL, before, meta)
        self.assertEqual(clean, before)
        self.assertEqual(fresh['unresolved_linked_caption_credit_cleanup'], 1)
        self.assertEqual(fresh['separated_linked_caption_credits'], 0)

    def test_existing_unresolved_material_is_not_overridden(self):
        source = page(figure());before, meta = previous(source, URL)
        clean, fresh = recover(source, URL, before, meta | {'unresolved_document_reference_recovery': 1})
        self.assertEqual(clean, before)
        self.assertEqual(fresh['unresolved_document_reference_recovery'], 1)
        self.assertEqual(fresh['separated_linked_caption_credits'], 0)

    def test_cached_path_matches_full_and_rejects_other_versions(self):
        for source in [page(figure()), page('<p>Обычная проза.</p>')]:
            self.assertEqual(extract(source, URL), recover(source, URL, *previous(source, URL)))
        with self.assertRaises(ValueError):
            recover(page(''), URL, previous(page(''), URL)[0], {'clean_version': 'future'})

    def test_builder_uses_v53_and_keeps_inherited_flags(self):
        selected, summary, raw, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='journal.tinkoff.ru', source=page(figure()),
            config_extra=dict(completeness_policy='explicit-source-cut-v1', residual_role_policy='article-residual-roles-v6'))
        self.assertEqual(len(selected), 1)
        self.assertIn('Выручка за год.', raw[0])
        self.assertNotIn('Источник: Chartsource', raw[0])
        self.assertEqual(summary['residual_role_policy'], 'article-residual-roles-v6')
        source = page(figure());clean, meta = extract(source, URL)
        for flag, counter in [('unresolved_linked_caption_credit_cleanup','linked_caption_credit_cleanup_unresolved'),
                              ('unresolved_publisher_promotion_cleanup','publisher_promotion_cleanup_unresolved'),
                              ('unresolved_document_reference_recovery','document_reference_recovery_unresolved')]:
            with self.subTest(flag=flag), patch('bench.candidates.linked_caption_credits.extract',return_value=(clean,meta | {flag:1})):
                selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(VERSION,source=source)
                self.assertEqual(selected, [])
                self.assertEqual(summary[counter], 1)
