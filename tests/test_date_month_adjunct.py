from dataclasses import FrozenInstanceError, replace
import hashlib
import unittest

from bench import date_adjunct as year, date_month_adjunct as month


class MonthDateAdjunctTest(unittest.TestCase):
    def proposal(self,text):
        candidate,=month.date_candidates(text)
        return month.propose_date_removal(text,candidate)

    def test_all_twelve_full_month_names(self):
        for name in ['январе','феврале','марте','апреле','мае','июне','июле','августе','сентябре','октябре','ноябре','декабре']:
            text=f'Сервис открыли в {name} 2018 года для клиентов.\n'
            with self.subTest(month=name):
                result=self.proposal(text)
                self.assertEqual(result.text,'Сервис открыли для клиентов.\n')
                self.assertEqual(result.version,'date-month-adjunct-v1')
                self.assertEqual(result.candidate.year,'2018')
                self.assertEqual(result.candidate.source_sha256,hashlib.sha256(text.encode()).hexdigest())
                self.assertEqual(text[result.candidate.date_start:result.candidate.date_end],f'в {name} 2018 года')

    def test_only_exact_span_and_adjacent_separator_change(self):
        text='«Начало»\n\nСервис открыли   в\tмае\t2018\tгода  для клиентов.\n\nКонец.\n'
        result=self.proposal(text);c=result.candidate
        self.assertEqual(result.text,text[:c.remove_start]+text[c.remove_end:])
        self.assertEqual(result.text,'«Начало»\n\nСервис открыли   для клиентов.\n\nКонец.\n')

    def test_punctuation_and_line_endings_do_not_leave_a_separator(self):
        for tail in ['.',',',';','!','?',':',' — позже','\nПродолжение.']:
            with self.subTest(tail=tail):
                self.assertEqual(self.proposal('Сервис открыли в мае 2018 года'+tail).text,'Сервис открыли'+tail)

    def test_no_flags_never_mean_semantic_admission(self):
        result=self.proposal('Сервис открыли в мае 2018 года.')
        self.assertEqual(result.candidate.risks,());self.assertIs(result.needs_semantic_review,True)
        with self.assertRaises((FrozenInstanceError,AttributeError)):result.needs_semantic_review=False

    def test_focus_and_comparison_are_diagnostic_only(self):
        for prefix,risk in [('Только','focus-prefix'),('Раньше, чем','comparison-prefix')]:
            result=self.proposal(prefix+' в мае 2018 года работали.')
            self.assertIn(risk,result.candidate.risks);self.assertTrue(result.needs_semantic_review)
        self.assertNotIn('comparison-prefix',self.proposal('Зачем в мае 2018 года работали?').candidate.risks)

    def test_comma_parenthesis_and_repeated_year(self):
        result=self.proposal('Открыли филиал (в мае 2018 года), продолжение2018.')
        # A year attached to a word still has the same numeric risk rule as v1.
        self.assertIn('parenthesis',result.candidate.risks)
        text='Сервис открыли в мае 2018 года, филиал — в 2018 году.'
        self.assertEqual(self.proposal(text).candidate.risks,('following-comma','repeated-year'))

    def test_stale_input_and_forged_candidate_are_refused(self):
        text='Только в мае 2018 года работали.';candidate,=month.date_candidates(text)
        for changed in [text+' Позже.',text.replace('работали','учились')]:
            with self.subTest(changed=changed),self.assertRaises(ValueError):month.propose_date_removal(changed,candidate)
        for forged in [replace(candidate,remove_start=0),replace(candidate,remove_end=len(text)),replace(candidate,risks=()),replace(candidate,year='2019'),replace(candidate,source_sha256='0'*64)]:
            with self.subTest(forged=forged),self.assertRaises(ValueError):month.propose_date_removal(text,forged)

    def test_year_only_and_month_candidates_cannot_be_interchanged(self):
        text='Сервис открыли в 2018 году, филиал — в мае 2019 года.'
        old,=year.date_candidates(text);new,=month.date_candidates(text)
        with self.assertRaises(ValueError):year.propose_date_removal(text,new)
        with self.assertRaises(ValueError):month.propose_date_removal(text,old)
        self.assertEqual(year.propose_date_removal(text,old).version,'date-adjunct-v1')
        self.assertEqual(month.propose_date_removal(text,new).version,'date-month-adjunct-v1')

    def test_only_one_of_multiple_month_dates_changes(self):
        text='Сервис открыли в мае 2018 года, филиал — в июне 2020 года.'
        first,second=month.date_candidates(text);result=month.propose_date_removal(text,second)
        self.assertIn('в мае 2018 года',result.text);self.assertNotIn('в июне 2020 года',result.text)
        with self.assertRaises(ValueError):month.propose_date_removal(result.text,first)

    def test_narrow_form_and_year_boundaries(self):
        for text in ['В мае 2018 года.','в Мае 2018 года','в мая 2018 года','в маe 2018 года',
                     'в 2018 году','в мае 2018 г.','в мае 2018 году','в\nмае 2018 года','в мае\n2018 года',
                     'в мае 2018\nгода','ав мае 2018 года','в мае 1799 года','в мае 2100 года',
                     'в мае 2018 годаА','в мае 2018 года-то','в мае\u00a02018 года','в мае 20٢٠ года']:
            with self.subTest(text=text):self.assertEqual(month.date_candidates(text),())
        self.assertEqual(len(month.date_candidates('в мае 1800 года; в июне 2099 года')),2)


if __name__=='__main__':unittest.main()
