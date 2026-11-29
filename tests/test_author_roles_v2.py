"""Первичные авторские карточки проверяются на полностью синтетических страницах."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench.author_roles import review as previous
from bench.author_roles_v2 import POLICY, review
from bench.candidates.contextual_blocks import VERSION
from bench.corpus_selection import quota

URL = 'https://netology.ru/blog/example'


def card(name='Анна Примерова', job='Редактор', *, mobile=False):
    device, label = ('stk-desktop-hidden', 'Автор (мобильный)') if mobile else ('stk-mobile-hidden', 'Автор (десктоп)')
    return ('<div class="stk-container ntlgy-author '+device+'" data-container-name="'+label+'">'
            '<figure><img src="/portrait.png"></figure><p><strong>'+name+'</strong></p><p>'+job+'</p></div>')


def page(cards='', *, metadata='Служебная запись', outside=''):
    return ('<html><head><meta name="author" content="'+metadata+'"></head><body>'
            '<article id="post-1" class="post-1 hentry"><header><h1>Основная статья</h1></header>'
            '<div class="entry-content"><p>Своя вводка объясняет, как устроен процесс.</p>'+cards+
            '<p>Самостоятельный разбор сохраняет исходные сведения и вывод.</p></div></article>'+outside+'</body></html>')


def checked(source, url=URL):
    return review(source, url, metadata={'author': 'Служебная запись'})


class NetologyPrimaryAuthorTest(unittest.TestCase):
    def test_one_or_two_devices_override_service_metadata_without_coauthorship(self):
        for cards in [card(), card()+card(name='анна  ПРИМЕРОВА', mobile=True)]:
            r=checked(page(cards));self.assertEqual(r['status'],'consistent-roles')
            self.assertEqual(r['authors'],['Анна Примерова']);self.assertEqual(r['author_quota_keys'],[])
            self.assertEqual(r['reason'],'bound-netology-primary-author')

    def test_legacy_metadata_is_preserved_when_no_explicit_card_exists(self):
        r=checked(page('<p>Анна Примерова высказалась о процессе.</p>'))
        self.assertEqual(r['status'],'consistent-roles');self.assertIsNone(r['authors'])
        self.assertEqual(r['reason'],'no-explicit-netology-author-card')

    def test_conflicting_names_or_jobs_cannot_be_assigned(self):
        for second in [card(name='Иван Образцов',mobile=True),card(job='Эксперт',mobile=True)]:
            r=checked(page(card()+second));self.assertEqual(r['status'],'review-required');self.assertIsNone(r['authors'])

    def test_devices_and_labels_must_match_and_be_unique(self):
        for cards in [card()+card(),card().replace('stk-mobile-hidden','stk-desktop-hidden'),
                      card().replace('Автор (десктоп)','Эксперт'),card().replace('stk-mobile-hidden','stk-mobile-hidden stk-desktop-hidden')]:
            with self.subTest(cards=cards):self.assertEqual(checked(page(cards))['status'],'review-required')

    def test_sidebar_or_foreign_publication_does_not_supply_primary_name(self):
        for source in [page(outside=card()),page().replace('</body>',page(card())+'</body>')]:
            self.assertEqual(checked(source)['status'],'review-required')

    def test_quoted_tabular_navigation_and_aside_cards_are_not_primary(self):
        for tag in ['blockquote','q','pre','code','table','aside','figure','figcaption','nav','footer']:
            with self.subTest(tag=tag):self.assertEqual(checked(page('<'+tag+'>'+card()+'</'+tag+'>'))['status'],'review-required')

    def test_ambiguous_main_or_header_requires_review(self):
        for source in [page(card()).replace('</article>','</article><div class="entry-content">Другое.</div>'),
                       page(card()).replace('</h1>','</h1><h1>Другое</h1>'),page(card()).replace('<h1>Основная статья</h1>',''),
                       page(card()).replace('id="post-1"','id="post-2"'),page(card()).replace('class="post-1 hentry"','class="post-1"')]:
            with self.subTest(source=source):self.assertEqual(checked(source)['status'],'review-required')

    def test_card_must_separate_plain_name_and_job_from_any_other_prose(self):
        for cards in [card().replace('<strong>','Вступление <strong>'),card().replace('Редактор</p>','<a href="/profile">Редактор</a></p>'),
                      card().replace('Анна Примерова</strong>','<em>Анна Примерова</em></strong>'),
                      card().replace('</div>','<p>Самостоятельное продолжение.</p></div>'),card(job='')]:
            with self.subTest(cards=cards):self.assertEqual(checked(page(cards))['status'],'review-required')

    def test_empty_source_and_invalid_source_origin_are_not_accepted(self):
        self.assertEqual(checked('')['status'],'review-required')
        for url in ['https://user'+'@'+'netology.ru/blog/example','https://'+'@'+'netology.ru/blog/example','https://netology.ru:443/blog/example','https://netology.ru:0/blog/example','https://[invalid/']:
            self.assertEqual(checked(page(card()),url)['status'],'review-required')
        self.assertEqual(checked(page(card()),'https://netology.ru.evil.test/blog/example')['status'],'not-applicable')

    def test_old_policy_and_other_publishers_keep_their_behavior(self):
        self.assertEqual(previous(page(card()),URL,metadata={})['status'],'not-applicable')
        from test_author_role_policy import habr, kontur
        for source,url,metadata in [(habr(),'https://habr.com/ru/post/1/',{'author':'Иван Петров'}),
                                    (kontur('Обычный лид.'),'https://kontur.ru/articles/example',{'author':'Анна Примерова'})]:
            self.assertEqual(review(source,url,metadata=metadata),previous(source,url,metadata=metadata))

    def test_real_builder_uses_primary_signature_and_keeps_cleaned_bytes(self):
        from test_cc_clean_version import CleanVersionBuildTest
        helper=CleanVersionBuildTest();source=page(card()+card(mobile=True))
        new,_,new_raw,new_norm,_=helper.run_build(VERSION,host='netology.ru',source=source,config_extra={'author_role_policy':POLICY})
        old,_,old_raw,old_norm,_=helper.run_build(VERSION,host='netology.ru',source=source,config_extra={'author_role_policy':'explicit-author-roles-v1'})
        self.assertEqual(len(new),1);self.assertEqual(new[0]['author'],'анна примерова')
        self.assertEqual(new[0]['authors'],['анна примерова']);self.assertEqual(new_raw,old_raw);self.assertEqual(new_norm,old_norm)
        self.assertEqual(new[0]['author_role_review']['reason'],'bound-netology-primary-author')
        self.assertEqual(old[0]['author_role_review']['status'],'not-applicable')

    def test_real_builder_withholds_ambiguous_explicit_card_and_uses_collective_fallback(self):
        from test_cc_clean_version import CleanVersionBuildTest
        helper=CleanVersionBuildTest()
        selected,summary,_,_,_=helper.run_build(VERSION,host='netology.ru',source=page(card()+card(name='Иван Образцов',mobile=True)),config_extra={'author_role_policy':POLICY})
        self.assertEqual(selected,[]);self.assertEqual(summary['author_roles:review-required'],1)
        selected,_,_,_,_=helper.run_build(VERSION,host='netology.ru',source=page(card(name='Редакция Нетологии')),config_extra={'author_role_policy':POLICY})
        self.assertEqual(selected[0]['author'],'domain:netology.ru');self.assertEqual(selected[0]['authors'],['domain:netology.ru'])

    def test_primary_name_enforces_quota_despite_different_service_metadata(self):
        docs=[]
        for i,label in enumerate(['Первая служебная запись','Вторая служебная запись']):
            r=review(page(card(),metadata=label),URL,metadata={'author':label});name=r['authors'][0].casefold()
            docs.append(dict(url=URL+str(i),sha256=str(i),domain='netology.ru',snapshot='example',subgenre='corporate',author=name,authors=[name]))
        self.assertEqual(len(quota(docs,seed='test',target=2,subgenres=['corporate'],domain_cap=1,author_cap=1)),1)

    def test_new_policy_guard_accepts_only_the_supported_version(self):
        from test_cc_build_provenance import build
        with tempfile.TemporaryDirectory() as tmp,patch.object(build,'HTTP',side_effect=AssertionError('network')):
            with self.assertRaisesRegex(ValueError,'политика авторских ролей'):
                build.build(dict(clean_version=VERSION,author_role_policy='explicit-author-roles-v3'),[],Path(tmp))
        path=Path(__file__).resolve().parents[1]/'scripts/check_commit.py';spec=importlib.util.spec_from_file_location('guard_author_roles_v2',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        self.assertEqual(module.norm_problems('norms/example/config.json',json.dumps(dict(author_role_policy=POLICY)).encode()),[])
        self.assertTrue(module.norm_problems('norms/example/config.json',b'{"author_role_policy":"explicit-author-roles-v3"}'))


if __name__=='__main__':unittest.main()
