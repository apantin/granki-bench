"""Подписи старой entry__image: точная вставка между сохранёнными абзацами."""
import re
from urllib.parse import urlsplit

from lxml import html

from .caption_layouts import extract as previous, VERSION as PARENT, RECOVERY_FLAGS as PARENT_FLAGS
from .article_captions import only_added_captions, service_credit, MEDIA_CREDIT
from .caption_credits import only_removed
from .quoted_captions import INLINE, EXCLUDED, visible_inline
from .text_tables import safe
from ..cleaning import CleanText, typography
from ..html_structure import decode

VERSION = 'clean-v55-legacy-snob-captions-candidate'
RECOVERY_FLAGS = (*PARENT_FLAGS, 'unresolved_caption_layout_recovery')


def classes(node):
    return set(node.get('class', '').split())


def text(node):
    return ' '.join(node.text_content().split())


def legacy_main(tree, url):
    if (urlsplit(url).hostname or '').removeprefix('www.') != 'snob.ru':
        return None
    mains = tree.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," entry__text ")]')
    if len(mains) != 1:
        return None
    main = mains[0]
    parent = main.getparent()
    chain = [main, *main.iterancestors()]
    if (parent is None or parent.tag != 'article' or 'entry__body' not in classes(parent)
            or 'text' not in classes(main)
            or not any('entry' in classes(n) for n in chain)
            or any(n.tag in EXCLUDED | {'blockquote', 'q', 'cite'} or not safe(n)
                   or n.get('style') or n.get('hidden') is not None
                   or n.get('aria-hidden', '').lower() == 'true' for n in chain)):
        return None
    declared = main.get('data-io-article-url')
    if declared:
        try:
            target = urlsplit(declared if '://' in declared else 'https://' + declared)
            default_port = {'https': 443, 'http': 80}.get(target.scheme)
            if default_port is None or target.port not in {None, default_port}:
                return None
        except ValueError:
            return None
        actual = urlsplit(url)
        if ((target.hostname or '').removeprefix('www.') != (actual.hostname or '').removeprefix('www.')
                or target.path.rstrip('/') != actual.path.rstrip('/')
                or target.username or target.password or target.query or target.fragment):
            return None
    return main


def caption_parts(figure, main):
    """Только отдельные описание/фотокредит в первичной области, без скрытия."""
    if (figure.getparent() is not main or figure.tag != 'figure'
            or 'entry__image' not in classes(figure)
            or classes(figure) - {'entry__image', 'entry__image_center'}
            or [n.tag for n in figure] != ['img', 'figcaption']
            or (figure.text or '').strip() or any((n.tail or '').strip() for n in figure)):
        return None
    image, caption = figure
    if (list(image) or not safe(image) or image.get('style') or image.get('hidden') is not None
            or image.get('aria-hidden', '').lower() == 'true'
            or not safe(figure) or figure.get('style') or figure.get('hidden') is not None
            or figure.get('aria-hidden', '').lower() == 'true'
            or not safe(caption) or caption.get('style') or caption.get('hidden') is not None
            or caption.get('aria-hidden', '').lower() == 'true'
            or (caption.text or '').strip() or len(caption) != 2):
        return None
    description, credit = caption
    if (description.tag != 'span' or credit.tag != 'span'
            or classes(description) != {'entry__image__description'}
            or classes(credit) != {'entry__image__source'}
            or any((n.tail or '').strip() for n in caption)
            or not visible_inline(description, main)):
        return None
    # __source здесь — проверенная роль фотокредита; вложенный span.author
    # не становится основной подписью статьи. cite/itemprop=author не разрешены.
    for node in credit.iter():
        if (node.tag not in INLINE or node.get('cite') or node.get('itemprop')
                or node.get('style') or node.get('hidden') is not None
                or node.get('aria-hidden', '').lower() == 'true'
                or any(k.lower().startswith('on') for k in node.attrib)):
            return None
    value, source = text(description), text(credit)
    named_credit = credit.xpath('./span[@class="author"]')
    explicit_named_credit = (len(credit) == len(named_credit) == 1
                             and not (credit.text or '').strip()
                             and not (named_credit[0].tail or '').strip()
                             and text(named_credit[0]) == source)
    if (not value or service_credit(value)
            or source and not (MEDIA_CREDIT.match(source) or explicit_named_credit)):
        return None
    return value, source


def pattern(value):
    return re.compile(r'\s+'.join(re.escape(t) for t in value.split()))


def gap_edit(value, left, right, labels):
    """Единственные полные соседние абзацы, между ними только эти подписи."""
    starts = list(pattern(left).finditer(value))
    ends = list(pattern(right).finditer(value)) if right is not None else []
    end = ends[0].start() if len(ends) == 1 else len(value)
    if len(starts) != 1 or right is not None and len(ends) != 1 or starts[0].end() > end:
        raise ValueError('ambiguous-caption-anchors')
    start = starts[0].end()
    gap = value[start:end]
    cursor = 0
    existing, added, removed = [], [], []
    for label, credit in labels:
        cursor += len(gap[cursor:]) - len(gap[cursor:].lstrip())
        match = pattern(label).match(gap, cursor)
        if match:
            existing.append(label)
            cursor = match.end()
        else:
            added.append(label)
        cursor += len(gap[cursor:]) - len(gap[cursor:].lstrip())
        match = pattern(credit).match(gap, cursor) if credit else None
        if match:
            removed.append(credit)
            cursor = match.end()
    if gap[cursor:].strip():
        raise ValueError('unrecognized-text-between-caption-anchors')
    def wrap(rows):
        if not rows:
            return '\n' if right is None else '\n\n'
        return '\n\n' + '\n\n'.join(rows) + ('\n' if right is None else '\n\n')
    return start, end, wrap(existing), wrap([x[0] for x in labels]), added, removed


def splice(value, edits, stage):
    end = len(value)
    for edit in sorted(edits, reverse=True):
        start, stop = edit[:2]
        if stop > end:
            raise ValueError('overlapping-caption-anchors')
        value = value[:start] + edit[stage] + value[stop:]
        end = start
    return value


def header_anchor(main):
    """Начальная подпись — после единственного опубликованного заголовка."""
    entry = next(n for n in main.iterancestors() if 'entry' in classes(n))
    headings = entry.xpath('.//h1')
    if len(headings) != 1 or not text(headings[0]) or (main.text or '').strip():
        raise ValueError('ambiguous-published-caption-header')
    order = list(entry.iter())
    if order.index(headings[0]) > order.index(main):
        raise ValueError('caption-header-after-body')
    return '# ' + text(headings[0])


def recover(content, url, before, metadata):
    """Входной кэш v54 и исходник удостоверяет вызывающий код."""
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Подписи старой вёрстки требуют результата v54')
    counts = dict(clean_version=VERSION, restored_legacy_snob_captions=0,
                  removed_legacy_snob_credits=0, legacy_snob_caption_layout_notes=0,
                  unresolved_legacy_snob_caption_recovery=0)
    if ((urlsplit(url).hostname or '').removeprefix('www.') != 'snob.ru'
            or metadata.get('extraction_method') != 'trafilatura-inline-fallback'
            or any(metadata.get(k) for k in RECOVERY_FLAGS)):
        return before, metadata | counts
    tree = html.fromstring(decode(content))
    figures = tree.xpath('//figure[contains(concat(" ",normalize-space(@class)," ")," entry__image ")][figcaption]')
    if not figures:
        return before, metadata | counts
    main = legacy_main(tree, url)
    if main is None:
        return before, metadata | counts | dict(legacy_snob_caption_layout_notes=len(figures),
                                                unresolved_legacy_snob_caption_recovery=len(figures))
    raw_edits, norm_edits, additions, removals = [], [], [], []
    selected = main.xpath('./figure[contains(concat(" ",normalize-space(@class)," ")," entry__image ")]'
                          '[figcaption/span[contains(concat(" ",normalize-space(@class)," "),'
                          '" entry__image__description ") and normalize-space()]]')
    seen = set()
    try:
        for figure in selected:
            if figure in seen:
                continue
            group = [figure]
            following = figure.getnext()
            while following is not None and following.tag == 'figure':
                group.append(following)
                following = following.getnext()
            preceding = figure.getprevious()
            if (preceding is not None and (preceding.tag != 'p' or not visible_inline(preceding, main))
                    or following is not None and (following.tag != 'p' or not visible_inline(following, main))):
                raise ValueError('missing-caption-neighbours')
            left = text(preceding) if preceding is not None else header_anchor(main)
            right = text(following) if following is not None else None
            labels = [caption_parts(node, main) for node in group]
            if any(label is None for label in labels):
                raise ValueError('unsupported-caption-layout')
            seen.update(group)
            raw = gap_edit(before.raw, left, right, labels)
            norm = gap_edit(before.norm, typography(left), typography(right) if right is not None else None,
                            [(typography(a), typography(b)) for a, b in labels])
            if len(raw[4]) != len(norm[4]) or len(raw[5]) != len(norm[5]):
                raise ValueError('different-raw-normalized-caption-state')
            if raw[4] or raw[5]:
                raw_edits.append(raw)
                norm_edits.append(norm)
                additions.extend(raw[4])
                removals.extend(raw[5])
        if not raw_edits:
            return before, metadata | counts
        intermediate_raw, intermediate_norm = splice(before.raw, raw_edits, 2), splice(before.norm, norm_edits, 2)
        after = CleanText(splice(before.raw, raw_edits, 3), splice(before.norm, norm_edits, 3), before.code_blocks)
        if (not only_removed(before.raw, intermediate_raw, removals)
                or not only_removed(before.norm, intermediate_norm, [typography(x) for x in removals])
                or not only_added_captions(intermediate_raw, after.raw, additions)
                or not only_added_captions(intermediate_norm, after.norm, [typography(x) for x in additions])):
            raise ValueError('caption-difference-proof-failed')
    except ValueError as exc:
        return before, metadata | counts | dict(legacy_snob_caption_layout_notes=len(selected),
                                                unresolved_legacy_snob_caption_recovery=len(selected),
                                                legacy_snob_caption_recovery_reason=str(exc))
    return after, metadata | counts | dict(restored_legacy_snob_captions=len(additions),
                                          removed_legacy_snob_credits=len(removals))


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *previous(content, url))
