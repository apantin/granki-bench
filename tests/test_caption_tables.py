"""Синтетические проверки сохранности, границ макета и ранних ролей."""
import unittest
from unittest.mock import patch

from lxml import html

from bench.candidates.caption_tables import extract, recover, caption_grid, primary_scope, VERSION
from bench.candidates.figure_caption_normalization import extract as previous
from bench.cleaning import CleanText
from bench.residual_roles_v7 import review as roles7
from bench.residual_roles_v8 import review as roles8, POLICY
from test_struck_text import page, URL
import test_cc_clean_version as build_tests


def grid(labels=('Первый результат', 'Второй результат')):
    cells = ''.join('<td style="width: 320px;"><figure>'
                    '<div class="media-container__wrap" style="max-width: 320px">'
                    '<picture class="media-container__ratiobox" style="padding-top: 120.5%">'
                    '<source srcset="example.webp"><img src="example.png"></picture></div>'
                    '<figcaption>' + value + '</figcaption></figure></td>' for value in labels)
    return ('<div class="media-container--for-table"><table class="desktop-table" '
            'style="width: 650px!important;"><tbody><tr>' + cells + '</tr></tbody></table></div>')


def illustrated(labels=('Первый результат', 'Второй результат')):
    return page('<p>До иллюстраций.</p>' + grid(labels) + '<p>После иллюстраций.</p><pre>x = 1;</pre>')


class CaptionTablesTest(unittest.TestCase):
    def test_exact_caption_addition_context_order_code_and_parent_unchanged(self):
        source = illustrated()
        old, before = previous(source, URL)
        self.assertNotIn('Первый результат', old.raw)
        clean, meta = extract(source, URL)
        self.assertEqual(meta['clean_version'], VERSION)
        self.assertEqual(meta['restored_caption_table_captions'], 2)
        self.assertEqual(meta['unresolved_caption_table_recovery'], 0)
        self.assertEqual(clean.code_blocks, old.code_blocks)
        self.assertEqual(clean.raw.replace('Первый результат\n\nВторой результат\n\n', ''), old.raw)
        self.assertEqual(clean.norm.replace('Первый результат\n\nВторой результат\n\n', ''), old.norm)
        self.assertLess(clean.raw.index('До иллюстраций'), clean.raw.index('Первый результат'))
        self.assertLess(clean.raw.index('Второй результат'), clean.raw.index('После иллюстраций'))
        for key in ('author', 'author_method', 'title', 'date', 'extraction_method'):
            self.assertEqual(meta.get(key), before.get(key))
        self.assertEqual(previous(source, URL), (old, before))

    def test_inline_soft_hyphen_and_ordinary_quotation_preserved(self):
        clean, meta = extract(illustrated(('Схе\u00adма <strong>нового</strong> устройства',
                                         '«Результат измерения»')), URL)
        self.assertEqual(meta['restored_caption_table_captions'], 2)
        self.assertIn('Схе\u00adма нового устройства', clean.raw)
        self.assertIn('Схема нового устройства', clean.norm)
        self.assertIn('«Результат измерения»', clean.raw)

    def test_no_width_and_direct_rows_supported_without_mutating_recognizer(self):
        source = illustrated().replace(' style="width: 650px!important;"', '')
        source = source.replace('<tbody>', '').replace('</tbody>', '')
        tree = html.fromstring(source)
        main, _ = primary_scope(tree, URL)
        table, = main.xpath('.//table')
        before = html.tostring(tree)
        self.assertEqual(len(caption_grid(table, main)), 2)
        self.assertEqual(html.tostring(tree), before)
        self.assertEqual(extract(source, URL)[1]['restored_caption_table_captions'], 2)

    def test_multiple_grids_restore_in_dom_order(self):
        source = page(grid(('Один', 'Два')) + '<p>Между рисунками.</p>' + grid(('Три', 'Четыре')))
        clean, meta = extract(source, URL)
        self.assertEqual(meta['restored_caption_table_captions'], 4)
        positions = [clean.raw.index(v) for v in ['Один', 'Два', 'Между рисунками', 'Три', 'Четыре']]
        self.assertEqual(positions, sorted(positions))

    def test_unknown_css_hidden_event_attribution_and_spans_fail_closed(self):
        for old, new in [
            ('width: 650px!important;', 'width: 650px; display:none;'),
            ('max-width: 320px', 'height: 320px'),
            ('padding-top: 120.5%', 'padding-top: 120.5%; opacity:0'),
            ('<figcaption>', '<figcaption hidden>'),
            ('<table ', '<table aria-hidden="true" '),
            ('<img ', '<img onclick="handler()" '),
            ('<figure>', '<figure itemprop="author">'),
            ('<td ', '<td colspan="2" '),
            ('<figcaption>', '<figcaption cite="https://example.test/source">'),
            ('<figcaption>', '<figcaption style="color:red">'),
        ]:
            with self.subTest(new=new):
                source = illustrated().replace(old, new)
                before, metadata = previous(source, URL)
                clean, meta = extract(source, URL)
                self.assertEqual(clean, before)
                self.assertEqual(meta['restored_caption_table_captions'], 0)
                for key in metadata:
                    if key.startswith('unresolved_'):
                        self.assertEqual(meta[key], metadata[key])

    def test_real_table_extra_text_nested_image_and_unknown_layout_untouched(self):
        variants = [
            illustrated().replace('<tr>', '<tr><td>Справочные данные</td>'),
            illustrated().replace('<figure>', '<figure><img src="second.png">'),
            illustrated().replace('<figure>', '<figure>Пояснение вне подписи'),
            illustrated().replace('class="desktop-table"', 'class="another-layout"'),
            illustrated().replace('<figcaption>', '<figcaption><div>Блок</div>'),
            page('<table><tr><td>' + grid() + '</td></tr></table>'),
            page('<table><tr><th>Название</th><th>Значение</th></tr>'
                 '<tr><td>Результат</td><td>42</td></tr></table>'),
        ]
        for source in variants:
            with self.subTest(source=source):
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])
                self.assertEqual(extract(source, URL)[1]['restored_caption_table_captions'], 0)

    def test_quote_container_navigation_and_outside_primary_scope_not_promoted(self):
        for source in [page('<blockquote>' + grid() + '</blockquote>'),
                       page('<nav>' + grid() + '</nav>'),
                       page('<p>Обычная статья.</p>') + grid()]:
            with self.subTest(source=source):
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])
                self.assertEqual(extract(source, URL)[1]['restored_caption_table_captions'], 0)
                result = roles8(source, URL, extracted_raw='Первый результат\nВторой результат')
                self.assertFalse(any(f.get('previous_role') == 'image-caption-residue'
                                     for f in result['findings']))

    def test_explicit_mixed_and_named_photo_credits_are_never_reclassified(self):
        for label in ['Фото: Анна Примерова', 'Источник: Example',
                      'Вид устройства — Фото: Анна Примерова',
                      'Вид устройства. Фото Анна Примерова', '© Анна Примерова']:
            with self.subTest(label=label):
                source = illustrated((label, 'Второй результат'))
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])
                result = roles8(source, URL, extracted_raw=label + '\nВторой результат')
                self.assertTrue(any(f['role'] == 'image-caption-residue' for f in result['findings']))
                self.assertFalse(any(f.get('previous_role') == 'image-caption-residue'
                                     for f in result['findings']))

    def test_parent_table_and_other_holds_not_discharged_by_internal_dom(self):
        source = illustrated()
        old, metadata = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertEqual(meta['restored_caption_table_captions'], 2)
        for key in metadata:
            if key.startswith('unresolved_'):
                self.assertEqual(meta[key], metadata[key])
        # Неожиданное новое удержание или исчезновение прежнего не обходится.
        for extra in [{'unresolved_other': 1}, {'unresolved_console_results': 1}]:
            with self.subTest(extra=extra), patch('bench.candidates.caption_tables.previous',
                                                 return_value=(clean, metadata | extra)):
                actual, result = recover(source, URL, old, metadata)
                self.assertEqual(actual, old)
                self.assertEqual(result['unresolved_caption_table_recovery'], 2)

    def test_failed_inverse_changed_author_and_code_roll_back_atomically(self):
        source = illustrated()
        old, metadata = previous(source, URL)
        good, _ = extract(source, URL)
        for clean, extra in [(CleanText(good.raw + 'Лишнее', good.norm), {}),
                             (CleanText(good.raw, good.norm, good.code_blocks + 1), {}),
                             (good, {'author': 'Другой Автор'})]:
            with self.subTest(extra=extra), patch('bench.candidates.caption_tables.previous',
                                                 return_value=(clean, metadata | extra)):
                actual, meta = recover(source, URL, old, metadata)
                self.assertEqual(actual, old)
                self.assertEqual(meta['unresolved_caption_table_recovery'], 2)

    def test_wrong_parent_unbound_main_and_partial_existing_caption(self):
        source = illustrated()
        old, metadata = previous(source, URL)
        with self.assertRaises(ValueError):
            recover(source, URL, old, metadata | {'clean_version': 'different'})
        self.assertEqual(recover(source, URL, old, metadata | {'extraction_method': 'different'})[0], old)
        source = illustrated().replace('<p>До иллюстраций.</p>', '<p>Первый результат</p>')
        old, _ = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertEqual(clean, old)
        self.assertEqual(meta['unresolved_caption_table_recovery'], 2)

    def test_roles8_reclassifies_only_valid_caption_and_keeps_v7_exact(self):
        source = illustrated()
        clean, _ = extract(source, URL)
        before = roles7(source, URL, extracted_raw=clean.raw)
        after = roles8(source, URL, extracted_raw=clean.raw)
        self.assertEqual(before['status'], 'explicit-residue')
        self.assertEqual(after['status'], 'no-explicit-residue')
        self.assertEqual(after['policy'], POLICY)
        self.assertFalse(after['admitted'])
        changed = [f for f in after['findings'] if f.get('previous_role') == 'image-caption-residue']
        self.assertEqual(len(changed), 2)
        self.assertTrue(all(f['role'] == 'caption-content' and f['decision'] == 'informational' for f in changed))
        self.assertEqual(roles7(source, URL, extracted_raw=clean.raw), before)

    def test_other_roles_and_invalid_xpath_stay_blocking(self):
        for xpath in ['//*[', '/not-found', '//figcaption', 'count(//figcaption)']:
            previous_result = dict(policy='old', status='explicit-residue', admitted=False, findings=[
                dict(role='image-caption-residue', decision='reject', source_xpath=xpath),
                dict(role='primary-byline-conflict', decision='hold')])
            with self.subTest(xpath=xpath), patch('bench.residual_roles_v8.previous', return_value=previous_result):
                result = roles8(illustrated(), URL, extracted_raw='Первый результат')
                self.assertEqual(result['findings'], previous_result['findings'])
                self.assertEqual(result['status'], 'explicit-residue')
        self.assertEqual(roles8('', URL, extracted_raw='')['status'], 'not-applicable')

    def test_real_builder_routes_v57_and_v8_and_keeps_prior_table_diagnostics(self):
        # Сборщик сохраняет диагностику в кандидате, приёмка качества отдельно.
        selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(
            VERSION, host='habr.com', source=illustrated(),
            config_extra=dict(completeness_policy='explicit-source-cut-v1', residual_role_policy=POLICY))
        self.assertEqual(len(selected), 1)
        self.assertEqual(summary['residual_role_policy'], POLICY)
        metadata = selected[0]['extraction_metadata']
        self.assertEqual(metadata['unresolved_text_tables'], 1)
        self.assertEqual(metadata['unresolved_data_tables'], 1)
        self.assertEqual(metadata['restored_caption_table_captions'], 2)
        self.assertEqual(selected[0]['residual_role_review']['status'], 'no-explicit-residue')

    def test_real_builder_keeps_failed_recovery_hold(self):
        source = illustrated().replace('<p>До иллюстраций.</p>', '<p>Первый результат</p>')
        selected, summary, _, _, _ = build_tests.CleanVersionBuildTest().run_build(VERSION, host='habr.com', source=source)
        self.assertEqual(selected, [])
        self.assertEqual(summary['caption_table_recovery_unresolved'], 1)
