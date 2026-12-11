"""Сохранность описаний, чисел, порядка и соседнего содержания галереи."""
from dataclasses import replace
from html import escape
import unittest
from unittest.mock import patch

from bench.candidates import fotorama_captions as candidate, body_completion as parent
from bench.residual_roles_v9 import review as roles

URL = 'https://example.org/article'


def page(body):
    return ('<html><head><meta name="author" content="Автор Примеров"></head><body>'
            '<h1>Автор сравнивает районы города</h1><div class="article-content">'
            '<p>Первый район удобен для поездок, второй обходится дешевле.</p>' + body
            + '<p>Выбор зависит от маршрута и бюджета семьи.</p><pre>run(3)</pre>'
            '</div></body></html>')


def gallery(*labels, extra='', attributes=''):
    return ('<div class="fotorama fotorama--unobtrusive fotorama--docs" ' + attributes + '>'
            + ''.join('<img src="photo.png" style="max-width:1000.0px; height:auto" alt="'
                      + escape(label, quote=True) + '" title="' + escape(label, quote=True) + '">'
                      for label in labels) + extra + '</div>')


class FotoramaCaptionsTest(unittest.TestCase):
    def test_descriptions_restore_numbers_order_and_leave_original_extraction_unchanged(self):
        labels = ['В первом районе квартира площадью 63 м² стоит 8,2 млн рублей.',
                  'Во втором районе площадь 71 м², цена — 6,4 млн рублей.']
        source = page('<p>До сравнения.</p>' + gallery(*labels, extra='<br>') + '<p>После сравнения.</p>')
        old = parent.extract(source, URL)
        self.assertNotIn(labels[0], old[0].raw)
        clean, meta = candidate.extract(source, URL)
        for label in labels:
            self.assertIn(label, clean.raw)
        self.assertLess(clean.raw.index('До сравнения'), clean.raw.index(labels[0]))
        self.assertLess(clean.raw.index(labels[0]), clean.raw.index(labels[1]))
        self.assertLess(clean.raw.index(labels[1]), clean.raw.index('После сравнения'))
        self.assertEqual(clean.code_blocks, old[0].code_blocks)
        self.assertEqual(meta['restored_fotorama_captions'], 2)
        self.assertEqual(meta['unresolved_fotorama_captions'], 0)
        self.assertEqual(parent.extract(source, URL), old)
        self.assertEqual(roles(source, URL, extracted_raw=clean.raw)['status'],
                         roles(source, URL, extracted_raw=old[0].raw)['status'])

    def test_short_name_year_typography_and_quoted_description_are_kept(self):
        labels = ['Примерск', '1905', '«Слева дешевле», — поясняет автор снимка.',
                  'Комната за 9000 <span class="ruble">Р</span>']
        clean, meta = candidate.extract(page(gallery(*labels)), URL)
        for label in ['Примерск', '1905', 'поясняет автор снимка', 'Комната за 9000 Р']:
            self.assertIn(label, clean.raw)
        self.assertEqual(meta['unresolved_fotorama_captions'], 0)

    def test_existing_caption_is_not_duplicated_and_obvious_service_labels_stay_out(self):
        body = '<p>Мост после ремонта.</p>' + gallery('Мост после ремонта.', 'Фото: Анна Примерова', 'Открыть изображение', 'picture.png')
        source = page(body)
        clean, meta = candidate.extract(source, URL)
        self.assertEqual(clean, parent.extract(source, URL)[0])
        self.assertEqual(meta['restored_fotorama_captions'], 0)
        self.assertEqual(meta['unresolved_fotorama_captions'], 0)

    def test_known_credit_tail_is_separated_but_descriptive_part_is_preserved(self):
        clean, meta = candidate.extract(page(gallery('Вид моста. Автор фото: Анна Примерова')), URL)
        self.assertIn('Вид моста.', clean.raw)
        self.assertNotIn('Автор фото:', clean.raw)
        self.assertEqual(meta['unresolved_fotorama_captions'], 0)

    def test_hidden_and_service_galleries_do_not_promote_descriptions(self):
        for attr in ['hidden', 'aria-hidden="true"', 'style="display:none"']:
            source = page(gallery('Скрытая подпись района.', attributes=attr))
            clean, meta = candidate.extract(source, URL)
            self.assertEqual(clean, parent.extract(source, URL)[0])
            self.assertEqual(meta['unresolved_fotorama_captions'], 0)
        source = page('<aside class="related">' + gallery('Чужая карточка.') + '</aside>')
        self.assertEqual(candidate.extract(source, URL)[0], parent.extract(source, URL)[0])

    def test_different_published_descriptions_are_both_preserved(self):
        body = gallery('Мост после ремонта.').replace(
            'title="Мост после ремонта."',
            'title="Под мостом проходят суда высотой до 9 метров."')
        clean, meta = candidate.extract(page(body), URL)
        self.assertIn('Мост после ремонта.', clean.raw)
        self.assertIn('Под мостом проходят суда высотой до 9 метров.', clean.raw)
        self.assertEqual(meta['restored_fotorama_captions'], 2)
        self.assertEqual(meta['unresolved_fotorama_captions'], 0)

    def test_gallery_in_table_remains_explicitly_unresolved_without_changing_table_data(self):
        source = page('<table><tr><td>' + gallery('Вид моста.')
                      + '</td><td>Вторая ячейка: 21,5 км.</td></tr></table>')
        clean, meta = candidate.extract(source, URL)
        self.assertEqual(clean, parent.extract(source, URL)[0])
        self.assertEqual(meta['unresolved_fotorama_captions'], 1)
        self.assertGreater(meta['fotorama_caption_layout_notes'], 0)

    def test_unsupported_layout_does_not_silently_pass(self):
        bodies = [gallery('Вид моста.', extra='<p>Собственная проза внутри галереи.</p>'),
                  gallery('Вид моста.').replace('<img ', '<a><img ').replace('</div>', '</a></div>')]
        for body in bodies:
            source = page(body)
            clean, meta = candidate.extract(source, URL)
            self.assertEqual(clean, parent.extract(source, URL)[0])
            self.assertEqual(meta['unresolved_fotorama_captions'], 1)

    def test_parent_hold_and_unrelated_mutation_are_not_hidden(self):
        source = page(gallery('Вид моста.'))
        old = parent.extract(source, URL)
        clean, meta = candidate.recover(source, URL, old[0], old[1] | {'unresolved_body_completion': 1})
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['unresolved_body_completion'], 1)
        with patch.object(candidate.parent, 'extract', return_value=(replace(old[0], raw=old[0].raw + ' Чужие слова.'), old[1])):
            clean, meta = candidate.recover(source, URL, *old)
        self.assertEqual(clean, old[0])
        self.assertEqual(meta['unresolved_fotorama_captions'], 1)
