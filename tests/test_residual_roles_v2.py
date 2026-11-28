import json
import unittest

from bench.residual_roles import review as v1
from bench.residual_roles_v2 import POLICY, review


URL = 'https://example.org/post'


def page(body, head=''):
    return '<html><head>' + head + '</head><body><h1>Публикация</h1><article itemprop="articleBody">' + body + '</article></body></html>'


def check(body, raw=None, author='Мария Орлова'):
    from lxml import html
    value = html.fromstring(body).text_content() if raw is None else raw
    return review(page(body), URL, extracted_raw=value, author=author)


class AttributedQuotationTest(unittest.TestCase):
    def test_named_speaker_before_quote_or_after_quote(self):
        for body in [
            '<p>Иван Петров сказал: «Храните копию отдельно».</p>',
            '<p>«Не удаляйте оригинал», — написал Петр Сидоров.</p>',
            '<p>Как говаривал писатель Павел Сидоров, «Работайте внимательно».</p>',
        ]:
            with self.subTest(body=body):
                result = check(body)
                self.assertEqual(result['status'], 'explicit-residue')
                self.assertEqual(result['findings'][-1]['role'], 'attributed-quotation-residue')
                self.assertFalse(result['admitted'])

    def test_real_relationship_and_habitual_reply_have_a_distinct_speaker(self):
        result = check('<p>Мой преподаватель любил отвечать фразой «Сначала проверь условие».</p>')
        self.assertEqual(result['status'], 'explicit-residue')

    def test_removed_quote_and_indirect_speech_are_not_residue(self):
        result = check('<p>Иван Петров сказал: «Чужая фраза целиком».</p>', raw='Собственное объяснение автора.')
        self.assertEqual(result['status'], 'no-explicit-residue')
        self.assertEqual(check('<p>Иван Петров сказал, что сохранит копию отдельно.</p>')['status'], 'no-explicit-residue')

    def test_own_words_and_initials_are_not_foreign(self):
        for name in ['Иван Петров', 'И. Петров']:
            result = check(f'<p>«Проверяйте внимательно», — написал {name}.</p>', author='Иван Петров')
            self.assertEqual(result['status'], 'no-explicit-residue')
        for name in ['Сам Иван Петров', 'Автор Иван Петров', 'Сам Иван Сергеевич Петров']:
            author = 'Иван Сергеевич Петров' if 'Сергеевич' in name else 'Иван Петров'
            result = check(f'<p>{name} сказал: «Проверяйте внимательно».</p>', author=author)
            self.assertEqual(result['status'], 'no-explicit-residue')

    def test_missing_author_is_hold_instead_of_invented_different_identity(self):
        result = check('<p>Иван Петров сказал: «Храните резерв отдельно».</p>', author='')
        self.assertEqual(result['status'], 'review-required')
        self.assertEqual(result['findings'][-1]['decision'], 'hold')

    def test_simulation_guard_is_outside_quote_not_inside_real_speakers_words(self):
        for body in [
            '<p>Представим, что Иван Петров сказал: «Проверьте запись».</p>',
            '<p>Гипотетический диалог:</p><p>Иван Петров сказал: «Проверьте запись».</p>',
            '<p>Иван Петров не говорил: «Проверьте запись».</p>',
            '<p>Иван Петров сказал бы: «Проверьте запись».</p>',
        ]:
            self.assertEqual(check(body)['status'], 'no-explicit-residue')
        self.assertEqual(check('<p>Иван Петров сказал: «Представим другой пример».</p>')['status'], 'explicit-residue')

    def test_bare_quotes_titles_ui_labels_and_code_do_not_establish_speech(self):
        for body in [
            '<p>Понятие «Совместная работа» объясняет этот режим.</p>',
            '<p>Книга Ивана Петрова «Настройка системы» находится в списке литературы.</p>',
            '<p>Роман «Настройка системы» написал Иван Петров.</p>',
            '<p>Windows Server говорит: «Настройка завершена».</p>',
            '<p>Нажмите кнопку «Применить».</p>',
            '<pre>Иван Петров сказал: «Это строка программы».</pre>',
        ]:
            self.assertEqual(check(body)['status'], 'no-explicit-residue')

    def test_br_paragraphs_have_the_same_local_context_without_duplicate_parent_hits(self):
        result = check('<div>Собственное начало.<br><br>Иван Петров сказал: «Сохраните настройки».<br><br>Конец.</div>')
        self.assertEqual(len(result['findings']), 1)
        self.assertEqual(result['findings'][0]['paragraph'], 1)

    def test_short_quoted_word_does_not_match_a_substring_of_another_word(self):
        result = check('<p>Иван Петров сказал: «Да».</p>', raw='Календарь показал среду.')
        self.assertEqual(result['status'], 'no-explicit-residue')

    def test_name_or_speech_elsewhere_does_not_own_a_title_or_later_irony(self):
        for body in [
            '<p>Иван Петров объяснил порядок, составил проект и основал клуб «Тихий берег».</p>',
            '<p>Иван Петров написал роман «Долгая дорога».</p>',
            '<p>Иван Петров изучал архивы и руководил мастерской, а мы сказали этому потоку: «Нет!»</p>',
            '<p>Мой преподаватель любил отвечать фразой «Проверь условие».'
            ' Я согласен с этим. Ученики «голосуют» посещаемостью.</p>',
        ]:
            raw = 'Ученики «голосуют» посещаемостью.' if 'посещаемостью' in body else None
            with self.subTest(body=body):
                self.assertEqual(check(body, raw=raw)['status'], 'no-explicit-residue')

    def test_cited_legal_document_does_not_prove_literal_ownership(self):
        result = check('<p>Из определения суда от 01.02.2003 № 42 следует обязанность.</p>'
                       '<p>Документы должны «подтверждать условия полностью».</p>')
        self.assertEqual(result['status'], 'review-required')
        self.assertEqual(result['findings'][-1]['role'], 'cited-document-quotation')
        result = check('<p>В проекте определения суда от 01.02.2003 № 42 указано слово «Проверить».</p>')
        self.assertEqual(result['status'], 'no-explicit-residue')
        for term in ['«Постоянный»', '«Методические рекомендации»', '«Тихий берег»']:
            result = check('<p>Из определения суда от 01.02.2003 № 42 следует обязанность.</p>'
                           '<p>Поясним название '+term+'.</p>')
            self.assertEqual(result['status'], 'no-explicit-residue')

    def test_v1_output_is_unchanged_and_no_marker_is_not_an_admission(self):
        source = page('<p>Собственная проза без цитат.</p>')
        old = v1(source, URL, extracted_raw='Собственная проза без цитат.', author='Мария Орлова')
        new = review(source, URL, extracted_raw='Собственная проза без цитат.', author='Мария Орлова')
        self.assertEqual(old, new | dict(policy=old['policy']))
        self.assertEqual(new['policy'], POLICY)
        self.assertFalse(new['admitted'])


class PrimaryBylineTest(unittest.TestCase):
    url = 'https://netology.ru/blog/example'

    def source(self, visible='Ирина Иванова', declared='Сергей Сидоров', role='Автор Нетологии', canonical=None):
        body = ('<div class="entry-content"><div class="ntlgy-author" data-container-name="Автор (десктоп)">'
                f'<p>{visible}</p><p>{role}</p></div><p>Основная содержательная проза.</p></div>')
        head = ('<link rel="canonical" href="' + (canonical or self.url) + '">'
                '<script type="application/ld+json">' + json.dumps({'@type': 'Article', 'author': {'@type': 'Person', 'name': declared}}) + '</script>')
        return '<html><head>' + head + '</head><body><article><h1>Пример статьи</h1>' + body + '</article></body></html>'

    def test_conflicting_primary_roles_are_held_without_selecting_identity(self):
        result = review(self.source(), self.url, extracted_raw='Основная содержательная проза.', author='Сергей Сидоров')
        self.assertEqual(result['status'], 'review-required')
        self.assertEqual(result['findings'][-1]['role'], 'primary-byline-conflict')

    def test_same_name_initials_lecturer_or_other_canonical_are_not_a_conflict(self):
        for args in [dict(declared='Ирина Иванова'), dict(declared='И. Иванова'),
                     dict(role='Старший методолог'), dict(canonical='https://netology.ru/blog/another')]:
            with self.subTest(args=args):
                result = review(self.source(**args), self.url, extracted_raw='Основная содержательная проза.', author='Сергей Сидоров')
                self.assertEqual(result['status'], 'no-explicit-residue')

    def test_malformed_metadata_does_not_invent_a_conflict_or_crash(self):
        for source in [self.source().replace('"@type": "Article"', '"url": 42, "@type": "Article"'),
                       self.source(declared=42),
                       self.source().replace('"@type": "Article"', '"@graph": true, "@type": "Article"')]:
            result = review(source, self.url, extracted_raw='Основная содержательная проза.')
            self.assertEqual(result['status'], 'no-explicit-residue')

    def test_conflicting_responsive_card_cannot_hide_behind_one_matching_card(self):
        source = self.source(declared='Ирина Иванова')
        other = ('<div class="ntlgy-author" data-container-name="Автор (мобильный)">'
                 '<p>Сергей Сидоров</p><p>Автор Нетологии</p></div>')
        source = source.replace('<p>Основная содержательная проза.</p>', other + '<p>Основная содержательная проза.</p>')
        result = review(source, self.url, extracted_raw='Основная содержательная проза.')
        self.assertEqual(result['status'], 'review-required')


if __name__ == '__main__':
    unittest.main()
