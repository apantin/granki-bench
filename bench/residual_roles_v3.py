"""Сохранившиеся реплики с внутренней подписью и внешним комментарием."""
import re
from urllib.parse import urlsplit

from lxml import html

from .html_structure import choose_editorial_main, choose_main, decode
from .publication_body import bind
from .residual_roles import normalized
from .residual_roles_v2 import (DESCRIPTOR, GAP, NAMED_OBJECT, PERSON, QUOTES,
    SIMULATED, SPEECH_INTRO, UNASSERTED, VERB, paragraphs, review as previous,
    same_author)

POLICY = 'explicit-residual-roles-v3'
SPEECH = rf'(?:{VERB}|(?i:пояснил[аи]?|поясняет))'
BEFORE = [re.compile(rf'(?P<name>{PERSON})\s+{SPEECH}\b(?P<bridge>{GAP})$'),
          re.compile(rf'\b{SPEECH}\b\s+{DESCRIPTOR}(?P<name>{PERSON})\s*[:,—–-]?\s*$')]
AFTER = re.compile(rf'^[\s,.;:—–-]*{SPEECH}\b\s+(?P<name>{PERSON})(?=\W|$)')
INTERNAL = re.compile(rf'[,;.!?]\s*[—–-]\s*{SPEECH}\s+(?P<name>{PERSON})\s*[,.!?]?\s*(?:[—–-]|$)')
UNNAMED = re.compile(rf'^[\s,.;:—–-]*{SPEECH}\s+(?i:в\s+(?:комментарии|интервью))\s+'
                     r'[^.!?\r\n]{1,100}?\s+(?i:топ-менеджер|представитель|аналитик|эксперт)\b')
ORG = r'(?<![\w-])[A-ZА-ЯЁ][A-ZА-ЯЁ0-9&.-]{1,}(?:\s+[A-ZА-ЯЁ][A-ZА-ЯЁ0-9&.-]{1,}){0,3}(?![\w-])'
ORG_BEFORE = [re.compile(rf'(?P<org>{ORG})\s+(?i:пишет|сообщает|заявляет)\s*:\s*$'),
              re.compile(rf'(?i:пишет|сообщает|заявляет)\s+(?P<org>{ORG})\s*:\s*$')]
UNASSERTED_SPEECH = re.compile(rf'\b(?:(?i:не)\s+{SPEECH}|{SPEECH}\s+(?i:бы))\b')


def own_credit(credit, author):
    return any(same_author(credit, value.strip()) for value in author.split(';') if value.strip())


def review(content, url, *, extracted_raw, author=''):
    result = previous(content, url, extracted_raw=extracted_raw, author=author) | dict(policy=POLICY)
    decoded = decode(content)
    if not decoded.strip():
        return result
    tree = html.fromstring(decoded)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    publication = bind(tree, host)
    if publication is not None:
        main = publication['main']
    else:
        main, _ = choose_main(tree, host)
        if main is None:
            main, _ = choose_editorial_main(tree, host)
    if main is None:
        return result
    blocks = paragraphs(main)
    source = ' ' + normalized(' '.join(blocks)) + ' '
    raw = ' ' + normalized(extracted_raw) + ' '
    findings = list(result['findings'])
    known = {(f.get('paragraph'), f.get('quote_start'), f.get('quote_end')) for f in findings}
    path = tree.getroottree().getpath(main)
    for index, block in enumerate(blocks):
        for match in QUOTES.finditer(block):
            quote = next(v for v in match.groups() if v is not None)
            tokenized = normalized(quote)
            position = (index, match.start(), match.end())
            if (position in known or not tokenized or ' '+tokenized+' ' not in raw
                    or source.count(' '+tokenized+' ') != 1):
                continue
            prefix, suffix = block[:match.start()], block[match.end():]
            context = prefix+' '+suffix
            if (NAMED_OBJECT.search(prefix) or SIMULATED.search(context)
                    or UNASSERTED.search(context) or UNASSERTED_SPEECH.search(context)
                    or index and SIMULATED.search(blocks[index-1])):
                continue
            credit = None
            for pattern, value in [(pat, prefix) for pat in BEFORE] + [(AFTER, suffix), (INTERNAL, quote)]:
                bound = pattern.search(value)
                if bound:
                    bridge = bound.groupdict().get('bridge')
                    if bridge is not None and not (SPEECH_INTRO.fullmatch(bridge)
                            or bridge.rstrip().endswith(':') and not re.search(r'[,;]', bridge)):
                        continue
                    credit = bound['name']
                    break
            if credit:
                if own_credit(credit, author):
                    continue
                role, decision = 'attributed-quotation-residue', 'reject' if author.strip() else 'hold'
            elif UNNAMED.search(suffix):
                # Профессия и название издания не устанавливают личность комментатора.
                role, decision = 'external-comment-quotation', 'hold'
            else:
                org = next((found['org'] for pattern in ORG_BEFORE
                            if (found := pattern.search(prefix))), None)
                if not org or any(normalized(org) == normalized(v) for v in author.split(';')):
                    continue
                role, decision = 'organization-quotation', 'hold'
            findings.append(dict(role=role, source_xpath=path, paragraph=index,
                                 quote_start=match.start(), quote_end=match.end(), decision=decision))
    status = ('explicit-residue' if any(f['decision'] == 'reject' for f in findings)
              else 'review-required' if findings else result['status'])
    return result | dict(status=status, findings=findings)
