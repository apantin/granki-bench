"""Синтетические подписи: содержание, порядок, фотокредит и точный откат."""
import unittest
from unittest.mock import patch

from bench.cleaning import CleanText, extracted_text
from bench.candidates.caption_layouts import extract as previous, VERSION as PARENT
from bench.candidates.legacy_snob_captions import extract, recover, VERSION

URL = 'https://snob.ru/entry/example/'
LEFT = 'До иллюстрации автор объясняет исходные условия и ограничения опыта.'
RIGHT = 'После иллюстрации автор сравнивает результат с первоначальной гипотезой.'
LABEL = 'На схеме показан результат второго опыта, а не первого.'
CREDIT = 'Фото: Редакция примера'


def figure(label=LABEL, credit=CREDIT):
    return ('<figure class="entry__image "><img src="image.png"><figcaption>'
            f'<span class="entry__image__description">{label}</span>'
            f'<span class="entry__image__source"><span class="author">{credit}</span></span>'
            '</figcaption></figure>')


def page(body=None):
    body = body if body is not None else f'<p>{LEFT}</p>{figure()}<p>{RIGHT}</p>'
    return ('<html><head><meta property="og:title" content="Пример публикации">'
            '<meta name="author" content="Автор примера"></head><body>'
            '<div class="entry entry_column"><h1>Пример публикации</h1>'
            '<article class="entry__body"><div class="text entry__text">'
            + body + '</div></article></div></body></html>')


def cached(gap=''):
    return extracted_text('# Пример публикации\n\n' + LEFT + '\n\n' + gap + '\n\n' + RIGHT)


def metadata():
    return dict(clean_version=PARENT, extraction_method='trafilatura-inline-fallback',
                author='Автор примера', author_method='metadata', title='Пример публикации',
                date='2020-01-01', preserved_article_captions=0)


class LegacySnobCaptionTest(unittest.TestCase):
    def test_description_restored_between_original_paragraphs_without_photo_credit(self):
        before, meta = cached(), metadata()
        after, result = recover(page(), URL, before, meta)
        self.assertEqual(after, cached(LABEL))
        self.assertNotIn(CREDIT, after.raw)
        self.assertEqual(result['restored_legacy_snob_captions'], 1)
        self.assertEqual(result['unresolved_legacy_snob_caption_recovery'], 0)
        self.assertEqual({k:v for k,v in result.items() if k in meta and k!='clean_version'},
                         {k:v for k,v in meta.items() if k!='clean_version'})
        self.assertEqual(result['clean_version'], VERSION)
        self.assertEqual(meta['clean_version'], PARENT)

    def test_existing_description_is_exact_neutral_and_credit_alone_is_removed(self):
        before = cached(LABEL)
        self.assertEqual(recover(page(), URL, before, metadata())[0], before)
        mixed = cached(LABEL + '\n\n' + CREDIT)
        after, meta = recover(page(), URL, mixed, metadata())
        self.assertEqual(after, before)
        self.assertEqual(meta['restored_legacy_snob_captions'], 0)
        self.assertEqual(meta['removed_legacy_snob_credits'], 1)
        after, meta = recover(page(), URL, cached(CREDIT), metadata())
        self.assertEqual(after, before)
        self.assertEqual(meta['restored_legacy_snob_captions'], 1)
        self.assertEqual(meta['removed_legacy_snob_credits'], 1)

    def test_consecutive_figures_and_repeated_caption_multiplicity(self):
        source = page(f'<p>{LEFT}</p>{figure()}{figure()}<p>{RIGHT}</p>')
        after, meta = recover(source, URL, cached(LABEL), metadata())
        self.assertEqual(after, cached(LABEL + '\n\n' + LABEL))
        self.assertEqual(after.raw.count(LABEL), 2)
        self.assertEqual(meta['restored_legacy_snob_captions'], 1)

    def test_quotation_and_attribution_inside_description_are_preserved(self):
        label = '«Наблюдаемый эффект иной», — объяснила участница опыта.'
        after, meta = recover(page(f'<p>{LEFT}</p>{figure(label)}<p>{RIGHT}</p>'),
                              URL, cached(), metadata())
        self.assertEqual(after, cached(label))
        self.assertEqual(meta['restored_legacy_snob_captions'], 1)

    def test_other_text_in_gap_and_duplicate_or_missing_anchors_do_not_get_rewritten(self):
        for before in [cached('Существенная оговорка, которой нет в подписи.'),
                       cached(LEFT), extracted_text(LEFT + '\n\nКонец другой статьи.')]:
            with self.subTest(before=before.raw):
                after, meta = recover(page(), URL, before, metadata())
                self.assertEqual(after, before)
                self.assertEqual(meta['unresolved_legacy_snob_caption_recovery'], 1)

    def test_unsafe_layouts_never_restore_or_remove_text(self):
        source = page()
        variants = [
            source.replace('<figure ', '<figure hidden '),
            source.replace('<figcaption>', '<figcaption style="display:none">'),
            source.replace('<img ', '<img onerror="run()" '),
            source.replace('class="entry__image__description"', 'class="entry__image__description" itemprop="author"'),
            source.replace('class="entry__image__source"', 'class="entry__image__source" onclick="run()"'),
            source.replace('<span class="author">', '<cite>'),
            source.replace('class="entry__image "', 'class="entry__image quotation"'),
            source.replace('image.png">', 'image.png"><img src="other.png">'),
            source.replace('<article class=', '<article style="visibility:hidden" class='),
            source.replace('class="text entry__text"', 'class="text entry__text" data-io-article-url="snob.ru/entry/other/"'),
            source.replace(f'<span class="author">{CREDIT}</span>', 'Слова другого автора без явного фотокредита'),
        ]
        for value in variants:
            with self.subTest(value=value):
                before = cached()
                after, meta = recover(value, URL, before, metadata())
                self.assertEqual(after, before)
                self.assertGreater(meta['unresolved_legacy_snob_caption_recovery'], 0)

    def test_two_primary_scopes_or_ambiguous_header_are_held(self):
        for source in [page() + page(), page(figure() + f'<p>{RIGHT}</p>').replace('<h1>', '<h1>Иной заголовок: ')]:
            with self.subTest(source=source):
                after, meta = recover(source, URL, cached(), metadata())
                self.assertEqual(after, cached())
                self.assertGreater(meta['unresolved_legacy_snob_caption_recovery'], 0)

    def test_initial_and_terminal_caption_positions_are_bound_to_actual_body(self):
        source = page(figure() + f'<p>{RIGHT}</p>')
        before = extracted_text('# Пример публикации\n\n' + RIGHT)
        after, meta = recover(source, URL, before, metadata())
        self.assertEqual(after, extracted_text('# Пример публикации\n\n' + LABEL + '\n\n' + RIGHT))
        self.assertEqual(meta['restored_legacy_snob_captions'], 1)
        source = page(f'<p>{LEFT}</p>' + figure())
        before = extracted_text('# Пример публикации\n\n' + LEFT)
        after, meta = recover(source, URL, before, metadata())
        self.assertEqual(after, extracted_text('# Пример публикации\n\n' + LEFT + '\n\n' + LABEL))

    def test_known_centered_layout_and_credit_only_cover_are_supported(self):
        credit_only = '<figure class="entry__image"><img src="cover.png"><figcaption>' + \
                      '<span class="entry__image__source">Фото: Редакция</span></figcaption></figure>'
        source = page(credit_only + f'<p>{LEFT}</p>' + figure().replace('entry__image ', 'entry__image entry__image_center') + f'<p>{RIGHT}</p>')
        after, meta = recover(source, URL, cached(), metadata())
        self.assertEqual(after, cached(LABEL))
        self.assertEqual(meta['unresolved_legacy_snob_caption_recovery'], 0)

    def test_explicit_photo_author_field_is_not_the_primary_byline(self):
        source = page().replace(CREDIT, 'Редакция иллюстраций')
        before = cached(LABEL + '\n\nРедакция иллюстраций')
        after, meta = recover(source, URL, before, metadata())
        self.assertEqual(after, cached(LABEL))
        self.assertEqual(meta['author'], 'Автор примера')
        self.assertEqual(meta['removed_legacy_snob_credits'], 1)

    def test_actual_header_anchor_does_not_rewrite_different_metadata_title(self):
        source = page(figure() + f'<p>{RIGHT}</p>')
        before = extracted_text('# Пример публикации\n\n' + RIGHT)
        after, meta = recover(source, URL, before, metadata() | dict(title='Иное название в метаданных'))
        self.assertIn(LABEL, after.raw)
        self.assertEqual(meta['title'], 'Иное название в метаданных')

    def test_primary_url_binding_checks_authority_and_malformed_values(self):
        source = page().replace('class="text entry__text"',
                                'class="text entry__text" data-io-article-url="snob.ru/entry/example/"')
        after, meta = recover(source, URL.replace('snob.ru', 'www.snob.ru'), cached(), metadata())
        self.assertEqual(after, cached(LABEL))
        for declared in ['http://[', 'https://snob.ru:bad/entry/example/',
                         'https://snob.ru:8080/entry/example/']:
            with self.subTest(declared=declared):
                changed = source.replace('snob.ru/entry/example/"', declared + '"')
                after, meta = recover(changed, URL, cached(), metadata())
                self.assertEqual(after, cached())
                self.assertGreater(meta['unresolved_legacy_snob_caption_recovery'], 0)

    def test_atomic_rollback_when_one_of_two_caption_positions_is_ambiguous(self):
        source = page(f'<p>{LEFT}</p>{figure()}<p>{RIGHT}</p>{figure("Ещё одно описание.")}<p>{LEFT}</p>')
        before = extracted_text(LEFT + '\n\n' + RIGHT + '\n\n' + LEFT)
        after, meta = recover(source, URL, before, metadata())
        self.assertEqual(after, before)
        self.assertEqual(meta['restored_legacy_snob_captions'], 0)
        self.assertGreater(meta['unresolved_legacy_snob_caption_recovery'], 0)

    def test_failed_difference_proof_and_old_recovery_flags_are_not_bypassed(self):
        with patch('bench.candidates.legacy_snob_captions.only_added_captions', return_value=False):
            after, meta = recover(page(), URL, cached(), metadata())
        self.assertEqual(after, cached())
        self.assertEqual(meta['unresolved_legacy_snob_caption_recovery'], 1)
        after, meta = recover(page(), URL, cached(), metadata() | dict(unresolved_caption_layout_recovery=1))
        self.assertEqual(after, cached())
        self.assertEqual(meta['unresolved_caption_layout_recovery'], 1)
        self.assertEqual(meta['restored_legacy_snob_captions'], 0)
        with self.assertRaises(ValueError):
            recover(page(), URL, cached(), metadata() | dict(clean_version='future'))

    def test_other_domains_and_unrelated_figure_are_exact_neutral(self):
        for source, url in [(page(), 'https://example.org/entry/example/'),
                            (page().replace('class="entry__image "', ''), URL)]:
            after, meta = recover(source, url, cached(), metadata())
            self.assertEqual(after, cached())
            self.assertEqual(meta['restored_legacy_snob_captions'], 0)
        after, meta = recover(page(), URL, cached(), metadata() | dict(extraction_method='profile:snob-article-text'))
        self.assertEqual(after, cached())
        self.assertEqual(meta['unresolved_legacy_snob_caption_recovery'], 0)

    def test_real_extraction_and_cached_recovery_agree_and_parent_is_unchanged(self):
        extra = ''.join(f'<p>Раздел {i}. Этот пример подробно описывает условия работы редакции, '
                        'порядок проверки материалов, сроки выполнения задач и распределение '
                        'ответственности между участниками процесса.</p>' for i in range(3))
        source = page(f'<p>{LEFT}</p>{figure()}<p>{RIGHT}</p>' + extra)
        before, old_meta = previous(source, URL)
        after, meta = extract(source, URL)
        self.assertNotIn(LABEL, before.raw)
        self.assertIn(LABEL, after.raw)
        self.assertEqual(recover(source, URL, before, old_meta), (after, meta))
        self.assertEqual(previous(source, URL), (before, old_meta))
        self.assertNotIn(CREDIT, after.raw)

    def test_short_fallback_with_duplicated_paragraphs_requires_review(self):
        before, _ = previous(page(), URL)
        self.assertGreater(before.raw.count(LEFT), 1)
        after, meta = extract(page(), URL)
        self.assertEqual(after, before)
        self.assertEqual(meta['unresolved_legacy_snob_caption_recovery'], 1)

    def test_real_builder_routes_v55_and_keeps_new_and_parent_recovery_gates(self):
        import test_cc_clean_version as builds
        source = page(f'<p>{LEFT}</p>{figure()}<p>{RIGHT}</p>' + ''.join(
            f'<p>Раздел {i}. Дополнительный разбор содержит условия опыта, ограничения '
            'проверки и пояснение результата для участников эксперимента.</p>' for i in range(3)))
        extra = dict(completeness_policy='explicit-source-cut-v1', residual_role_policy='article-residual-roles-v7')
        runner = builds.CleanVersionBuildTest()
        selected, _, raw, _, _ = runner.run_build(VERSION, host='snob.ru', source=source, config_extra=extra)
        self.assertEqual(len(selected), 1)
        self.assertIn(LABEL, raw[0])
        clean, meta = extract(source, URL)
        for flag, counter in [('unresolved_legacy_snob_caption_recovery', 'legacy_snob_caption_recovery_unresolved'),
                              ('unresolved_caption_layout_recovery', 'caption_layout_recovery_unresolved')]:
            with self.subTest(flag=flag), patch('bench.candidates.legacy_snob_captions.extract', return_value=(clean, meta | {flag:1})):
                selected, summary, _, _, _ = runner.run_build(VERSION, host='snob.ru', source=source, config_extra=extra)
            self.assertEqual(selected, [])
            self.assertEqual(summary[counter], 1)


if __name__ == '__main__':
    unittest.main()
