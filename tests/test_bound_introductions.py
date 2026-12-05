"""Синтетические редакционные вводные и границы авторского текста."""
import unittest
from unittest.mock import patch

from bench.candidates.bound_introductions import extract, VERSION
from bench.candidates.blog_residue import extract as previous
from test_editorial_roles import netology

URL = 'https://netology.ru/blog/example'
OWN = '<p>Здесь начинается собственное объяснение. Сохраняем его полностью.</p>'
LEADS = [
    'Юрист компании Иван Петров рассказал «Нетологии», как защитить документы.',
    'Создатель журнала Example.ru Иван Петров рассказал «Нетологии» о работе с прессой.',
    'Иван Петров, диджитал-рекрутер агентства, специально для «Нетологии» написал колонку о профессиях.',
    'Иван Петров, рекрутер агентства, составил для «Нетологии» список профессий.',
]


class BoundIntroductionsTest(unittest.TestCase):
    def test_new_roles_remove_only_the_first_editorial_paragraph(self):
        for lead in LEADS:
            with self.subTest(lead=lead):
                content = netology('<div><p>' + lead + '</p></div>' + OWN)
                old, _ = previous(content, URL)
                clean, meta = extract(content, URL)
                self.assertIn(lead, old.raw)
                self.assertNotIn(lead, clean.raw)
                self.assertIn('Сохраняем его полностью.', clean.raw)
                self.assertEqual(meta['removed_bound_editorial_introductions'], 1)
                self.assertEqual(meta['clean_version'], VERSION)

    def test_female_name_and_inline_markup(self):
        lead = 'Анна Соколова, диджитал-рекрутер, написала для «Нетологии» колонку о работе.'
        content = netology('<p>' + lead.replace('Анна Соколова', '<strong>Анна Соколова</strong>') + '</p>' + OWN,
                           author='Анна Соколова')
        clean, meta = extract(content, URL)
        self.assertNotIn('диджитал-рекрутер', clean.raw)
        self.assertEqual(meta['removed_bound_editorial_introductions'], 1)
        self.assertEqual(meta['author'], 'Анна Соколова')

    def test_different_author_missing_role_publisher_and_followup_are_preserved(self):
        for lead in [LEADS[0].replace('Иван Петров', 'Иван Петрович'),
                     LEADS[0].replace('Юрист', 'Исследователь'),
                     LEADS[0].replace('«Нетологии»', 'коллегам'),
                     LEADS[0] + ' Мой самостоятельный вывод.',
                     LEADS[0] + ' мой самостоятельный вывод.',
                     LEADS[0].replace('документы.', 'документы? Вот мой ответ.')]:
            with self.subTest(lead=lead):
                content = netology('<p>' + lead + '</p>' + OWN)
                self.assertEqual(extract(content, URL)[0], previous(content, URL)[0])

    def test_not_first_quoted_and_block_markup_are_preserved(self):
        for body in [OWN + '<p>' + LEADS[0] + '</p>',
                     '<blockquote><p>' + LEADS[0] + '</p></blockquote>' + OWN,
                     '<p>' + LEADS[0] + '<img src="example.png" alt="Схема"></p>' + OWN,
                     '<h2>Собственный заголовок</h2><p>' + LEADS[0] + '</p>' + OWN]:
            with self.subTest(body=body):
                content = netology(body)
                self.assertEqual(extract(content, URL)[0], previous(content, URL)[0])

    def test_other_publisher_exactly_delegates(self):
        content = netology('<p>' + LEADS[0] + '</p>' + OWN)
        clean, meta = extract(content, 'https://example.test/blog/example')
        old, old_meta = previous(content, 'https://example.test/blog/example')
        self.assertEqual(clean, old)
        self.assertEqual(meta['author'], old_meta['author'])
        self.assertEqual(meta['removed_bound_editorial_introductions'], 0)

    def test_reextraction_cannot_remove_another_paragraph(self):
        # Удаление первой вводной открывает прежнему v27 другую вводную.
        # Новый кандидат обязан откатиться, если пропадёт и она.
        other = 'Редактор Иван Петров рассказал, как устроена его собственная работа.'
        content = netology('<p>' + LEADS[0] + '</p><p>' + other + '</p>' + OWN)
        clean, meta = extract(content, URL)
        self.assertEqual(clean, previous(content, URL)[0])
        self.assertEqual(meta['unresolved_bound_editorial_introductions'], 1)

    def test_reextraction_cannot_change_attribution(self):
        content = netology('<p>' + LEADS[0] + '</p>' + OWN)
        original, metadata = previous(content, URL)
        changed, after = previous(netology(OWN), URL)
        with patch('bench.candidates.bound_introductions.previous',
                   side_effect=[(original, metadata), (changed, after | {'author': 'Другой Автор'})]):
            clean, meta = extract(content, URL)
        self.assertEqual(clean, original)
        self.assertEqual(meta['author'], metadata['author'])
        self.assertEqual(meta['unresolved_bound_editorial_introductions'], 1)


if __name__ == '__main__':
    unittest.main()
