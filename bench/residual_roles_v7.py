"""Узкий видимый WordPress-макет не делает содержательную подпись служебной."""
from lxml import etree, html

from .residual_roles_v6 import review as previous
from .html_structure import decode
from .candidates.article_captions import service_credit, EMBEDDED_CREDIT
from .candidates.caption_layouts import caption_layout

POLICY = 'article-residual-roles-v7'


def review(content, url, *, extracted_raw, author=''):
    result = previous(content, url, extracted_raw=extracted_raw, author=author)
    if not any(f['role'] == 'image-caption-residue' for f in result['findings']):
        return result | dict(policy=POLICY)
    tree = html.fromstring(decode(content))
    findings = []
    for finding in result['findings']:
        caption = False
        if finding['role'] == 'image-caption-residue' and finding.get('source_xpath'):
            try:
                nodes = tree.xpath(finding['source_xpath'])
            except etree.XPathError:
                nodes = []
            if len(nodes) == 1 and getattr(nodes[0], 'tag', None) == 'figcaption':
                node = nodes[0]
                value = ' '.join(node.text_content().split())
                caption = (caption_layout(node, tree) is not None and not service_credit(value)
                           and not EMBEDDED_CREDIT.search(value))
        findings.append(finding | dict(role='caption-content', decision='informational',
                                       previous_role=finding['role'], previous_decision=finding['decision'])
                        if caption else dict(finding))
    blocking = [f for f in findings if f['decision'] != 'informational']
    status = ('explicit-residue' if any(f['decision'] == 'reject' for f in blocking)
              else 'review-required' if blocking else
              'not-applicable' if result['status'] == 'not-applicable' else 'no-explicit-residue')
    return result | dict(policy=POLICY, status=status, findings=findings, admitted=False)
