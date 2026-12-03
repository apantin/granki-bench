import unittest
from lxml import html
from bench.residual_roles_v2 import review as previous
from bench.residual_roles_v3 import POLICY,review
from test_residual_roles_v2 import page,URL


def check(body,raw=None,author='Мария Орлова'):
    raw=html.fromstring(body).text_content() if raw is None else raw
    return review(page(body),URL,extracted_raw=raw,author=author)


class QuotationCreditsTest(unittest.TestCase):
    def test_intercalated_speaker_is_bound_inside_the_outer_quote(self):
        for tail in ['. — Завершайте проверку',', — затем он вышел','']:
            result=check('<p>«Сохраните копию, — сказал Иван Петров'+tail+'».</p>')
            self.assertEqual(result['status'],'explicit-residue')
            self.assertEqual(result['findings'][-1]['role'],'attributed-quotation-residue')
            self.assertFalse(result['admitted'])

    def test_intercalated_credit_with_initials_and_inline_markup(self):
        result=check('<p>«Сохраните копию, — <em>пояснил И. Петров</em>. — Закройте окно».</p>')
        self.assertEqual(result['status'],'explicit-residue')

    def test_explanation_verb_before_and_after_the_quote(self):
        for body in ['Иван Петров пояснил: «Сохраните копию».',
                     '«Сохраните копию», — пояснил Иван Петров.',
                     'Поясняет Иван Петров: «Сохраните копию».']:
            self.assertEqual(check('<p>'+body+'</p>')['status'],'explicit-residue')

    def test_own_and_coauthor_intercalated_speech_is_preserved(self):
        body='<p>«Сохраните копию, — сказал Иван Петров. — Закройте окно».</p>'
        for author in ['Иван Петров','И. Петров','Мария Орлова; Иван Петров']:
            self.assertEqual(check(body,author=author)['status'],'no-explicit-residue')

    def test_missing_author_holds_named_internal_credit(self):
        self.assertEqual(check('<p>«Сохраните копию, — сказал Иван Петров».</p>',author='')['status'],'review-required')

    def test_unidentified_external_comment_is_held(self):
        for role in ['топ-менеджер компании','представитель организации','аналитик отрасли']:
            result=check('<p>«Нужно сохранить резервную копию», — пояснил в комментарии газете Вестник '+role+'.</p>')
            self.assertEqual(result['status'],'review-required')
            self.assertEqual(result['findings'][-1]['role'],'external-comment-quotation')
            self.assertEqual(result['findings'][-1]['decision'],'hold')

    def test_organization_speech_is_held_without_inventing_a_person(self):
        for prefix in ['Вот что пишет ORBIT:', 'ORBIT сообщает:']:
            result=check('<p>'+prefix+' «Сохраните резервную копию».</p>')
            self.assertEqual(result['status'],'review-required')
            self.assertEqual(result['findings'][-1]['role'],'organization-quotation')
        self.assertEqual(check('<p>ORBIT сообщает: «Сохраните резервную копию».</p>',author='ORBIT')['status'],'no-explicit-residue')

    def test_removed_quote_does_not_reject_current_prose(self):
        body='<p>«Сохраните копию, — сказал Иван Петров».</p>'
        self.assertEqual(check(body,raw='Автор объясняет свой подход.')['status'],'no-explicit-residue')

    def test_simulations_negations_and_conditionals_remain_controls(self):
        for body in [
            '<p>Представим диалог: «Сохраните копию, — сказал Иван Петров».</p>',
            '<p>Условный диалог:</p><p>«Сохраните копию, — сказал Иван Петров».</p>',
            '<p>Иван Петров не пояснил: «Сохраните копию».</p>',
            '<p>Иван Петров пояснил бы: «Сохраните копию».</p>',
            '<p>«Сохраните копию, — не сказал Иван Петров».</p>',
            '<p>«Сохраните копию, — сказал бы Иван Петров».</p>']:
            with self.subTest(body=body):self.assertEqual(check(body)['status'],'no-explicit-residue')

    def test_real_speakers_own_conditional_does_not_make_speech_simulated(self):
        result=check('<p>«Представим другую систему, — сказал Иван Петров. — Если бы она работала».</p>')
        self.assertEqual(result['status'],'explicit-residue')

    def test_code_ui_titles_and_indirect_speech_do_not_establish_a_credit(self):
        for body in [
            '<pre>«Сохраните копию, — сказал Иван Петров».</pre>',
            '<p><code>«Сохраните копию, — сказал Иван Петров».</code></p>',
            '<nav>«Сохраните копию, — сказал Иван Петров».</nav>',
            '<p>Нажмите кнопку «Сохранить копию».</p>',
            '<p>Иван Петров пояснил название книги «Копия системы».</p>',
            '<p>Иван Петров пояснил, что следует сохранить копию.</p>',
            '<p>ORBIT пишет об устройстве с названием «Копия системы».</p>']:
            with self.subTest(body=body):self.assertEqual(check(body)['status'],'no-explicit-residue')

    def test_duplicated_source_quote_cannot_bind_by_text_alone(self):
        body='<p>«Сохраните копию, — сказал Иван Петров».</p>'*2
        self.assertEqual(check(body)['status'],'no-explicit-residue')

    def test_previous_findings_not_duplicated_or_weakened(self):
        body='<p>Иван Петров сказал: «Сохраните резервную копию».</p>'
        source=page(body);raw=html.fromstring(body).text_content()
        old=previous(source,URL,extracted_raw=raw,author='Мария Орлова')
        new=review(source,URL,extracted_raw=raw,author='Мария Орлова')
        self.assertEqual(new,old|dict(policy=POLICY))
        self.assertEqual(len(new['findings']),1)

    def test_intercalated_speech_is_new_and_v2_stays_frozen(self):
        body='<p>«Сохраните копию, — сказал Иван Петров. — Закройте окно».</p>'
        source=page(body);raw=html.fromstring(body).text_content()
        self.assertEqual(previous(source,URL,extracted_raw=raw,author='Мария Орлова')['status'],'no-explicit-residue')
        self.assertEqual(review(source,URL,extracted_raw=raw,author='Мария Орлова')['status'],'explicit-residue')

    def test_empty_and_unbound_source_preserve_non_applicability(self):
        result=review('',URL,extracted_raw='')
        self.assertEqual(result['status'],'not-applicable')
        self.assertFalse(result['admitted'])


if __name__=='__main__':unittest.main()
