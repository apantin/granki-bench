"""Связь описания с нативной галереей проверяется отдельно от других ролей."""
import unittest

from bench.residual_roles_v9 import review as previous
from bench.residual_roles_v10 import review
from test_fotorama_captions import page, gallery, URL

LABEL = 'Опоры моста после ремонта в 2020 году.'


def duplicate_caption(label=LABEL, media=None):
    media = gallery(label) if media is None else media
    return page(media + '<table><tr><td><figure><img><figcaption>' + label
                + '</figcaption></figure></td></tr></table>')


class FotoramaRolesTest(unittest.TestCase):
    def test_exact_description_from_simple_gallery_is_content_even_with_duplicate_in_table(self):
        source = duplicate_caption()
        before = previous(source, URL, extracted_raw=LABEL)
        self.assertEqual(before['status'], 'explicit-residue')
        after = review(source, URL, extracted_raw=LABEL)
        self.assertEqual(after['status'], 'no-explicit-residue')
        self.assertTrue(all(v['role'] == 'caption-content' and v['decision'] == 'informational'
                            for v in after['findings']))
        self.assertFalse(after['admitted'])

    def test_credit_hidden_or_unsupported_gallery_cannot_exempt_a_caption(self):
        for label, media in [('Фото: Анна Примерова', gallery('Фото: Анна Примерова')),
                             (LABEL, gallery(LABEL, attributes='hidden')),
                             (LABEL, gallery(LABEL, extra='<p>Другая проза автора.</p>')),
                             (LABEL, '<div class="fotorama"><p>Проза внешнего блока.</p>'
                              + gallery(LABEL) + '</div>'),
                             (LABEL, gallery('Иное описание моста.'))]:
            source = duplicate_caption(label, media)
            self.assertEqual(review(source, URL, extracted_raw=label)['status'],
                             previous(source, URL, extracted_raw=label)['status'])
            self.assertEqual(review(source, URL, extracted_raw=label)['findings'],
                             previous(source, URL, extracted_raw=label)['findings'])

    def test_unprinted_description_does_not_create_findings_or_change_other_roles(self):
        source = duplicate_caption()
        before = previous(source, URL, extracted_raw='Только собственная проза автора.')
        after = review(source, URL, extracted_raw='Только собственная проза автора.')
        self.assertEqual(after['findings'], before['findings'])
        self.assertEqual(after['status'], before['status'])
