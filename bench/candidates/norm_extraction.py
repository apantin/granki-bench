"""Ремонт нативного HTML-анонса и конечного CMS-шаблона поверх v57."""
import re
from urllib.parse import urlsplit

from lxml import html

from .caption_tables import extract as previous, VERSION as PARENT
from .caption_credits import only_removed
from .figure_caption_normalization import PROTECTED
from .keyboard_chords import repair_markup
from .service_residue import following_is_empty
from .text_tables import safe
from ..cleaning import typography
from ..html_structure import decode, render
from ..publication_body import bind

VERSION = 'clean-v58-norm-extraction-candidate'
RECOVERY_FLAGS = ('unresolved_norm_extraction', 'unresolved_native_caption_repairs',
                  'unresolved_native_context_repairs', 'unresolved_native_service_repairs')
REPAIR_COUNTERS = ('decoded_primary_html_leads', 'deduplicated_decoded_leads',
                   'removed_terminal_author_shortcodes', 'separated_native_caption_credits',
                   'restored_native_image_captions', 'restored_native_image_links',
                   'restored_native_speaker_attributions', 'restored_mixed_illustration_captions',
                   'removed_native_feedback_lines', 'removed_native_course_cards',
                   'removed_native_photo_credits', 'removed_native_comment_actions',
                   'removed_native_bookmark_actions', 'trimmed_native_course_promotions',
                   'removed_native_sponsor_panels', 'removed_native_editorial_calls')
SHORTCODE = re.compile(r'''\[authors\s+(?:template|tempalte)\s*=\s*(["'])[A-Za-z0-9_-]+\1\s*\]''')
INLINE = {'span', 'strong', 'b', 'em', 'i', 'u', 'a', 'br'}
EXCLUDED = {'blockquote', 'q', 'cite', 'pre', 'code', 'table', 'figure',
            'aside', 'nav', 'footer', 'form', 'button', 'script', 'style', 'template'}


def own(node, main):
    chain = [node, *node.iterancestors()]
    if main not in chain:
        return False
    return all(isinstance(n.tag, str) and n.tag not in EXCLUDED and safe(n)
               and n.get('hidden') is None and n.get('aria-hidden', '').lower() != 'true'
               and not n.get('style') for n in chain[:chain.index(main) + 1])


def decoded_lead(node):
    """Только текстовое поле анонса с миниатюрой и одним абзацем; не HTML статьи."""
    if len(node) or not safe(node) or node.get('style') or node.get('hidden') is not None:
        return None
    if node.get('aria-hidden', '').lower() == 'true':
        return None
    value = (node.text or '').strip()
    if not value.startswith('<p>'):
        return None
    fragment = html.fragment_fromstring(value, create_parent='div')
    if (len(fragment) != 2 or [n.tag for n in fragment] != ['p', 'p']
            or (fragment.text or '').strip() or any((n.tail or '').strip() for n in fragment)):
        return None
    picture, text = fragment
    if (len(picture) != 1 or picture[0].tag != 'img' or picture.text_content().strip()
            or (picture[0].tail or '').strip() or picture[0].get('alt', '').strip()
            or picture[0].get('title', '').strip()):
        return None
    try:
        target = urlsplit(picture[0].get('src', ''))
    except ValueError:
        return None
    if (target.scheme or target.netloc or not target.path.startswith('/media/uploads/')
            or target.query or target.fragment or not target.path.endswith(('.jpg', '.png', '.jpeg'))):
        return None
    if (not text.text_content().strip()
            or any(not safe(n) or n.get('style') or n.get('hidden') is not None
                   or n.get('aria-hidden', '').lower() == 'true'
                   or n.tag not in INLINE | {'div', 'p', 'img'} for n in fragment.iter())
            or any(n.tag not in INLINE for n in text.iterdescendants())
            or any(n.tag in {'a', 'br'} for n in text.iterdescendants())):
        return None
    return text


def canonical(value):
    return ' '.join(typography(value).replace('\u00ad', '').split())


def terminal(node, main):
    while node is not main:
        if node is None or (node.tail or '').strip() or not following_is_empty(node):
            return False
        node = node.getparent()
    return True


def trim_shortcode(main):
    """Отдельная конечная строка, включая br.tail; заключение p сохраняется."""
    for node in main.xpath('.//p'):
        if not own(node, main) or not terminal(node, main):
            continue
        label = ' '.join(node.text_content().split())
        if not len(node) and SHORTCODE.fullmatch(label):
            node.drop_tree()
            return label
        if len(node) and node[-1].tag == 'br' and not len(node[-1]) and safe(node[-1]):
            last = node[-1]
            label = (last.tail or '').strip()
            if (not (last.text or '').strip() and SHORTCODE.fullmatch(label)
                    and last.get('hidden') is None and not last.get('style')
                    and last.get('aria-hidden', '').lower() != 'true'):
                last.tail = None
                return label
    return None


def _recover_service(content, url, before, metadata):
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Ремонт извлечения требует результата v57')
    counts = dict(clean_version=VERSION, decoded_primary_html_leads=0,
                  deduplicated_decoded_leads=0, removed_terminal_author_shortcodes=0,
                  unresolved_norm_extraction=0)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host not in {'zavtra.ru', 'xakep.ru'}:
        return before, metadata | counts
    fixed, _ = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    bound = bind(tree, host)
    if bound is None or bound['method'] != metadata.get('extraction_method'):
        return before, metadata | counts
    main = bound['main']
    removed = None
    expected_raw = expected_norm = None
    if host == 'zavtra.ru' and bound['lead'] is not None:
        lead = bound['lead']
        decoded = decoded_lead(lead) if own(lead, main.getparent()) and own(main, main.getparent()) else None
        if decoded is None:
            return before, metadata | counts
        old = render(lead).strip()
        duplicate = any(own(p, main) and canonical(p.text_content()) == canonical(decoded.text_content())
                        for p in main.xpath('.//p'))
        replacement = render(decoded).strip()
        prefix = before.raw.split('\n\n', 1)[0] + '\n\n'
        norm_prefix = before.norm.split('\n\n', 1)[0] + '\n\n'
        norm_old = typography(old).replace('\u00ad', '')
        if (not before.raw.startswith(prefix + old + '\n\n')
                or not before.norm.startswith(norm_prefix + norm_old + '\n\n')):
            return before, metadata | counts | dict(unresolved_norm_extraction=1)
        rest = before.raw[len(prefix + old + '\n\n'):]
        norm_rest = before.norm[len(norm_prefix + norm_old + '\n\n'):]
        expected_raw = prefix + ('' if duplicate else replacement + '\n\n') + rest
        expected_norm = norm_prefix + ('' if duplicate else typography(replacement).replace('\u00ad', '') + '\n\n') + norm_rest
        lead.text = None
        if not duplicate:
            # Старая v19 удаляет анонс даже по вхождению в длинный абзац.
            # Сохраняем декодированный абзац перед телом и проверяем точные байты.
            main.insert(0, decoded)
        counts.update(decoded_primary_html_leads=1, deduplicated_decoded_leads=int(duplicate))
    elif host == 'xakep.ru':
        removed = trim_shortcode(main)
        if removed is None:
            return before, metadata | counts
        counts['removed_terminal_author_shortcodes'] = 1
    else:
        return before, metadata | counts
    after, fresh = previous(html.tostring(tree, encoding='unicode'), url)
    flags = {k for data in (metadata, fresh) for k in data if k.startswith('unresolved_')}
    valid = (after.code_blocks == before.code_blocks
             and all(fresh.get(k) == metadata.get(k) for k in PROTECTED)
             and all(fresh.get(k) == metadata.get(k) for k in flags))
    if removed is not None:
        valid = valid and only_removed(before.raw, after.raw, [removed]) and only_removed(
            before.norm, after.norm, [typography(removed).replace('\u00ad', '')])
    else:
        valid = valid and after.raw == expected_raw and after.norm == expected_norm
    if not valid:
        return before, metadata | counts | dict(decoded_primary_html_leads=0,
            deduplicated_decoded_leads=0, removed_terminal_author_shortcodes=0,
            unresolved_norm_extraction=1)
    return after, fresh | counts


def _extract_service(content: bytes | str, url: str = ''):
    return _recover_service(content, url, *previous(content, url))


def _recover_captions(content, url, before, metadata):
    """Подписи v58 из проверенного v57; привязку кэша к исходнику проверяет вызывающий."""
    from .native_caption_repairs import recover as repair_captions
    return repair_captions(content, url, *_recover_service(content, url, before, metadata),
                           extractor=_extract_service)


def _extract_captions(content: bytes | str, url: str = ''):
    return _recover_captions(content, url, *previous(content, url))


def _recover_context(content, url, before, metadata):
    """Контекст v58 из удостоверенного v57; преобразованный DOM проверяется заново."""
    from .native_context_repairs import recover as repair_context
    return repair_context(content, url, *_recover_captions(content, url, before, metadata),
                          extractor=_extract_captions)


def _extract_context(content: bytes | str, url: str = ''):
    return _recover_context(content, url, *previous(content, url))


def recover(content, url, before, metadata):
    """Полный v58 из удостоверенного v57; преобразованный DOM проверяется заново."""
    from .native_service_repairs import recover as repair_services
    return repair_services(content, url, *_recover_context(content, url, before, metadata),
                           extractor=_extract_context)


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *previous(content, url))
