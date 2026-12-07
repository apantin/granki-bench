"""Ссылки на документы во врезках, включая a вокруг абзаца, поверх v50."""
import re
from urllib.parse import urljoin, urlsplit

from lxml import html

from .aside_citations import extract as previous, VERSION as PARENT, MARKER, ACTION, visible
from .article_captions import only_added_captions
from .keyboard_chords import repair_markup
from ..cleaning import typography
from ..html_structure import choose_main, choose_editorial_main, decode
from ..publication_body import bind

VERSION = 'clean-v51-document-references-candidate'
DOCUMENT = re.compile(r'\.(?:pdf|docx?|odt|rtf|xlsx?|ods|pptx?|odp)$', re.I)
PHOTO_CREDIT = re.compile(r'^(?:Фото(?:графия)?|Снимок|Иллюстрация|Изображение|'
                          r'Автор\s+(?:фото|фотографии|снимка|иллюстрации))\s*[:—–-]', re.I)


def reference_links(node, outer, url):
    """Внешняя HTTP(S)-ссылка либо файл документа на том же сайте.

    Нативная форма a > p равноправна p > a. Фрагменты и параметры допустимы:
    это адрес в исходнике, сетевые обращения не выполняются.
    """
    links = list(node.xpath('.//a[@href]'))
    for ancestor in node.iterancestors():
        if ancestor is outer:
            break
        if ancestor.tag == 'a' and ancestor.get('href'):
            links.append(ancestor)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    result = []
    for link in links:
        try:
            target = urlsplit(urljoin(url, link.get('href')))
            target.port  # Повреждённый адрес не разрешает восстановление.
            if (target.scheme in {'http', 'https'} and target.hostname
                    and not target.username and not target.password
                    and (target.hostname.removeprefix('www.') != host
                         or DOCUMENT.search(target.path))):
                result.append(link)
        except ValueError:
            continue
    return result


def recover(content, url, before, metadata):
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Восстановление ссылок на документы требует результата v50')
    counts = dict(clean_version=VERSION, preserved_document_references=0,
                  document_reference_layout_notes=0, unresolved_document_reference_recovery=0)
    if any(metadata.get(k) for k in ['unresolved_article_caption_recovery',
                                     'unresolved_quotation_caption_recovery',
                                     'unresolved_caption_credit_cleanup',
                                     'unresolved_aside_citation_recovery']):
        return before, metadata | counts
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host != 'journal.tinkoff.ru':
        return before, metadata | counts
    fixed, chords = repair_markup(decode(content))
    tree = html.fromstring(fixed)
    bound = bind(tree, host)
    if bound is not None:
        main, method = bound['main'], bound['method']
    else:
        main, method = choose_main(tree, host)
        if main is None:
            main, method = choose_editorial_main(tree, host)
    if main is None or method != metadata.get('extraction_method'):
        return before, metadata | counts | dict(document_reference_layout_notes=int(bool(tree.xpath('//aside//p'))))
    selected = {}
    groups = {}
    for node in main.xpath('.//p'):
        chain = list(node.iterancestors())
        chain = chain[:chain.index(main)]
        asides = [n for n in chain if n.tag == 'aside']
        value = ' '.join(node.text_content().split())
        # Числовые ссылки обрабатывает v50; повторно их не добавляем.
        if not asides or not value or MARKER.search(value):
            continue
        outer = asides[-1]
        if not reference_links(node, outer, url):
            continue
        # Цитатную врезку нельзя отделить от подписи её собеседника.
        speaker_context = outer.xpath('.//blockquote|.//cite|.//aside|.//*[@itemprop="author"]')
        if (not visible(node, main) or ACTION.search(value) or PHOTO_CREDIT.search(value)
                or speaker_context):
            counts['document_reference_layout_notes'] += 1
            continue
        selected[node] = value
        groups[outer] = None
    if not selected:
        return before, metadata | counts
    # V50 переносит числовые ссылки перед aside. Если перенести туда же новый
    # документ заранее, повторный v50 может поменять их взаимный порядок.
    # Собираем только сохраняемые ссылки каждого блока в нативном порядке.
    for outer in groups:
        replacement = html.Element('div')
        for node in outer.xpath('.//p'):
            value = ' '.join(node.text_content().split())
            numeric = MARKER.search(value) and visible(node, main) and not ACTION.search(value)
            if node in selected or numeric:
                paragraph = html.Element('p')
                paragraph.text = value
                replacement.append(paragraph)
        replacement.tail = outer.tail
        outer.getparent().replace(outer, replacement)
    restored = list(selected.values())
    after, new_metadata = previous(html.tostring(tree, encoding='unicode'), url)
    if (after.code_blocks != before.code_blocks
            or not only_added_captions(before.raw, after.raw, restored)
            or not only_added_captions(before.norm, after.norm, [typography(v) for v in restored])
            or any(new_metadata.get(k) != metadata.get(k)
                   for k in ['author', 'author_method', 'title', 'date', 'extraction_method'])):
        return before, metadata | counts | dict(unresolved_document_reference_recovery=len(restored))
    # Счётчики v50 относятся к тому же оригиналу и сохраняемым старым словам.
    # В промежуточном DOM ссылки уже собраны; повтор не выдаётся за их recovery.
    return after, metadata | counts | dict(preserved_document_references=len(restored),
                                           parent_metadata_reused=True,
                                           recovered_keyboard_chord_markup=chords)


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *previous(content, url))
