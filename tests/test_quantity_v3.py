import unittest

from bench.corruptions import mutate_quantity_v2
from bench.quantity_v3 import EXTRA_UNITS, VERSION, mutate_quantity_v3


class QuantityV3Test(unittest.TestCase):
    def test_full_units_preserve_genitive_and_accusative(self):
        for unit in EXTRA_UNITS:
            for governor, form in [('Более', 'нескольких'), ('За', 'несколько')]:
                with self.subTest(unit=unit, governor=governor):
                    result = mutate_quantity_v3(f'{governor} 40 {unit}.', 'weak', 7)
                    self.assertEqual(result.text, f'{governor} {form} {unit}.')
                    self.assertEqual((result.eligible, result.changes), (1, 1))
                    self.assertEqual(result.version, VERSION)

    def test_v2_stays_separate(self):
        text = 'На обработку ушло более 40 секунд.'
        self.assertEqual(mutate_quantity_v2(text, 'strong', 7).text, text)
        self.assertEqual(mutate_quantity_v3(text, 'strong', 7).text,
                         'На обработку ушло более нескольких секунд.')
        self.assertEqual(mutate_quantity_v2('Более 40 минут.', 'weak', 7).text,
                         'Более нескольких минут.')

    def test_skips_dates_abbreviations_unknown_government_and_zero(self):
        for text in ['В 2020 году.', 'До 20 июня.', 'На 5 км.', 'После 8 мг.',
                     'Около 5 млн рублей.', 'Через 1 секунду.', 'До 0 тонн.',
                     'В течение\n20 секунд.', 'Нужно 20 файлов.', 'За 5 волонтёров.']:
            with self.subTest(text=text):
                result = mutate_quantity_v3(text, 'strong', 1)
                self.assertEqual(result.text, text)
                self.assertEqual((result.eligible, result.changes), (0, 0))

    def test_context_and_nbsp_are_preserved(self):
        text = 'В 2020 году\n\nза\u00a040\u00a0тонн заплатили 9 млн рублей.\n'
        self.assertEqual(mutate_quantity_v3(text, 'strong', 1).text,
                         'В 2020 году\n\nза\u00a0несколько\u00a0тонн заплатили 9 млн рублей.\n')
        self.assertEqual(mutate_quantity_v3('В течение 40 секунд.', 'weak', 1).text,
                         'В течение нескольких секунд.')

    def test_seed_dose_and_metadata(self):
        text = ' '.join(f'После {i} секунд наступил следующий шаг.' for i in range(1, 31))
        weak = mutate_quantity_v3(text, 'weak', 7)
        strong = mutate_quantity_v3(text, 'strong', 7)
        self.assertEqual(weak, mutate_quantity_v3(text, 'weak', 7))
        self.assertNotEqual(weak.text, mutate_quantity_v3(text, 'weak', 8).text)
        self.assertEqual((weak.eligible, weak.changes, strong.changes), (30, 3, 18))
        self.assertEqual((weak.kind, weak.dose, weak.seed), ('specificity', 'weak', 7))
        self.assertIn('validation-pending', weak.reason)

    def test_unknown_dose_is_rejected(self):
        with self.assertRaises(ValueError):
            mutate_quantity_v3('После 40 секунд.', 'unsupported', 1)


if __name__ == '__main__':
    unittest.main()
