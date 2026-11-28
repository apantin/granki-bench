import unittest

from bench.residual_roles import POLICY, review


def page(body, extra=''):
    return f'<html><body><h1>Самостоятельная статья</h1><article class="entry-content">{body}</article>{extra}</body></html>'


class ResidualRolesTest(unittest.TestCase):
    def check(self, body, raw, expected, *, author='Автор статьи', extra=''):
        result = review(page(body, extra), 'https://example.org/article', extracted_raw=raw, author=author)
        self.assertEqual(result['policy'], POLICY)
        self.assertEqual(result['status'], expected)
        self.assertFalse(result['admitted'])
        return result

    def test_numbered_caption_requires_adjacent_image_and_actual_raw_line(self):
        body = '<p>Собственное объяснение.</p><img src="/one.png"><br><i>Рисунок 1 — Пример результата</i><p>Вывод.</p>'
        self.check(body, 'Собственное объяснение.\n\nРисунок 1 — Пример результата\n\nВывод.', 'explicit-residue')
        self.check(body, 'Собственное объяснение.\n\nВывод.', 'no-explicit-residue')

    def test_image_credit_is_not_an_ordinary_source_reference(self):
        body = '<img src="/one.png"><br><i>Источник www.example.org</i>'
        self.check(body, 'Источник www.example.org', 'explicit-residue')
        self.check('<p>Источник: собственные измерения.</p>', 'Источник: собственные измерения.', 'no-explicit-residue')
        self.check('<i>Источник www.example.org</i>', 'Источник www.example.org', 'no-explicit-residue')

    def test_caption_cannot_jump_over_substantive_tail_or_paragraph(self):
        self.check('<img src="/a.png"><br>Авторское объяснение.<i>Рисунок 1 — Пример</i>', 'Рисунок 1 — Пример', 'no-explicit-residue')
        self.check('<img src="/a.png"><p>Авторское объяснение.</p><i>Рисунок 1 — Пример</i>', 'Рисунок 1 — Пример', 'no-explicit-residue')
        self.check('<img src="/a.png"><!-- замечание -->Авторское объяснение.<i>Рисунок 1 — Пример</i>', 'Рисунок 1 — Пример', 'no-explicit-residue')

    def test_figcaption_already_removed_does_not_reject_article(self):
        body = '<figure><img src="/a.png"><figcaption>Пример с числами 20 и 30.</figcaption></figure><p>Своя проза.</p>'
        self.check(body, 'Своя проза.', 'no-explicit-residue')
        self.check(body, 'Пример с числами 20 и 30.\n\nСвоя проза.', 'explicit-residue')

    def test_same_words_in_a_separate_author_paragraph_are_not_caption_evidence(self):
        body = '<img src="/a.png"><i>Рисунок 1 — Пример</i><p>Рисунок 1 — Пример</p>'
        self.check(body, 'Рисунок 1 — Пример', 'no-explicit-residue')

    def test_signed_blockquote_requires_remaining_quote_not_only_credit(self):
        body = '<blockquote>«Сначала проверим предположение.» Иван Петров</blockquote><p>Свой вывод.</p>'
        self.check(body, 'Сначала проверим предположение.\n\nИван Петров\n\nСвой вывод.', 'explicit-residue')
        self.check(body, 'Иван Петров\n\nСвой вывод.', 'no-explicit-residue')
        self.check(body, 'Свой вывод.', 'no-explicit-residue')

    def test_own_quote_and_unknown_byline_are_not_proven_foreign(self):
        body = '<blockquote>«Сначала проверим предположение.» Иван Петров</blockquote>'
        self.check(body, 'Сначала проверим предположение.', 'no-explicit-residue', author='Иван Петров')
        self.check(body, 'Сначала проверим предположение.', 'no-explicit-residue', author='И. Петров')
        self.check(body, 'Сначала проверим предположение.', 'review-required', author='')

    def test_same_words_elsewhere_do_not_prove_that_the_quote_survived(self):
        body = '<blockquote>«Проверим условия.» Иван Петров</blockquote><p>Проверим условия.</p>'
        self.check(body, 'Проверим условия.', 'no-explicit-residue')

    def test_paired_epigraph_requires_matching_visual_role(self):
        body = '<p style="text-align: right; font-style: italic">«Проверим все условия.»</p><p style="text-align:right;font-style:italic">Иван Петров</p>'
        self.check(body, 'Проверим все условия.\n\nИван Петров', 'explicit-residue')
        self.check(body.replace('text-align:right;font-style:italic', ''), 'Проверим все условия.\n\nИван Петров', 'no-explicit-residue')

    def test_italic_epigraph_with_line_breaks_and_last_line_credit(self):
        body = '<p><em>Первое условие,<br>затем второе условие.<br>Иван Петров</em></p>'
        self.check(body, 'Первое условие,затем второе условие. Иван Петров', 'explicit-residue')
        self.check(body, 'Своя проза.', 'no-explicit-residue')

    def test_unattributed_quotes_and_formulas_are_not_foreign_by_tag_alone(self):
        body = '<blockquote>Формула: a + b = c</blockquote><p><em>f(x)<br>List A</em></p><blockquote>«Мой условный ответ»</blockquote>'
        self.check(body, 'Формула: a + b = c\nf(x)\nList A\nМой условный ответ', 'no-explicit-residue')

    def test_explicit_hypothetical_example_is_not_documentary_speech(self):
        body = '<p>Представим вымышленный пример.</p><blockquote>«Сначала проверим предположение.» Иван Петров</blockquote>'
        self.check(body, 'Сначала проверим предположение.', 'no-explicit-residue')

    def test_code_sidebar_and_neighboring_material_are_outside_scope(self):
        quoted = '<blockquote>«Сначала проверим предположение.» Иван Петров</blockquote>'
        for tag in ['pre', 'code', 'aside', 'nav']:
            with self.subTest(tag=tag):
                self.check(f'<{tag}>{quoted}</{tag}><p>Своя проза.</p>', 'Сначала проверим предположение.\nСвоя проза.', 'no-explicit-residue')
        self.check('<p>Своя проза.</p>', 'Сначала проверим предположение.\nСвоя проза.', 'no-explicit-residue', extra=quoted)

    def test_comments_and_empty_input_do_not_become_content(self):
        self.check('<!-- комментарий --><p>Своя проза.</p>', 'Своя проза.', 'no-explicit-residue')
        result = review('', 'https://example.org/article', extracted_raw='')
        self.assertEqual(result['status'], 'not-applicable')


if __name__ == '__main__':
    unittest.main()
