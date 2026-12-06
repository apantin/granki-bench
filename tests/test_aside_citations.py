"""Синтетика: нормативное пояснение, порядок, соседний UI и сборщик."""
import unittest
from unittest.mock import patch

from bench.candidates.aside_citations import extract, recover, VERSION
from bench.candidates.caption_credits import extract as previous
from test_contextual_blocks import page
import test_cc_clean_version as build_tests

URL = 'https://journal.tinkoff.ru/example/'
LABEL = 'ст. 7 Закона № 123 от 01.02.2003'


def aside(label=LABEL, extra='', attributes=''):
    return ('<aside class="aside" ' + attributes + '><div class="aside__text">'
            '<p class="paragraph"><a href="https://example.org/law/">' + label + '</a></p>'
            + extra + '</div></aside>')


def source(body):
    return page(body, journal=True)


class AsideCitationsTest(unittest.TestCase):
    def test_reference_restored_at_native_position_and_parent_unchanged(self):
        value = source('<div class="with-aside"><p>Условие подачи заявления.</p>'
                       + aside() + '</div><p>Следующее условие.</p>')
        before, metadata = previous(value, URL)
        clean, meta = extract(value, URL)
        self.assertNotIn(LABEL, before.raw)
        self.assertIn(LABEL, clean.raw)
        self.assertLess(clean.raw.index('Условие подачи'), clean.raw.index(LABEL))
        self.assertLess(clean.raw.index(LABEL), clean.raw.index('Следующее условие'))
        self.assertEqual(meta['preserved_aside_citations'], 1)
        self.assertEqual(meta['unresolved_aside_citation_recovery'], 0)
        self.assertEqual(meta['clean_version'], VERSION)
        self.assertEqual(previous(value, URL), (before, metadata))
        for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
            self.assertEqual(meta.get(key), metadata.get(key))

    def test_reference_spellings_and_inline_quotation_are_preserved(self):
        for label in ['ст. 8 НК РФ', 'статья 9 ГК РФ', 'п. 2 договора', 'ч. 3 правила',
                      'По ТК РФ «срок» - часть условия', LABEL]:
            with self.subTest(label=label):
                clean, meta = extract(source(aside('<em>' + label + '</em>')), URL)
                self.assertIn(label, clean.raw)
                self.assertEqual(meta['preserved_aside_citations'], 1)
                self.assertEqual(meta['unresolved_aside_citation_recovery'], 0)

    def test_plain_already_preserved_aside_and_body_reference_are_not_duplicated(self):
        value = source('<p>' + LABEL + '</p><aside class="aside"><div class="aside__text">'
                       '<p>' + LABEL + '</p></div></aside>')
        before = previous(value, URL)[0]
        clean, meta = extract(value, URL)
        self.assertEqual(clean, before)
        self.assertEqual(clean.raw.count(LABEL), 2)
        self.assertEqual(meta['preserved_aside_citations'], 0)

    def test_repeated_references_keep_multiplicity_and_order(self):
        value = source('<p>' + LABEL + '</p>' + aside() + '<p>Между ссылками.</p>'
                       + aside('ст. 8 НК РФ', '<p>' + LABEL + '</p>'))
        clean, meta = extract(value, URL)
        self.assertEqual(clean.raw.count(LABEL), 3)
        self.assertLess(clean.raw.index('Между ссылками'), clean.raw.index('ст. 8 НК РФ'))
        self.assertGreater(clean.raw.rindex(LABEL), clean.raw.index('ст. 8 НК РФ'))
        self.assertEqual(meta['preserved_aside_citations'], 3)
        self.assertEqual(meta['unresolved_aside_citation_recovery'], 0)

    def test_neighboring_promos_navigation_and_nonmatching_text_stay_removed(self):
        value = source(aside(extra='<p><a href="/subscribe/">Подпишитесь на рассылку</a></p>'
                                   '<p>ЧИТАЙТЕ ТАКЖЕ: другой материал</p>')
                       + '<aside><p>Самостоятельный другой блок</p><form><input></form></aside>')
        clean, meta = extract(value, URL)
        self.assertIn(LABEL, clean.raw)
        for label in ['Подпишитесь', 'ЧИТАЙТЕ ТАКЖЕ', 'Самостоятельный другой блок']:
            self.assertNotIn(label, clean.raw)
        self.assertEqual(meta['preserved_aside_citations'], 1)

    def test_explicit_service_context_is_not_rescued_by_legal_words(self):
        for body in ['<nav>' + aside() + '</nav>',
                     '<div class="promo">' + aside() + '</div>',
                     '<div class="subscription">' + aside() + '</div>',
                     '<div role="navigation">' + aside() + '</div>',
                     aside(attributes='data-component-name="levels" '
                           'data-component-data=\'{"levels":[{"type":"1-slot","flows":'
                           '[{"type":"cards","items":[{"type":"promo-banner"}]}]}]}\''),
                     aside('Подпишитесь и читайте ст. 7 Закона'),
                     aside('Читайте также: ст. 8 НК РФ')]:
            with self.subTest(body=body):
                value = source(body)
                clean, meta = extract(value, URL)
                self.assertEqual(clean, previous(value, URL)[0])
                self.assertEqual(meta['preserved_aside_citations'], 0)
                self.assertGreater(meta['aside_citation_layout_notes'], 0)

    def test_hidden_styled_unsafe_or_complex_reference_is_not_flattened(self):
        for body in [aside(attributes='hidden'), aside(attributes='aria-hidden="true"'),
                     aside(attributes='style="display:none"'), aside('<span onclick="handler()">' + LABEL + '</span>'),
                     aside('<code>' + LABEL + '</code>'), aside('<img alt="' + LABEL + '">' + LABEL)]:
            with self.subTest(body=body):
                value = source(body)
                clean, meta = extract(value, URL)
                self.assertEqual(clean, previous(value, URL)[0])
                self.assertEqual(meta['preserved_aside_citations'], 0)
                self.assertGreater(meta['aside_citation_layout_notes'], 0)

    def test_sidebar_aria_role_does_not_make_reference_an_ad(self):
        clean, meta = extract(source(aside(attributes='role="complementary"')), URL)
        self.assertIn(LABEL, clean.raw)
        self.assertEqual(meta['preserved_aside_citations'], 1)

    def test_ordinary_quotations_captions_code_and_non_target_hosts_unchanged(self):
        body = '<p>Автор приводит «слова собеседника».</p><pre>example()</pre>'
        value = source(body + '<figcaption>Схема. Фото: Анна Примерова</figcaption>')
        self.assertEqual(extract(value, URL)[0], previous(value, URL)[0])
        for url in ['https://example.org/example/', 'https://habr.com/example/']:
            value = source(body + aside())
            self.assertEqual(extract(value, url)[0], previous(value, url)[0])
        self.assertEqual(extract(value, URL)[0].code_blocks, 1)

    def test_inverse_guard_failure_preserves_parent_and_stops_builder(self):
        value = source(aside())
        with patch('bench.candidates.aside_citations.only_added_captions', return_value=False):
            clean, meta = extract(value, URL)
            self.assertEqual(clean, previous(value, URL)[0])
            self.assertEqual(meta['unresolved_aside_citation_recovery'], 1)
            selected, summary, *_ = build_tests.CleanVersionBuildTest().run_build(
                VERSION, host='journal.tinkoff.ru', source=value)
        self.assertEqual(selected, [])
        self.assertEqual(summary['aside_citation_recovery_unresolved'], 1)

    def test_cached_path_matches_full_and_inherited_failures_remain(self):
        for body in [aside(), '<p>Без ссылок.</p>', aside() + '<figcaption>Схема устройства</figcaption>']:
            value = source(body)
            self.assertEqual(recover(value, URL, *previous(value, URL)), extract(value, URL))
        value = source(aside())
        before, metadata = previous(value, URL)
        for flag in ['unresolved_article_caption_recovery', 'unresolved_quotation_caption_recovery',
                     'unresolved_caption_credit_cleanup']:
            clean, meta = recover(value, URL, before, metadata | {flag: 1})
            self.assertEqual(clean, before)
            self.assertEqual(meta[flag], 1)
        with self.assertRaises(ValueError):
            recover(value, URL, before, {'clean_version': 'future'})

    def test_real_builder_retains_reference_under_current_early_policy(self):
        selected, summary, raw, *_ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='journal.tinkoff.ru', source=source(aside()),
            config_extra=dict(completeness_policy='explicit-source-cut-v1',
                              residual_role_policy='article-residual-roles-v6'))
        self.assertEqual(len(selected), 1)
        self.assertIn(LABEL, raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['preserved_aside_citations'], 1)
        self.assertEqual(summary['residual_role_policy'], 'article-residual-roles-v6')

    def test_builder_inherited_stops_apply_to_v50(self):
        value = source(aside())
        clean, metadata = extract(value, URL)
        for flag, counter in [
            ('unresolved_struck_spans', 'unresolved_struck_documents'),
            ('unresolved_terminal_article_credits', 'article_credit_recovery_unresolved'),
            ('unresolved_quotation_caption_recovery', 'quotation_caption_recovery_unresolved'),
            ('unresolved_article_caption_recovery', 'article_caption_recovery_unresolved'),
            ('unresolved_caption_credit_cleanup', 'caption_credit_cleanup_unresolved')]:
            with self.subTest(flag=flag), patch('bench.candidates.aside_citations.extract',
                                              return_value=(clean, metadata | {flag: 1})):
                selected, summary, *_ = build_tests.CleanVersionBuildTest().run_build(
                    VERSION, host='journal.tinkoff.ru', source=value)
            self.assertEqual(selected, [])
            self.assertEqual(summary[counter], 1)
