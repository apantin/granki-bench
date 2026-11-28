"""Явные роли, оставшиеся в raw; исходная картинка/цитата сама не даёт отказа."""
import re
from urllib.parse import urlsplit

from lxml import html

from .html_structure import choose_editorial_main, choose_main, decode
from .publication_body import bind

POLICY = 'explicit-residual-roles-v1'
BLOCKED = {'pre', 'code', 'aside', 'nav', 'script', 'style'}
INLINE = {'a', 'b', 'strong', 'em', 'i', 'span', 'small', 'br', 'cite'}
WORD = r'[A-ZА-ЯЁ][a-zа-яё]+(?:[-\u2019\u0027][A-ZА-ЯЁ]?[a-zа-яё]+)?'
PERSON = rf'{WORD}(?:\s+(?:де|ван|фон))?\s+{WORD}(?:\s+{WORD})?'
NAME = re.compile(PERSON)
SIGNED = re.compile(rf'^[«“"](?P<quote>.+)[»”"]\s*[.,;—–-]*\s*(?P<credit>{PERSON})$', re.S)
CAPTION = re.compile(r'^(?:Рис(?:унок|\.)\s*\d+\s*[—–:-]|Источник\s*(?::|https?://|www\.))', re.I)
EXAMPLE = re.compile(r'\b(?:пример|представим|вымышленн\w*|гипотетическ\w*|условн\w*\s+диалог)\b', re.I)


def normalized(value):
    """Только сопоставление: пробелы/soft-hyphen/типографика, без правки raw."""
    value = value.replace('\u00ad', '').translate(str.maketrans({'–': '-', '—': '-', '‑': '-', '“': '"', '”': '"', '«': '"', '»': '"'}))
    return ' '.join(re.findall(r'\w+|[^\w\s]', value.casefold()))


def text(node):
    return ' '.join(node.text_content().split())


def active(node, main):
    return (node is main or main in node.iterancestors()) and not any(
        n.tag in BLOCKED for n in [node, *node.iterancestors()] if isinstance(n.tag, str))


def styled(node, rule):
    style = node.get('style', '').replace(' ', '').casefold()
    if rule == 'right':
        return 'text-align:right' in style
    if 'font-style:italic' in style or node.tag in {'i', 'em'}:
        return True
    return (not (node.text or '').strip() and len(node) == 1 and node[0].tag in {'i', 'em'}
            and not (node[0].tail or '').strip())


def previous_block(node):
    for sibling in node.itersiblings(preceding=True):
        if (sibling.tail or '').strip():
            return None
        if not isinstance(sibling.tag, str):
            continue
        if sibling.tag == 'br' and not text(sibling):
            continue
        return sibling
    return None


def follows_image(node):
    previous = previous_block(node)
    return previous is not None and (previous.tag == 'img' or (
        previous.tag in {'a', 'picture'} and len(previous.xpath('.//img')) == 1 and not text(previous)))


def example_context(node):
    previous = previous_block(node)
    return previous is not None and bool(EXAMPLE.search(text(previous)))


def line_text(node):
    if not isinstance(node.tag, str):
        return ''
    if node.tag == 'br':
        return '\n'
    return (node.text or '') + ''.join(line_text(child) + (child.tail or '') for child in node)


def same_author(credit, author):
    if normalized(credit) == normalized(author):
        return True
    words = lambda value: re.findall(r'[^\W\d_]+', value.casefold())
    a, c = words(author), words(credit)
    return (len(a) >= 2 and len(c) >= 2 and a[-1] == c[-1]
            and (a[0] == c[0] or len(a[0]) == 1 and c[0].startswith(a[0])))


def review(content, url, *, extracted_raw, author=''):
    result = dict(policy=POLICY, status='not-applicable', findings=[], admitted=False)
    decoded = decode(content)
    if not decoded.strip():
        return result
    tree = html.fromstring(decoded); host = (urlsplit(url).hostname or '').removeprefix('www.')
    publication = bind(tree, host)
    if publication is not None:
        main = publication['main']
    else:
        main, _ = choose_main(tree, host)
        if main is None:
            main, _ = choose_editorial_main(tree, host)
    if main is None:
        return result
    raw = normalized(extracted_raw)
    lines = {normalized(re.sub(r'^#{1,6}\s+', '', line.strip())) for line in extracted_raw.splitlines() if line.strip()}
    source = normalized(' '.join(main.itertext())); found = {}

    def remaining_quote(fragment):
        value = normalized(fragment)
        return bool(value) and (' '+value+' ') in (' '+raw+' ') and (' '+source+' ').count(' '+value+' ') == 1

    def add(node, role, *, credit=None):
        if credit is not None and same_author(credit, author):
            return
        decision = 'hold' if credit is not None and not author else 'reject'
        path = tree.getroottree().getpath(node)
        found[role, path] = dict(role=role, source_xpath=path, decision=decision)

    for node in main.iter():
        if not isinstance(node.tag, str) or not active(node, main):
            continue
        value = text(node); tokenized = normalized(value)
        caption = (node.tag == 'figcaption' or (node.tag in {'i', 'em', 'small', 'p'}
                   and CAPTION.match(value) and follows_image(node)))
        if caption and tokenized and tokenized in lines and source.count(tokenized) == 1:
            add(node, 'image-caption-residue')
        if node.tag not in {'p', 'blockquote'} or any(n.tag not in INLINE for n in node.iterdescendants() if isinstance(n.tag, str)):
            continue
        if example_context(node):
            continue
        # Сам blockquote не доказывает чужого авторства: нужна явная подпись.
        match = SIGNED.fullmatch(value)
        if node.tag == 'blockquote' and match and remaining_quote(match['quote']):
            add(node, 'signed-quote-residue', credit=match['credit'])
        # Два одинаково оформленных абзаца: цитата, затем отдельная подпись.
        if node.tag == 'p' and NAME.fullmatch(value):
            quote = previous_block(node)
            if (quote is not None and quote.tag == 'p' and active(quote, main)
                    and any(styled(quote, rule) and styled(node, rule) for rule in ['right', 'italic'])
                    and not example_context(quote)):
                quoted = re.fullmatch(r'[«“"](.+)[»”"]\s*[.,;]*', text(quote), re.S)
                if quoted and remaining_quote(quoted[1]):
                    add(quote, 'signed-quote-residue', credit=value)
        # Один целиком курсивный эпиграф, подпись на последней br-строке.
        if node.tag == 'p' and styled(node, 'italic'):
            parts = [part.strip() for part in line_text(node).splitlines() if part.strip()]
            if len(parts) >= 2 and NAME.fullmatch(parts[-1]) and remaining_quote(' '.join(parts[:-1])):
                add(node, 'signed-quote-residue', credit=parts[-1])
    findings = list(found.values())
    status = ('explicit-residue' if any(f['decision'] == 'reject' for f in findings)
              else 'review-required' if findings else 'no-explicit-residue')
    return result | dict(status=status, findings=findings)
