"""Цитаты — часть статьи; ранний отсев оставляет служебные/авторские дефекты.

Это проверка пригодности целой публикации. Она не устанавливает качество,
долю собственного вклада или пригодность для профиля индивидуального стиля.
Прежняя v3 и её результаты остаются неизменными.
"""
from .residual_roles_v3 import review as previous

POLICY = 'article-residual-roles-v4'
QUOTATION_ROLES = frozenset({
    'signed-quote-residue', 'attributed-quotation-residue',
    'cited-document-quotation', 'external-comment-quotation',
    'organization-quotation',
})


def reclassify(result):
    """Не превращать наличие цитаты в отказ; прочие роли не ослабляются."""
    findings = [finding | dict(decision='informational', previous_decision=finding['decision'])
                if finding['role'] in QUOTATION_ROLES else dict(finding)
                for finding in result['findings']]
    blocking = [f for f in findings if f['decision'] != 'informational']
    status = ('explicit-residue' if any(f['decision'] == 'reject' for f in blocking)
              else 'review-required' if blocking else
              'not-applicable' if result['status'] == 'not-applicable' else 'no-explicit-residue')
    return result | dict(policy=POLICY, status=status, findings=findings, admitted=False)


def review(content, url, *, extracted_raw, author=''):
    return reclassify(previous(content, url, extracted_raw=extracted_raw, author=author))
