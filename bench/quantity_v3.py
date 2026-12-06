"""Числовая порча с полными формами единиц; прежние версии неизменны."""
from __future__ import annotations

import random
import re

from .corruptions import DOSES, QUANTITY_UNITS, Mutation, quantity_form

VERSION = 'quantity-v3-full-units'
EXTRA_UNITS = (
    'секунд недель суток долларов километров сантиметров миллиметров '
    'граммов килограммов тонн литров байтов килобайтов мегабайтов гигабайтов '
    'слов букв строк страниц символов предложений абзацев сообщений файлов '
    'документов статей книг запросов раз шагов штук единиц установок шаблонов '
    'тысяч миллионов миллиардов'
).split()
QUANTITY_PATTERN = re.compile(
    r'\b\d+(?=[ \u00a0](?:'
    + '|'.join(sorted(set(QUANTITY_UNITS.split('|') + EXTRA_UNITS), key=lambda s: (-len(s), s)))
    + r')\b)'
)


def mutate_quantity_v3(text: str, dose: str, seed: int) -> Mutation:
    """Заменить числа перед полными единицами при явном локальном управлении."""
    if dose not in DOSES:
        raise ValueError('Неизвестная доза')
    candidates = []
    for match in QUANTITY_PATTERN.finditer(text):
        if int(match[0]) == 0:
            continue
        form = quantity_form(text, match.start())
        if form:
            candidates.append((match, form))
    count = min(len(candidates), max(1, round(len(candidates) * min(1, DOSES[dose] * 10))))
    chosen = random.Random(seed).sample(candidates, count)
    result = text
    for match, form in sorted(chosen, key=lambda item: item[0].start(), reverse=True):
        result = result[:match.start()] + form + result[match.end():]
    return Mutation(
        result, len(chosen), len(candidates), 'specificity', dose, seed, version=VERSION,
        reason=('explicit-local-governor-full-unit; semantic-and-human-validation-pending'
                if chosen else 'unsupported-context-or-no-count'),
    )
