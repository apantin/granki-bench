"""Однократное декодирование не теряет сведения и не разрешает служебные подписи."""
from html import escape
import unittest

from bench.candidates import caption_entities as candidate, fotorama_captions as old
from bench.candidates import body_completion as parent
from bench.residual_roles_v9 import review as roles9
from bench.residual_roles_v10 import review as roles10
from bench.residual_roles_v11 import review as roles11
import test_fotorama_captions as fixture


def gallery(*images, attributes='', extra=''):
    return ('<div class="fotorama fotorama--unobtrusive" ' + attributes + '>'
            + ''.join('<img src="image.png" ' + ' '.join(
                key + '="' + escape(value, quote=True) + '"' for key, value in image.items())
                + '>' for image in images) + extra + '</div>')


class CaptionEntitiesTest(unittest.TestCase):
    def test_equivalent_html_unicode_and_plain_aliases_are_kept_once(self):
        plain = 'Склад: 12 мест, площадь 48 м².'
        encoded = 'Склад:&nbsp;12 мест, площадь 48 м².'
        source = fixture.page(gallery(dict(alt=encoded, title=plain, **{'data-caption': plain.replace(' ', '\u00a0')}), dict(alt=plain)))
        previous, _ = old.extract(source, fixture.URL)
        before, metadata = parent.extract(source, fixture.URL)
        clean, fresh = candidate.extract(source, fixture.URL)
        self.assertIn('&nbsp;', previous.raw)
        self.assertNotIn('&nbsp;', clean.raw)
        self.assertEqual(clean.raw.count(plain), 1)
        self.assertEqual(fresh['restored_fotorama_captions'], 1)
        self.assertEqual(fresh['unresolved_fotorama_captions'], 0)
        self.assertEqual(candidate.recover(source, fixture.URL, before, metadata), (clean, fresh))
        self.assertEqual({k:v for k,v in fresh.items() if k in metadata and k != 'clean_version'},
                         {k:v for k,v in metadata.items() if k != 'clean_version'})
        self.assertEqual(old.extract(source, fixture.URL)[0], previous)

    def test_character_references_decode_once_and_escaped_markup_stays_literal_text(self):
        for value, expected in [('&nbsp;', ''), ('', ''), ('1905', '1905'),
                                ('&#171;Слева&#160;дешевле&#187;', '«Слева дешевле»'),
                                ('&lt;b&gt;Пример&lt;/b&gt;', '<b>Пример</b>'),
                                ('&amp;lt;b&amp;gt;', '&lt;b&gt;'),
                                ('Слева < справа', 'Слева < справа')]:
            with self.subTest(value=value):
                self.assertEqual(candidate.caption_text(value), expected)

    def test_real_differences_numbers_short_names_and_attributed_quotes_survive(self):
        source = fixture.page(gallery(dict(alt='Площадь:&nbsp;48 м².', title='Цена:&nbsp;3,1 млн рублей.'),
                                      dict(alt='1905'), dict(alt='Примерск'),
                                      dict(alt='&laquo;Слева дешевле&raquo;, — отметил&nbsp;автор.')))
        clean, meta = candidate.extract(source, fixture.URL)
        for value in ['Площадь: 48 м².', 'Цена: 3,1 млн рублей.', '1905', 'Примерск', '— отметил автор.']:
            self.assertIn(value, clean.raw)
        self.assertEqual(meta['restored_fotorama_captions'], 5)
        self.assertFalse(meta['unresolved_fotorama_captions'])

    def test_ordinary_inline_markup_and_known_credit_tail_remain_supported(self):
        source = fixture.page(gallery(dict(alt='Вид&nbsp;<b>моста</b>.&nbsp;Автор фото:&nbsp;Анна Примерова'),
                                      dict(alt='Комната за 9000&nbsp;<span class="ruble">Р</span>')))
        clean, meta = candidate.extract(source, fixture.URL)
        self.assertIn('Вид моста.', clean.raw)
        self.assertIn('Комната за 9000 Р', clean.raw)
        self.assertNotIn('Автор фото:', clean.raw)
        self.assertFalse(meta['unresolved_fotorama_captions'])

    def test_unknown_or_active_inline_markup_keeps_original_and_explicit_hold(self):
        for label in ['<script>run()</script>', '<span onclick="run()">Описание</span>',
                      '<a href="https://example.org">Описание</a>']:
            with self.subTest(label=label):
                source = fixture.page(gallery(dict(alt=label)))
                clean, meta = candidate.extract(source, fixture.URL)
                self.assertEqual(clean, parent.extract(source, fixture.URL)[0])
                self.assertEqual(meta['unresolved_fotorama_captions'], 1)

    def test_prose_code_and_inherited_holds_are_not_normalized_by_gallery_decoder(self):
        source = fixture.page('<p>Автор обсуждает запись &amp;nbsp; и знак &lt;.</p>'
                              + gallery(dict(alt='Мост&nbsp;после ремонта.')))
        before, metadata = parent.extract(source, fixture.URL)
        clean, fresh = candidate.extract(source, fixture.URL)
        self.assertIn('Автор обсуждает запись &nbsp; и знак <.', before.raw)
        self.assertIn('Автор обсуждает запись &nbsp; и знак <.', clean.raw)
        self.assertEqual(clean.code_blocks, before.code_blocks)
        flag = parent.RECOVERY_FLAGS[0]
        held, meta = candidate.recover(source, fixture.URL, before, metadata | {flag: 1})
        self.assertEqual(held, before)
        self.assertEqual(meta[flag], 1)
        self.assertEqual(meta['restored_fotorama_captions'], 0)
        self.assertEqual(fresh['clean_version'], candidate.VERSION)


class CaptionEntityRolesTest(unittest.TestCase):
    def test_decoded_native_description_authorizes_the_exact_retained_caption(self):
        label = 'Опоры моста после ремонта в 2020 году.'
        media = gallery(dict(alt=label.replace(' ', '&nbsp;')))
        source = fixture.page(media + '<table><tr><td><figure><img><figcaption>' + label
                              + '</figcaption></figure></td></tr></table>')
        self.assertEqual(roles10(source, fixture.URL, extracted_raw=label)['status'], 'explicit-residue')
        result = roles11(source, fixture.URL, extracted_raw=label)
        self.assertEqual(result['status'], 'no-explicit-residue')
        self.assertTrue(all(v['role']=='caption-content' and v['decision']=='informational'
                            for v in result['findings']))
        self.assertFalse(result['admitted'])

    def test_decoding_does_not_exempt_hidden_unsupported_credit_or_unprinted_descriptions(self):
        label = 'Опоры моста после ремонта.'
        variants = [(label, gallery(dict(alt=label.replace(' ', '&nbsp;')), attributes='hidden')),
                    (label, gallery(dict(alt=label), extra='<p>Другая проза.</p>')),
                    (label, gallery(dict(alt='Другое описание.'))),
                    ('Фото: Анна Примерова', gallery(dict(alt='Фото:&nbsp;Анна Примерова')))]
        for text, media in variants:
            with self.subTest(text=text, media=media):
                source = fixture.page(media + '<table><tr><td><figure><img><figcaption>' + text
                                      + '</figcaption></figure></td></tr></table>')
                before = roles9(source, fixture.URL, extracted_raw=text)
                after = roles11(source, fixture.URL, extracted_raw=text)
                self.assertEqual(after['status'], before['status'])
                self.assertEqual(after['findings'], before['findings'])
