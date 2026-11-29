"""Профильные квоты и явные роли проверяются на синтетических публикациях."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench.author_roles import POLICY, profile_key, review
from bench.candidates.author_credits import VERSION, extract
from bench.candidates.publisher_roles import extract as previous
from bench.corpus_selection import quota
from test_publication_body import zavtra


def habr(body='', *, author='Иван Петров', modern=False):
    link='<a class="'+('tm-user-info__username' if modern else 'post__user-info user-info')+'" href="/ru/users/first/">first</a>'
    content='<div id="post-content-body"><p>Собственное объяснение процесса.</p>'+body+'</div>'
    head='<head><meta name="author" content="'+author+'"></head>'
    if modern:
        return '<html>'+head+'<body><article class="tm-article-presenter__content"><div class="tm-article-presenter__header"><h1>Основная статья</h1>'+link+'</div>'+content+'</article></body></html>'
    return '<html>'+head+'<body><article class="post post_full"><div class="post__wrapper"><h1>Основная статья</h1>'+link+content+'</div></article></body></html>'


def credit(*names, following=' Собственный вывод остаётся.'):
    links=[]
    for i,name in enumerate(names):
        tail='.'+following if i==len(names)-1 else ', '
        links.append('<a class="user_link" href="https://habr.com/ru/users/'+name+'/">'+name+'</a>'+tail)
    return '<p>Статья написана в соавторстве с '+''.join(links)+'</p>'


def kontur(lead, *, author='Анна Примерова', body='Собственный разбор.'):
    return ('<html><head><meta name="author" content="'+author+'"></head><body>'
            '<div class="content-block_article-announce"><h1>Основная статья</h1>'
            '<span class="article-announce-autor-block__name">'+author+'</span>'
            '<div class="article-announce__desc"><div class="article-announce__text"><p>'+lead+'</p></div></div></div>'
            '<div id="ArticleItem"><div class="text">'+body+'</div></div></body></html>')


def signed(body, name='Иван Петров'):
    return zavtra(body).replace('<html>','<html><head><meta name="author" content="'+name+'"></head>')


class AuthorRolePolicyTest(unittest.TestCase):
    def test_primary_profile_strengthens_quota_without_renaming_solo_author(self):
        for modern in [False,True]:
            r=review(habr(modern=modern),'https://habr.com/ru/post/1/',metadata={'author':'Иван Петров'})
            self.assertEqual(r['status'],'consistent-roles');self.assertIsNone(r['authors'])
            self.assertEqual(r['author_quota_keys'],['habr-profile:first'])

    def test_explicit_joint_credit_accounts_for_every_linked_coauthor(self):
        r=review(habr(credit('second','third')),'https://habr.com/ru/post/1/',metadata={'author':'Иван Петров'})
        self.assertEqual(r['authors'],['second','third','иван петров'])
        self.assertEqual(r['author_quota_keys'],['habr-profile:first','habr-profile:second','habr-profile:third'])

    def test_code_acknowledgment_and_quoted_credit_do_not_declare_article_coauthors(self):
        for body in ['<blockquote>'+credit('second')+'</blockquote>',
                     '<p>Отдельное спасибо second за соавторство в коде и консультации.</p>',
                     '<pre>Статья написана в соавторстве с second.</pre>']:
            r=review(habr(body),'https://habr.com/ru/post/1/',metadata={'author':'Иван Петров'})
            self.assertIsNone(r['authors']);self.assertEqual(r['author_quota_keys'],['habr-profile:first'])

    def test_mixed_spoofed_self_or_ambiguous_coauthor_credit_requires_review(self):
        base=credit('second')
        for body in [base.replace('habr.com/ru/users/second','elsewhere.test/ru/users/second'),base.replace('>second</a>','>another</a>'),
                     base.replace('class="user_link"','class="other"'),base.replace('second','first'),
                     base.replace('с <a','с другим автором <a'),base.replace('</a>.','</a><em>Дополнение.</em>.')]:
            with self.subTest(body=body):
                source=habr(body);r=review(source,'https://habr.com/ru/post/1/',metadata={'author':'Иван Петров'})
                self.assertEqual(r['status'],'review-required');self.assertEqual(extract(source,'https://habr.com/ru/post/1/')[0],previous(source,'https://habr.com/ru/post/1/')[0])
        self.assertEqual(review(habr(base),'https://habr.com/ru/post/1/',metadata={'author':'second'})['status'],'review-required')

    def test_unknown_or_ambiguous_primary_profile_does_not_bypass_quota(self):
        base=habr();link='<a class="post__user-info user-info" href="/ru/users/other/">other</a>'
        for source in [base.replace('post__user-info','other-role'),base.replace('<h1>',link+'<h1>'),base.replace('class="post post_full"','class="other"'),base.replace('id="post-content-body"','id="other"')]:
            self.assertEqual(review(source,'https://habr.com/ru/post/1/',metadata={'author':'Иван Петров'})['status'],'review-required')

    def test_profile_addresses_must_be_exact_and_direct(self):
        for href in ['https://habr.com.evil.test/ru/users/first/','https://user'+'@'+'habr.com/ru/users/first/','https://habr.com:443/ru/users/first/',
                     '/ru/users/first/?other=1','/ru/users/first/#other','https://[invalid/users/first/',' /ru/users/first/','javascript:run()']:
            self.assertIsNone(profile_key(href,'https://habr.com/ru/post/1/'))

    def test_declared_expert_is_compared_with_known_name_without_guessing_brand_as_first_name(self):
        for lead in ['Как учитывать? Рассказывает Анна Примерова.',
                     'Как учитывать? Об этом рассказывает главный аналитик системы Программа Анна Примерова.']:
            source=kontur(lead)
            self.assertEqual(review(source,'https://kontur.ru/articles/example',metadata={'author':'Анна Примерова'})['status'],'consistent-roles')
            self.assertEqual(review(source,'https://kontur.ru/articles/example',metadata={'author':'Иван Петров'})['status'],'review-required')

    def test_book_or_body_mention_is_not_a_presented_expert(self):
        for source in [kontur('О чём рассказывает книга?'),kontur('Обычный лид.',body='<p>Об этом рассказывает эксперт Иван Петров.</p>')]:
            self.assertEqual(review(source,'https://kontur.ru/articles/example',metadata={'author':'Анна Примерова'})['reason'],'no-explicit-presented-expert')

    def test_presented_expert_can_be_one_of_explicit_native_coauthors(self):
        body='<p><em>Анна Примерова и Иван Петров, эксперты системы интернет-отчетности Контур.Экстерн</em></p><p>Свой разбор.</p>'
        source=kontur('Рассказывает эксперт Иван Петров.',body=body)
        role=review(source,'https://kontur.ru/articles/example',metadata={'author':'Анна Примерова'})
        self.assertEqual(role['status'],'consistent-roles');self.assertEqual(role['authors'],['анна примерова','иван петров'])

    def test_unbound_presented_expert_lead_requires_review(self):
        source=kontur('Рассказывает эксперт Анна Примерова.')
        for changed in [source.replace('id="ArticleItem"','id="other"'),source.replace('</body>','<div class="article-announce__desc">Другое</div></body>')]:
            self.assertEqual(review(changed,'https://kontur.ru/articles/example',metadata={'author':'Анна Примерова'})['status'],'review-required')

    def test_conflicting_signature_is_not_reassigned_and_nonterminal_name_is_not_signature(self):
        source=signed('<p>Законченный рассказ.</p><h2>Анна ПРИМЕРОВА</h2>')
        self.assertEqual(review(source,'https://zavtra.ru/blogs/example',metadata={'author':'Иван Петров'})['reason'],'signed-name-differs-from-primary-byline')
        self.assertEqual(extract(source,'https://zavtra.ru/blogs/example')[0],previous(source,'https://zavtra.ru/blogs/example')[0])
        for body in ['<blockquote><h2>Анна ПРИМЕРОВА</h2></blockquote>','<h2>Анна ПРИМЕРОВА</h2><p>Содержательное продолжение.</p>']:
            self.assertEqual(review(signed(body),'https://zavtra.ru/blogs/example',metadata={'author':'Иван Петров'})['status'],'consistent-roles')

    def test_cleanup_removes_only_credit_sentence_and_preserves_own_and_external_tails(self):
        source=habr(credit('second','third')+'Внешний хвост.<p>Следующий абзац.</p>')
        old,_=previous(source,'https://habr.com/ru/post/1/');new,meta=extract(source,'https://habr.com/ru/post/1/')
        self.assertIn('Статья написана в соавторстве',old.raw);self.assertNotIn('Статья написана в соавторстве',new.raw)
        for text in ['Собственный вывод остаётся.','Внешний хвост.','Следующий абзац.']:self.assertIn(text,new.raw)
        self.assertEqual(meta['removed_explicit_coauthor_credits'],1)
        source=habr(credit('second',following='')+'Внешний хвост.')
        self.assertIn('Внешний хвост.',extract(source,'https://habr.com/ru/post/1/')[0].raw)

    def test_matching_signature_can_be_cleaned_without_removing_other_prose(self):
        source=signed('<p>Законченный рассказ.</p><h2>Иван ПЕТРОВ</h2>')
        old,_=previous(source,'https://zavtra.ru/blogs/example');new,meta=extract(source,'https://zavtra.ru/blogs/example')
        self.assertIn('Иван ПЕТРОВ',old.raw);self.assertNotIn('Иван ПЕТРОВ',new.raw);self.assertIn('Законченный рассказ.',new.raw)
        self.assertEqual(meta['removed_matching_signed_credits'],1)
        self.assertEqual(review(source,'https://zavtra.ru/blogs/example',metadata=meta,extracted_raw=new.raw)['status'],'consistent-roles')

    def test_shared_profile_limits_distinct_labels_and_joint_secondary_authors(self):
        for secondary in [False,True]:
            docs=[]
            for i,(body,name) in enumerate([(credit('second'),'Иван Петров'),('','Анна Примерова')]):
                source=habr(body)
                if i==1 and secondary:source=source.replace('/ru/users/first/','/ru/users/second/').replace('>first</a>','>second</a>')
                role=review(source,'https://habr.com/ru/post/1/',metadata={'author':name})
                docs.append(dict(id=str(i),url='https://habr.com/ru/post/'+str(i)+'/',sha256=str(i),domain='habr.com',snapshot='example',subgenre='technical',author=name,authors=role['authors'] or [name],author_quota_keys=role['author_quota_keys']))
            self.assertEqual(len(quota(docs,seed='test',target=2,subgenres=['technical'],domain_cap=1,author_cap=1)),1)

    def test_real_builder_writes_joint_authors_and_profile_keys_after_cleanup(self):
        from test_cc_clean_version import CleanVersionBuildTest
        selected,summary,raw,_,_=CleanVersionBuildTest().run_build(VERSION,host='habr.com',source=habr(credit('second')),config_extra={'author_role_policy':POLICY,'completeness_policy':'explicit-source-cut-v1'})
        self.assertEqual(len(selected),1);self.assertNotIn('Статья написана в соавторстве',raw[0]);self.assertIn('Собственный вывод',raw[0])
        self.assertEqual(selected[0]['authors'],['second','иван петров']);self.assertEqual(selected[0]['author_quota_keys'],['habr-profile:first','habr-profile:second'])
        self.assertEqual(selected[0]['author_role_review']['reason'],'explicit-habr-coauthors');self.assertEqual(summary['profile_constrained_documents'],1)
        selected,_,raw,_,_=CleanVersionBuildTest().run_build('clean-v27-publisher-roles-candidate',host='habr.com',source=habr(credit('second')))
        self.assertNotIn('authors',selected[0]);self.assertNotIn('author_quota_keys',selected[0]);self.assertNotIn('author_role_review',selected[0]);self.assertIn('Статья написана в соавторстве',raw[0])

    def test_real_builder_withholds_conflicting_signature_and_keeps_blogspot_guard(self):
        from test_cc_clean_version import CleanVersionBuildTest
        selected,summary,_,_,_=CleanVersionBuildTest().run_build(VERSION,host='zavtra.ru',source=signed('<p>Основной рассказ.</p><h2>Анна ПРИМЕРОВА</h2>'),config_extra={'author_role_policy':POLICY})
        self.assertEqual(selected,[]);self.assertEqual(summary['author_roles_reason:signed-name-differs-from-primary-byline'],1)
        from test_blogspot_post import page
        selected,summary,_,_,_=CleanVersionBuildTest().run_build(VERSION,host='example.blogspot.com',source=page(title='<h3>Неоднозначная шапка</h3>'))
        self.assertEqual(selected,[]);self.assertEqual(summary['blogspot_unbound_primary_post'],1)

    def test_unknown_policy_is_refused_before_network_and_precommit_rejects_it(self):
        from test_cc_build_provenance import build
        with tempfile.TemporaryDirectory() as temp,patch.object(build,'HTTP',side_effect=AssertionError('network')):
            with self.assertRaisesRegex(ValueError,'политика авторских ролей'):
                build.build(dict(clean_version=VERSION,author_role_policy='other'),[],Path(temp))
        path=Path(__file__).resolve().parents[1]/'scripts/check_commit.py';spec=importlib.util.spec_from_file_location('check_author_policy',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        self.assertEqual(module.norm_problems('norms/example/config.json',json.dumps(dict(author_role_policy=POLICY)).encode()),[])
        self.assertTrue(module.norm_problems('norms/example/config.json',b'{"author_role_policy":"other"}'))

    def test_other_hosts_do_not_gain_new_roles_or_cleanup(self):
        source=habr(credit('second'));self.assertEqual(review(source,'https://example.org/post',metadata={})['status'],'not-applicable')
        self.assertEqual(extract(source,'https://example.org/post')[0],previous(source,'https://example.org/post')[0])
