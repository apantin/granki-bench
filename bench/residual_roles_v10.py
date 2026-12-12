"""Буквальное описание из проверенной галереи не становится посторонней вставкой."""
from lxml import etree, html

from .residual_roles_v9 import review as previous
from .html_structure import decode
from .candidates.article_captions import service_credit, EMBEDDED_CREDIT
from .candidates.caption_tables import primary_scope
from .candidates.fotorama_captions import gallery, active, simple_gallery, labels, canonical

POLICY = 'article-residual-roles-v10'


def review(content, url, *, extracted_raw, author=''):
    result = previous(content, url, extracted_raw=extracted_raw, author=author)
    if not any(f['role'] == 'image-caption-residue' for f in result['findings']):
        return result | dict(policy=POLICY)
    tree = html.fromstring(decode(content))
    main, _ = primary_scope(tree, url)
    trusted = set()
    if main is not None:
        raw = canonical(extracted_raw)
        galleries = [n for n in main.iter() if isinstance(n.tag, str) and gallery(n)]
        candidates = set(galleries)
        for node in galleries:
            if candidates.intersection(node.iterancestors()) or not simple_gallery(node, main):
                continue
            try:
                captions = labels(node, main)
            except ValueError:
                continue
            trusted.update(canonical(value) for value in captions
                           if not service_credit(value) and not EMBEDDED_CREDIT.search(value)
                           and canonical(value) in raw)
    findings = []
    for finding in result['findings']:
        retained = False
        if trusted and finding['role'] == 'image-caption-residue' and finding.get('source_xpath'):
            try:
                nodes = tree.xpath(finding['source_xpath'])
            except etree.XPathError:
                nodes = []
            retained = (isinstance(nodes, list) and len(nodes) == 1
                        and getattr(nodes[0], 'tag', None) == 'figcaption'
                        and active(nodes[0], main)
                        and canonical(nodes[0].text_content()) in trusted)
        findings.append(finding | dict(role='caption-content', decision='informational',
                                       previous_role=finding['role'], previous_decision=finding['decision'])
                        if retained else dict(finding))
    blocking = [f for f in findings if f['decision'] != 'informational']
    status = ('explicit-residue' if any(f['decision'] == 'reject' for f in blocking)
              else 'review-required' if blocking else
              'not-applicable' if result['status'] == 'not-applicable' else 'no-explicit-residue')
    return result | dict(policy=POLICY, status=status, findings=findings, admitted=False)
