"""Дополнительные факты только из однозначно связанной первичной шапки."""
import re

from . import publication_context as previous
from ..publication_body import has, unique

POLICY = 'bound-primary-context-v2'
QUESTION = re.compile(r'вопрос (?:читателя|читательницы|читателей) т[—–-]ж', re.I)


def header_lead(tree, main, title, host):
    lead = previous.header_lead(tree, main, title, host)
    if lead is not None or host != 'kontur.ru':
        return lead
    if main is None or title is None or unique(tree.xpath('//h1')) is not title:
        return None
    header = unique([n for n in tree.xpath('//div') if has(n, 'content-block_article-announce')])
    article = unique(tree.xpath('//*[@id="ArticleItem"]'))
    if (header is None or article is None or header not in title.iterancestors()
            or main is not article and article not in main.iterancestors()
            or header is article or header in article.iterancestors()
            or article in header.iterancestors()):
        return None
    lead = unique([n for n in header.iterdescendants() if has(n, 'article-announce__desc')])
    if lead is None or not lead.text_content().strip() or lead is main or main in lead.iterancestors():
        return None
    return lead


def publisher_context(tree, main, title, host):
    facts = previous.publisher_context(tree, main, title, host)
    facts['publisher_context_policy'] = POLICY
    if host == 'journal.tinkoff.ru':
        lead = previous.header_lead(tree, main, title, host)
        if lead is not None and QUESTION.fullmatch(' '.join(lead.text_content().split())):
            facts.update(primary_document_type='reader-question',
                         primary_document_type_evidence=dict(label=' '.join(lead.text_content().split()),
                             xpath=tree.getroottree().getpath(lead), role='bound-article-header-subtitle'))
    return facts
