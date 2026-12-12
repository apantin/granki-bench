"""Подтверждённые подписи сложных image-макетов остаются содержанием статьи."""
from lxml import etree, html

from .residual_roles_v8 import review as previous
from .html_structure import decode
from .candidates.article_captions import service_credit, EMBEDDED_CREDIT
from .candidates.body_completion import figure_caption, caption_credit, canonical, substantive, PAREN_CREDIT
from .candidates.caption_credits import DOMAIN
from .candidates.caption_tables import primary_scope
from .candidates.reviewed_body_repairs import credit_parts
from .candidates.native_caption_repairs import mixed_credit
from .candidates.linked_caption_credits import linked_tail

POLICY = 'article-residual-roles-v9'


def review(content, url, *, extracted_raw, author=''):
    result = previous(content, url, extracted_raw=extracted_raw, author=author)
    if not any(f['role'] == 'image-caption-residue' for f in result['findings']):
        return result | dict(policy=POLICY)
    tree = html.fromstring(decode(content))
    main, _ = primary_scope(tree, url)
    findings = []
    for finding in result['findings']:
        retained = False
        if main is not None and finding['role'] == 'image-caption-residue' and finding.get('source_xpath'):
            try:
                nodes = tree.xpath(finding['source_xpath'])
            except etree.XPathError:
                nodes = []
            if isinstance(nodes, list) and len(nodes) == 1 and getattr(nodes[0], 'tag', None) == 'figcaption':
                node = nodes[0]
                label = ' '.join(node.text_content().split())
                source = PAREN_CREDIT.fullmatch(label)
                retained = (figure_caption(node, main) and substantive(label)
                            and not service_credit(label) and not EMBEDDED_CREDIT.search(label)
                            and credit_parts(label) is None and mixed_credit(node, main) is None
                            and linked_tail(node, main, url) is None
                            and caption_credit(node, main) is None
                            and not (source and DOMAIN.fullmatch(source[3]))
                            and canonical(label) in canonical(extracted_raw))
        findings.append(finding | dict(role='caption-content', decision='informational',
                                       previous_role=finding['role'], previous_decision=finding['decision'])
                        if retained else dict(finding))
    blocking = [f for f in findings if f['decision'] != 'informational']
    status = ('explicit-residue' if any(f['decision'] == 'reject' for f in blocking)
              else 'review-required' if blocking else
              'not-applicable' if result['status'] == 'not-applicable' else 'no-explicit-residue')
    return result | dict(policy=POLICY, status=status, findings=findings, admitted=False)
