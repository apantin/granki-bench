"""Подпись изображения в проверенной таблице раскладки остаётся содержанием."""
from lxml import etree, html

from .residual_roles_v7 import review as previous
from .html_structure import decode
from .candidates.caption_tables import caption_grid, primary_scope

POLICY = 'article-residual-roles-v8'


def review(content, url, *, extracted_raw, author=''):
    result = previous(content, url, extracted_raw=extracted_raw, author=author)
    if not any(f['role'] == 'image-caption-residue' for f in result['findings']):
        return result | dict(policy=POLICY)
    tree = html.fromstring(decode(content))
    main, _ = primary_scope(tree, url)
    allowed = {node for table in main.xpath('.//table[.//figcaption]')
               for node in caption_grid(table, main) or []} if main is not None else set()
    findings = []
    for finding in result['findings']:
        nodes = []
        if finding['role'] == 'image-caption-residue' and finding.get('source_xpath'):
            try:
                nodes = tree.xpath(finding['source_xpath'])
            except etree.XPathError:
                pass
        caption = (isinstance(nodes, list) and len(nodes) == 1
                   and isinstance(nodes[0], etree._Element) and nodes[0] in allowed)
        findings.append(finding | dict(role='caption-content', decision='informational',
                                       previous_role=finding['role'], previous_decision=finding['decision'])
                        if caption else dict(finding))
    blocking = [f for f in findings if f['decision'] != 'informational']
    status = ('explicit-residue' if any(f['decision'] == 'reject' for f in blocking)
              else 'review-required' if blocking else
              'not-applicable' if result['status'] == 'not-applicable' else 'no-explicit-residue')
    return result | dict(policy=POLICY, status=status, findings=findings, admitted=False)
