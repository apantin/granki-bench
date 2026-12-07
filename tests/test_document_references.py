"""Синтетические ссылки на документы: обёртки, контекст, кратность, сборщик."""
import unittest
from unittest.mock import patch

from bench.candidates.document_references import extract, recover, VERSION
from bench.candidates.aside_citations import extract as previous
from test_contextual_blocks import page
import test_cc_clean_version as build_tests

URL = 'https://journal.tinkoff.ru/example/'
LABEL = 'Документ об условиях примера'


def aside(label=LABEL, href='https://documents.example.org/rule/#part', wrapping=False):
    paragraph = '<p class="paragraph">' + label + '</p>'
    value = ('<a href="' + href + '">' + paragraph + '</a>' if wrapping else
             '<p class="paragraph"><a href="' + href + '">' + label + '</a></p>')
    return '<aside class="aside"><div class="aside__text">' + value + '</div></aside>'


def source(body):
    return page(body, journal=True)


class DocumentReferencesTest(unittest.TestCase):
    def test_wrapping_and_inline_external_reference_return_in_place(self):
        for wrapping in [False, True]:
            value = source('<p>Первое условие.</p>' + aside(wrapping=wrapping) + '<p>Второе условие.</p>')
            before, metadata = previous(value, URL)
            clean, meta = extract(value, URL)
            self.assertNotIn(LABEL, before.raw)
            self.assertIn(LABEL, clean.raw)
            self.assertLess(clean.raw.index('Первое условие'), clean.raw.index(LABEL))
            self.assertLess(clean.raw.index(LABEL), clean.raw.index('Второе условие'))
            self.assertEqual(meta['preserved_document_references'], 1)
            self.assertEqual(meta['unresolved_document_reference_recovery'], 0)
            self.assertEqual(meta['clean_version'], VERSION)
            for key in ['author', 'author_method', 'title', 'date', 'extraction_method']:
                self.assertEqual(meta.get(key), metadata.get(key))

    def test_document_types_on_publisher_host_are_kept_but_related_articles_are_not(self):
        for href in ['/files/document.pdf#page=2', '/files/document.DOCX?download=1',
                     '/files/table.xlsx', '/files/paper.odt']:
            with self.subTest(href=href):
                clean, meta = extract(source(aside(href=href, wrapping=True)), URL)
                self.assertIn(LABEL, clean.raw)
                self.assertEqual(meta['preserved_document_references'], 1)
        for href in ['/another-article/', 'https://journal.tinkoff.ru/another-article/',
                     'https://www.journal.tinkoff.ru/another-article/']:
            value = source(aside(href=href))
            self.assertEqual(extract(value, URL)[0], previous(value, URL)[0])

    def test_numeric_reference_is_not_duplicated_and_plain_quote_is_unchanged(self):
        value = source(aside('ст. 7 Закона № 123', wrapping=True)
                       + '<p>Автор приводит «реплику собеседника».</p>')
        clean, meta = extract(value, URL)
        self.assertEqual(clean, previous(value, URL)[0])
        self.assertEqual(clean.raw.count('ст. 7 Закона № 123'), 1)
        self.assertEqual(meta['preserved_document_references'], 0)

    def test_repetition_in_body_and_separate_asides_keeps_native_multiplicity(self):
        value = source('<p>' + LABEL + '</p>' + aside() + '<p>Между ссылками.</p>'
                       + aside(wrapping=True))
        clean, meta = extract(value, URL)
        self.assertEqual(clean.raw.count(LABEL), 3)
        self.assertEqual(meta['preserved_document_references'], 2)
        self.assertLess(clean.raw.index('Между ссылками'), clean.raw.rindex(LABEL))

    def test_numeric_and_named_references_in_one_aside_keep_source_order(self):
        numeric = '<p><a href="https://documents.example.org/law/">ст. 7 НК РФ</a></p>'
        named = '<a href="https://documents.example.org/report/"><p>' + LABEL + '</p></a>'
        for paragraphs in [numeric + named, named + numeric]:
            value = source('<aside class="aside"><div class="aside__text">' + paragraphs + '</div></aside>')
            clean, meta = extract(value, URL)
            self.assertEqual(clean.raw.count('ст. 7 НК РФ'), 1)
            self.assertEqual(meta['preserved_aside_citations'], 1)
            self.assertEqual(meta['preserved_document_references'], 1)
            self.assertEqual(clean.raw.index('ст. 7 НК РФ') < clean.raw.index(LABEL),
                             paragraphs.startswith(numeric))

    def test_quotation_markup_typography_and_code_are_preserved(self):
        value = source('<pre>example()</pre>' + aside('Статья "Пример" - описание', wrapping=True))
        clean, meta = extract(value, URL)
        self.assertIn('Статья "Пример" - описание', clean.raw)
        self.assertIn('Статья «Пример» — описание', clean.norm)
        self.assertEqual(clean.code_blocks, 1)
        self.assertEqual(meta['preserved_document_references'], 1)

    def test_promo_navigation_and_explicit_photo_credit_are_not_restored(self):
        for body in ['<nav>' + aside() + '</nav>', '<div class="promo">' + aside() + '</div>',
                     aside('Подпишитесь на наш проект'), aside('Купите доступ'),
                     aside('Фото: Анна Примерова')]:
            with self.subTest(body=body):
                value = source(body)
                clean, meta = extract(value, URL)
                self.assertEqual(clean, previous(value, URL)[0])
                self.assertEqual(meta['preserved_document_references'], 0)
                self.assertGreater(meta['document_reference_layout_notes'], 0)

    def test_speaker_attribution_is_not_detached_from_quoted_aside(self):
        value = source('<aside><blockquote><p><a href="https://documents.example.org/">'
                       + LABEL + '</a></p><cite>Анна Примерова</cite></blockquote></aside>')
        clean, meta = extract(value, URL)
        self.assertEqual(clean, previous(value, URL)[0])
        self.assertEqual(meta['preserved_document_references'], 0)
        self.assertGreater(meta['document_reference_layout_notes'], 0)

    def test_hidden_and_unsafe_inline_cannot_be_flattened(self):
        for body in [aside().replace('<aside ', '<aside hidden '),
                     aside('<span style="display:none">' + LABEL + '</span>'),
                     aside('<span onclick="handler()">' + LABEL + '</span>'),
                     aside('<code>' + LABEL + '</code>')]:
            value = source(body)
            clean, meta = extract(value, URL)
            self.assertEqual(clean, previous(value, URL)[0])
            self.assertEqual(meta['preserved_document_references'], 0)

    def test_invalid_non_http_or_credentialed_links_do_not_restore_content(self):
        for href in ['javascript:handler()', 'mailto:invalid',
                     'https://user:password@documents.example.org/file.pdf',
                     'https://[broken/file.pdf', 'https://documents.example.org:invalid/file.pdf']:
            value = source(aside(href=href))
            self.assertEqual(extract(value, URL)[0], previous(value, URL)[0])

    def test_multiple_document_links_in_a_paragraph_preserve_the_whole_citation(self):
        body = '<aside><p><a href="https://documents.example.org/a/">Первый документ</a>'
        body += ' и <a href="https://documents.example.org/b/">второй документ</a> — пояснение автора.</p></aside>'
        clean, meta = extract(source(body), URL)
        self.assertIn('Первый документ и второй документ — пояснение автора.', clean.raw)
        self.assertEqual(meta['preserved_document_references'], 1)

    def test_failed_guard_returns_exact_parent_and_builder_holds_candidate(self):
        value = source(aside(wrapping=True))
        with patch('bench.candidates.document_references.only_added_captions', return_value=False):
            clean, meta = extract(value, URL)
            self.assertEqual(clean, previous(value, URL)[0])
            self.assertEqual(meta['unresolved_document_reference_recovery'], 1)
            selected, summary, *_ = build_tests.CleanVersionBuildTest().run_build(
                VERSION, host='journal.tinkoff.ru', source=value)
        self.assertEqual(selected, [])
        self.assertEqual(summary['document_reference_recovery_unresolved'], 1)

    def test_fast_path_equals_full_and_unrelated_hosts_keep_prior_bytes(self):
        for body in [aside(wrapping=True), aside('ст. 7 НК РФ'), '<p>Без ссылок.</p>']:
            value = source(body)
            self.assertEqual(recover(value, URL, *previous(value, URL)), extract(value, URL))
        value = source(aside())
        self.assertEqual(extract(value, 'https://example.org/article/')[0], previous(value, 'https://example.org/article/')[0])
        with self.assertRaises(ValueError):
            recover(value, URL, previous(value, URL)[0], {'clean_version': 'future'})

    def test_real_builder_retains_wrapping_link_under_current_early_policy(self):
        selected, summary, raw, *_ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='journal.tinkoff.ru', source=source(aside(wrapping=True)),
            config_extra=dict(completeness_policy='explicit-source-cut-v1',
                              residual_role_policy='article-residual-roles-v6'))
        self.assertEqual(len(selected), 1)
        self.assertIn(LABEL, raw[0])
        self.assertEqual(selected[0]['extraction_metadata']['preserved_document_references'], 1)

    def test_inherited_recovery_failures_remain_effective(self):
        value = source(aside());clean, metadata = previous(value, URL)
        for flag, counter in [('unresolved_caption_credit_cleanup', 'caption_credit_cleanup_unresolved'),
                              ('unresolved_aside_citation_recovery', 'aside_citation_recovery_unresolved')]:
            with self.subTest(flag=flag):
                held, meta = recover(value, URL, clean, metadata | {flag: 1})
                self.assertEqual(held, clean)
                self.assertEqual(meta[flag], 1)
                with patch('bench.candidates.document_references.extract', return_value=(held, meta)):
                    selected, summary, *_ = build_tests.CleanVersionBuildTest().run_build(
                        VERSION, host='journal.tinkoff.ru', source=value)
                self.assertEqual(selected, [])
                self.assertEqual(summary[counter], 1)
