"""Точные кандидаты удаления оборота с годом; смысловой допуск всегда отдельно."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import re

VERSION = 'date-adjunct-v1'
DATE = re.compile(r'(?<!\w)в[ \t]+((?:1[89]|20)[0-9]{2})[ \t]+году(?![\w-])')
YEAR = re.compile(r'(?<![0-9])(?:1[89]|20)[0-9]{2}(?![0-9])')
FOCUS = frozenset({'не', 'только', 'лишь', 'именно', 'ещё', 'еще', 'уже',
                   'раньше', 'позже', 'начиная', 'вплоть', 'снова'})


@dataclass(frozen=True)
class DateCandidate:
    source_sha256: str
    date_start: int
    date_end: int
    remove_start: int
    remove_end: int
    year: str
    risks: tuple[str, ...]


@dataclass(frozen=True)
class DateProposal:
    text: str
    candidate: DateCandidate

    @property
    def version(self) -> str:
        return VERSION

    @property
    def needs_semantic_review(self) -> bool:
        return True


def _previous_word(text: str, position: int) -> str:
    end = position
    while end and text[end - 1] in ' \t':
        end -= 1
    start = end
    while start and (text[start - 1].isalnum() or text[start - 1] == '_'):
        start -= 1
    return text[start:end].casefold()


def date_candidates(text: str) -> tuple[DateCandidate, ...]:
    """Найти строчное «в YYYY году»; риски не являются оценкой качества."""
    checksum = hashlib.sha256(text.encode()).hexdigest()
    years = Counter(YEAR.findall(text))
    candidates = []
    for match in DATE.finditer(text):
        start, end = match.span()
        left, right = start, end
        if right < len(text) and text[right] in ' \t':
            while right < len(text) and text[right] in ' \t':
                right += 1
        else:
            while left and text[left - 1] in ' \t':
                left -= 1
        previous = _previous_word(text, start)
        risks = []
        if previous == 'чем':
            risks.append('comparison-prefix')
        elif previous in FOCUS:
            risks.append('focus-prefix')
        if text[end:].lstrip(' \t').startswith(','):
            risks.append('following-comma')
        if text[:start].rstrip(' \t').endswith('(') or text[end:].lstrip(' \t').startswith(')'):
            risks.append('parenthesis')
        if years[match[1]] > 1:
            risks.append('repeated-year')
        candidates.append(DateCandidate(checksum, start, end, left, right,
                                        match[1], tuple(risks)))
    return tuple(candidates)


def propose_date_removal(text: str, candidate: DateCandidate) -> DateProposal:
    """Удалить ровно один проверяемый диапазон, сохранив остальной текст буквально.

    Совпадение формы и отсутствие флагов не дают смыслового допуска.
    Кандидат связан с полным переданным входом, не только с удаляемой датой.
    """
    if not isinstance(candidate, DateCandidate) or candidate not in date_candidates(text):
        raise ValueError('Кандидат устарел или не соответствует входному тексту')
    return DateProposal(text[:candidate.remove_start] + text[candidate.remove_end:], candidate)
