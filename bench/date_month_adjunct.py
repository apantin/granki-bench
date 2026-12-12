"""Отдельная версия удаления «в мае YYYY года»; смысловой допуск обязателен.

Прежний date-adjunct-v1 не меняется. Риски диагностические: даже их
отсутствие не доказывает, что удаляется только календарная точность.
"""
from collections import Counter
from dataclasses import dataclass
import hashlib
import re

from .date_adjunct import DateCandidate, DateProposal, FOCUS, YEAR, _previous_word

VERSION = 'date-month-adjunct-v1'
DATE = re.compile(
    r'(?<!\w)в[ \t]+(?:январе|феврале|марте|апреле|мае|июне|июле|'
    r'августе|сентябре|октябре|ноябре|декабре)[ \t]+'
    r'((?:1[89]|20)[0-9]{2})[ \t]+года(?![\w-])')


@dataclass(frozen=True)
class MonthDateProposal(DateProposal):
    @property
    def version(self) -> str:
        return VERSION


def date_candidates(text: str) -> tuple[DateCandidate, ...]:
    checksum = hashlib.sha256(text.encode()).hexdigest()
    years = Counter(YEAR.findall(text))
    result = []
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
        result.append(DateCandidate(checksum, start, end, left, right, match[1], tuple(risks)))
    return tuple(result)


def propose_date_removal(text: str, candidate: DateCandidate) -> MonthDateProposal:
    if not isinstance(candidate, DateCandidate) or candidate not in date_candidates(text):
        raise ValueError('Кандидат устарел или не соответствует входному тексту и месячной форме')
    return MonthDateProposal(text[:candidate.remove_start] + text[candidate.remove_end:], candidate)
