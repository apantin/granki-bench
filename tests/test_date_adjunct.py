from dataclasses import FrozenInstanceError, replace
import hashlib
import unittest

from bench.corruptions import mutate_quantity_v2
from bench.date_adjunct import VERSION, date_candidates, propose_date_removal


class DateAdjunctTest(unittest.TestCase):
    def proposal(self, text):
        candidate, = date_candidates(text)
        return propose_date_removal(text, candidate)

    def test_exact_date_and_only_one_separator_removed(self):
        text = 'Команда создала сервис в 2018 году и открыла документацию.\n'
        result = self.proposal(text)
        self.assertEqual(result.text, 'Команда создала сервис и открыла документацию.\n')
        self.assertEqual(result.version, VERSION)
        c = result.candidate
        self.assertEqual(text[c.date_start:c.date_end], 'в 2018 году')
        self.assertEqual(c.source_sha256, hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual(result.text, text[:c.remove_start] + text[c.remove_end:])

    def test_separator_before_punctuation_regression(self):
        for punctuation in ['.', ',', ';', ':', '!', '?', ' — продолжение']:
            with self.subTest(punctuation=punctuation):
                text = 'Сервис запустили в 2018 году' + punctuation
                self.assertEqual(self.proposal(text).text, 'Сервис запустили' + punctuation)

    def test_unicode_context_and_outside_bytes_preserved(self):
        text = '«История»\n\nКоманда создала сервис   в\t2018\tгоду  для клиентов.\n\nКонец.\n'
        result = self.proposal(text)
        self.assertEqual(result.text, '«История»\n\nКоманда создала сервис   для клиентов.\n\nКонец.\n')

    def test_no_flags_still_requires_semantic_review(self):
        result = self.proposal('Сервис создан в 2018 году.')
        self.assertEqual(result.candidate.risks, ())
        self.assertIs(result.needs_semantic_review, True)
        with self.assertRaises((FrozenInstanceError, AttributeError)):
            result.needs_semantic_review = False

    def test_comparison_is_reported_without_claiming_admission(self):
        result = self.proposal('Поставки были больше, чем в 2018 году.')
        self.assertEqual(result.text, 'Поставки были больше, чем.')
        self.assertIn('comparison-prefix', result.candidate.risks)
        self.assertTrue(result.needs_semantic_review)

    def test_focus_changes_need_review_even_if_sentence_remains_grammatical(self):
        result = self.proposal('Только в 2018 году из склада вывезли груз.')
        self.assertEqual(result.text, 'Только из склада вывезли груз.')
        self.assertIn('focus-prefix', result.candidate.risks)
        self.assertTrue(result.needs_semantic_review)

    def test_prefix_word_is_not_a_suffix_match(self):
        result = self.proposal('Зачем в 2018 году создали сервис?')
        self.assertNotIn('comparison-prefix', result.candidate.risks)

    def test_comma_and_repeated_year_are_signals_not_quality_labels(self):
        text = 'Сервис создали в 2018 году, а платформу обновили позже. Начало 2018 года.'
        c, = date_candidates(text)
        self.assertEqual(c.risks, ('following-comma', 'repeated-year'))
        self.assertTrue(propose_date_removal(text, c).needs_semantic_review)

    def test_parentheses_and_newlines_preserved(self):
        result = self.proposal('Открыли филиал (в 2018 году)\nПродолжение.')
        self.assertEqual(result.text, 'Открыли филиал ()\nПродолжение.')
        self.assertIn('parenthesis', result.candidate.risks)
        self.assertTrue(result.needs_semantic_review)

    def test_exact_input_binding_prevents_stale_context(self):
        text = 'Команда работала в 2018 году.'
        c, = date_candidates(text)
        for changed in [text + ' Другой контекст.', text.replace('работала', 'училась')]:
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    propose_date_removal(changed, c)

    def test_forged_span_or_flags_refused(self):
        text = 'Только в 2018 году команда работала.'
        c, = date_candidates(text)
        for forged in [replace(c, remove_start=0), replace(c, remove_end=len(text)),
                       replace(c, risks=()), replace(c, source_sha256='0'*64)]:
            with self.subTest(forged=forged):
                with self.assertRaises(ValueError):
                    propose_date_removal(text, forged)

    def test_only_selected_date_changes_and_chaining_needs_fresh_candidate(self):
        text = 'Сервис создали в 2018 году, филиал открыли в 2020 году.'
        first, second = date_candidates(text)
        result = propose_date_removal(text, second)
        self.assertIn('в 2018 году', result.text)
        self.assertNotIn('в 2020 году', result.text)
        with self.assertRaises(ValueError):
            propose_date_removal(result.text, first)

    def test_narrow_form_and_year_boundaries(self):
        for text in ['В 2018 году.', 'в\n2018 году', 'в 2018\nгоду', 'в 2018 г.',
                     'в 1799 году', 'в 2100 году', 'ав 2018 году', 'в 2018 годуА',
                     'в 2018 году-то', 'в\u00a02018 году', 'в 20٢٠ году']:
            with self.subTest(text=text):
                self.assertEqual(date_candidates(text), ())
        self.assertEqual(len(date_candidates('в 1800 году; в 2099 году')), 2)

    def test_old_quantity_version_unchanged(self):
        text = 'Сервис запустили в 2018 году.'
        self.assertEqual(mutate_quantity_v2(text, 'weak', 7).text, text)
        self.assertEqual(self.proposal(text).text, 'Сервис запустили.')
