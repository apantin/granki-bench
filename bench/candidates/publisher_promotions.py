"""Две явные издательские служебные формы поверх неизменной v51."""
import re
from urllib.parse import urljoin, urlsplit

from lxml import html

from .document_references import extract as previous, VERSION as PARENT, reference_links
from .aside_citations import EXCLUDED, SERVICE, INLINE, safe
from .caption_credits import only_removed
from .keyboard_chords import repair_markup
from ..cleaning import typography
from ..html_structure import choose_main, choose_editorial_main, decode
from ..publication_body import bind

VERSION = 'clean-v52-publisher-promotions-candidate'
BROKER = re.compile(r'Акции .+ в Тинькофф[ -]инвестициях', re.I)
CTA = re.compile(
    r'Если хотите первыми узнавать, сработала ли инвестидея, '
    r'подпишитесь на Т[—–-]Ж в «Телеграме»: '
    r'как только это станет известно, мы сообщим\.')
RECOVERY_FLAGS = ('unresolved_article_caption_recovery',
                  'unresolved_quotation_caption_recovery',
                  'unresolved_caption_credit_cleanup',
                  'unresolved_aside_citation_recovery',
                  'unresolved_document_reference_recovery')


def visible(node, main):
    """Обычный inline и nowrap-span; скрытые/неизвестные стили не допускаются."""
    chain = [node, *node.iterancestors()]
    chain = chain[:chain.index(main) + 1]

    def inline_style(n):
        value = n.get('style')
        return (not value or n.tag == 'span'
                and re.sub(r'\s+', '', value).rstrip(';').lower() == 'white-space:nowrap')

    return (all(n.tag not in EXCLUDED and safe(n) and not n.get('style')
                and n.get('hidden') is None and n.get('aria-hidden') != 'true'
                and not SERVICE.intersection(n.get('class', '').split())
                and not n.get('data-component-name') and n.get('role') != 'navigation'
                for n in chain)
            and all(n.tag in INLINE | {'sup', 'sub', 'br'} and safe(n) and inline_style(n)
                    and n.get('hidden') is None and n.get('aria-hidden') != 'true'
                    and not SERVICE.intersection(n.get('class', '').split())
                    for n in node.iterdescendants()))


def target(link, url, kind):
    try:
        value = urlsplit(urljoin(url, link.get('href', '')))
        value.port
        if (value.scheme not in {'http', 'https'} or not value.hostname
                or value.username or value.password):
            return False
        host = value.hostname.removeprefix('www.')
        if kind == 'broker':
            return host == 'tinkoff.ru' and re.fullmatch(r'/invest/stocks/[^/]+/?', value.path) is not None
        return host in {'t.me', 'telegram.me'} and value.path.rstrip('/') == '/investnique'
    except ValueError:
        return False


def publisher_notice(chain):
    panels = [n for n in chain if 'highlight' in (n.get('class') or '').split()]
    if not panels:
        return False
    panel = panels[0]
    if panel.xpath('.//blockquote|.//cite|.//q|.//*[@itemprop="author"]'):
        return False
    headings = [' '.join(n.text_content().split()) for n in panel.xpath('./h2|./h3')]
    return ('Без гарантий' in headings
            and any(re.fullmatch(r'Любим,\s*ценим,\s*Инвестредакция',
                                 ' '.join(n.text_content().split()))
                    for n in panel.xpath('./p')))


def promotions(main, url):
    """Только целые p в подтверждённой роли; речь/атрибуция цитат не трогаются."""
    result = []
    for node in main.xpath('.//p'):
        label = ' '.join(node.text_content().split())
        chain = list(node.iterancestors())
        chain = chain[:chain.index(main)]
        if (not visible(node, main)
                or node.xpath('.//blockquote|.//cite|.//q|.//*[@itemprop="author"]')
                or any(n.tag in {'blockquote', 'cite', 'q'} or n.get('itemprop') == 'author'
                       for n in chain)):
            continue
        asides = [n for n in chain if n.tag == 'aside']
        if BROKER.fullmatch(label) and asides:
            outer = asides[-1]
            if outer.xpath('.//blockquote|.//cite|.//q|.//aside|.//*[@itemprop="author"]'):
                continue
            if any(target(a, url, 'broker') for a in reference_links(node, outer, url)):
                result.append((node, label, 'broker'))
        elif CTA.fullmatch(label) and publisher_notice(chain):
            if any(target(a, url, 'cta') for a in node.xpath('.//a[@href]')):
                result.append((node, label, 'cta'))
    return result


def recover(content, url, before, metadata):
    if metadata.get('clean_version') != PARENT:
        raise ValueError('Удаление служебных вставок требует результата v51')
    counts = dict(clean_version=VERSION, removed_broker_navigation=0,
                  removed_publisher_subscription_calls=0,
                  unresolved_publisher_promotion_cleanup=0)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if host != 'journal.tinkoff.ru' or any(metadata.get(k) for k in RECOVERY_FLAGS):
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
        return before, metadata | counts
    original = ' '.join(before.raw.split())
    selected = [(n, label, kind) for n, label, kind in promotions(main, url) if label in original]
    if not selected:
        return before, metadata | counts
    for node, _, _ in selected:
        node.drop_tree()
    after, fresh = previous(html.tostring(tree, encoding='unicode'), url)
    removed = [label for _, label, _ in selected]
    brokers = sum(kind == 'broker' for _, _, kind in selected)
    # Эти брокерские p отобрала v51 как внешние ссылки. Счётчик сохранившихся
    # документов пересчитывается явно; прежняя v51 и её результат неизменны.
    references = metadata.get('preserved_document_references', 0) - brokers
    if (after.code_blocks != before.code_blocks or references < 0
            or fresh.get('preserved_document_references') != references
            or any(fresh.get(k) for k in RECOVERY_FLAGS)
            or not only_removed(before.raw, after.raw, removed)
            or not only_removed(before.norm, after.norm, [typography(v) for v in removed])
            or any(fresh.get(k) != metadata.get(k)
                   for k in ['author', 'author_method', 'title', 'date', 'extraction_method'])):
        return before, metadata | counts | dict(unresolved_publisher_promotion_cleanup=len(selected))
    return after, metadata | counts | dict(
        preserved_document_references=references, removed_broker_navigation=brokers,
        removed_publisher_subscription_calls=len(selected) - brokers,
        parent_metadata_reused=True, recovered_keyboard_chord_markup=chords)


def extract(content: bytes | str, url: str = ''):
    return recover(content, url, *previous(content, url))
