"""Синтетические макеты, точная прибавка подписей и согласованный ранний отсев."""
import unittest
from unittest.mock import patch

from lxml import html

from bench.candidates.caption_layouts import extract, recover, caption_layout, VERSION
from bench.candidates.linked_caption_credits import extract as previous
from bench.residual_roles_v6 import review as old_review
from bench.residual_roles_v7 import review, POLICY
from test_struck_text import page, URL
import test_cc_clean_version as build_tests


def figure(value='Наблюдаемый результат опыта.', *, style='width: 640px', end='<br>', attrs=''):
    style_attr=f' style="{style}"' if style is not None else ''
    return (f'<figure class="wp-caption alignnone"{style_attr}>'
            f'<img src="image.png"><figcaption class="wp-caption-text" {attrs}>'
            f'{value}{end}</figcaption></figure>')


class CaptionLayoutsTest(unittest.TestCase):
    def test_width_and_terminal_break_restored_in_original_order(self):
        source=page('<p>До изображения.</p>'+figure()+'<p>После изображения.</p>')
        before,metadata=previous(source,URL)
        clean,meta=extract(source,URL)
        self.assertNotIn('Наблюдаемый',before.raw)
        self.assertIn('Наблюдаемый результат опыта.',clean.raw)
        self.assertLess(clean.raw.index('До изображения'),clean.raw.index('Наблюдаемый'))
        self.assertLess(clean.raw.index('Наблюдаемый'),clean.raw.index('После изображения'))
        self.assertEqual(meta['restored_caption_layouts'],1)
        self.assertEqual(meta['unresolved_caption_layout_recovery'],0)
        self.assertEqual(meta['clean_version'],VERSION)
        self.assertEqual(previous(source,URL),(before,metadata))
        for key in ['author','author_method','title','date','extraction_method']:
            self.assertEqual(meta.get(key),metadata.get(key))

    def test_width_only_or_terminal_break_only_each_supported(self):
        for style,end in [('width: 320px',''),(None,'<br>'),(' WIDTH : 640px ; ','<br>')]:
            with self.subTest(style=style,end=end):
                clean,meta=extract(page(figure(style=style,end=end)),URL)
                self.assertIn('Наблюдаемый результат опыта.',clean.raw)
                self.assertEqual(meta['restored_caption_layouts'],1)

    def test_code_quotation_correction_and_typography_preserved(self):
        source=page('<p>Состояние: <s>первое</s> второе; x<sup>2</sup>.</p>'
                    '<blockquote>Чужая реплика с её контекстом.</blockquote>'
                    '<pre><code>print("test")</code></pre>'+
                    figure('Устройство "Example" - результат'))
        before,_=previous(source,URL);clean,meta=extract(source,URL)
        self.assertEqual(clean.code_blocks,before.code_blocks)
        self.assertEqual(clean.raw.count('[КОД]'),before.raw.count('[КОД]'))
        self.assertIn('~~первое~~',clean.raw)
        self.assertIn('Чужая реплика с её контекстом.',clean.raw)
        self.assertIn('Устройство «Example» — результат',clean.norm)
        self.assertEqual(meta['restored_caption_layouts'],1)

    def test_hidden_events_unknown_css_and_attribution_are_not_relaxed(self):
        bodies=[figure(style='width: 0px'),figure(style='width: 640px; display:none'),
                figure(style='width: calc(100% - 1px)'),figure(style='color:red'),
                figure(attrs='hidden'),figure(attrs='aria-hidden="TRUE"'),
                figure(attrs='onclick="handler()"'),figure(attrs='cite="https://example.test/quote"'),
                figure(attrs='itemprop="author"'),figure('<span style="display:none">Скрыто.</span>'),
                '<div hidden>'+figure()+'</div>']
        for body in bodies:
            with self.subTest(body=body):
                source=page(body);clean,meta=extract(source,URL)
                self.assertEqual(clean,previous(source,URL)[0])
                self.assertEqual(meta['restored_caption_layouts'],0)

    def test_content_break_nested_break_or_break_attributes_are_not_removed(self):
        for value,end in [('Первая','<br>вторая строка'),('Первая','<br><br>'),
                          ('Первая','<br class="custom">'),('<span>Первая<br></span>','')]:
            with self.subTest(value=value,end=end):
                source=page(figure(value,end=end));clean,meta=extract(source,URL)
                self.assertEqual(clean,previous(source,URL)[0])
                self.assertEqual(meta['restored_caption_layouts'],0)

    def test_native_scope_shape_and_quotation_are_protected(self):
        bodies=[figure().replace('wp-caption-text','custom-caption'),
                figure().replace('wp-caption alignnone','custom-figure'),
                figure().replace('<img src="image.png">','<img src="a.png"><img src="b.png">'),
                figure().replace('<img src="image.png">','<img src="image.png"><blockquote>Реплика.</blockquote>'),
                figure().replace('<img src="image.png">','<img src="image.png"><cite>Имя говорящего</cite>'),
                figure().replace('<img src="image.png">','<img src="image.png"><p itemprop="author">Имя</p>'),
                figure().replace('<img src="image.png">','<img src="image.png"><video></video>'),
                figure().replace('</figure>','<figcaption>Ещё подпись.</figcaption></figure>'),
                '<blockquote>'+figure()+'</blockquote>']
        for body in bodies:
            with self.subTest(body=body):
                source=page(body);clean,meta=extract(source,URL)
                self.assertEqual(clean,previous(source,URL)[0])
                self.assertEqual(meta['restored_caption_layouts'],0)
                self.assertEqual(meta['unresolved_caption_layout_recovery'],0)
        source=page('<p>Своя мысль.</p>').replace('</body>',figure()+'</body>')
        self.assertEqual(extract(source,URL)[0],previous(source,URL)[0])

    def test_explicit_credits_not_restored(self):
        for value in ['Фото: Анна Примерова','Источник: Example','© Example Agency']:
            with self.subTest(value=value):
                source=page(figure(value));clean,meta=extract(source,URL)
                self.assertEqual(clean,previous(source,URL)[0])
                self.assertEqual(meta['restored_caption_layouts'],0)

    def test_duplicate_caption_multiplicity_is_preserved(self):
        source=page('<p>Наблюдаемый результат опыта.</p>'+figure()+figure())
        clean,meta=extract(source,URL)
        self.assertEqual(clean.raw.count('Наблюдаемый результат опыта.'),3)
        self.assertEqual(meta['restored_caption_layouts'],2)

    def test_failed_inverse_proof_returns_exact_parent_with_blocking_flag(self):
        source=page(figure());before,metadata=previous(source,URL)
        with patch('bench.candidates.caption_layouts.only_added_captions',return_value=False):
            clean,meta=recover(source,URL,before,metadata)
        self.assertEqual(clean,before)
        self.assertEqual(meta['unresolved_caption_layout_recovery'],1)
        with patch('bench.candidates.caption_layouts.previous',return_value=(before,metadata|dict(author='Другой'))):
            clean,meta=recover(source,URL,before,metadata)
        self.assertEqual(clean,before)
        self.assertEqual(meta['unresolved_caption_layout_recovery'],1)

    def test_existing_recovery_failure_and_wrong_parent_are_not_bypassed(self):
        source=page(figure());before,metadata=previous(source,URL)
        clean,meta=recover(source,URL,before,metadata|dict(unresolved_linked_caption_credit_cleanup=1))
        self.assertEqual(clean,before)
        self.assertEqual(meta['unresolved_linked_caption_credit_cleanup'],1)
        self.assertEqual(meta['restored_caption_layouts'],0)
        with self.assertRaises(ValueError):
            recover(source,URL,before,metadata|dict(clean_version='future'))
        self.assertEqual(recover(source,URL,before,metadata),extract(source,URL))

    def test_layout_check_does_not_mutate_tree_or_accept_unrelated_scope(self):
        tree=html.fromstring(page(figure()));node,=tree.xpath('//figcaption')
        main,=tree.xpath('//*[@id="post-content-body"]');before=html.tostring(tree)
        self.assertIsNotNone(caption_layout(node,main))
        self.assertEqual(html.tostring(tree),before)
        self.assertIsNone(caption_layout(node,html.fromstring('<div></div>')))

    def test_real_builder_uses_v54_and_v7_together_and_checks_recovery_flag(self):
        source=page(figure());extra=dict(completeness_policy='explicit-source-cut-v1',residual_role_policy=POLICY)
        selected,_,raw,_,_=build_tests.CleanVersionBuildTest().run_build(VERSION,host='habr.com',source=source,config_extra=extra)
        self.assertEqual(len(selected),1)
        self.assertIn('Наблюдаемый результат опыта.',raw[0])
        clean,meta=extract(source,URL)
        with patch('bench.candidates.caption_layouts.extract',return_value=(clean,meta|dict(unresolved_caption_layout_recovery=1))):
            selected,summary,_,_,_=build_tests.CleanVersionBuildTest().run_build(VERSION,host='habr.com',source=source,config_extra=extra)
        self.assertEqual(selected,[])
        self.assertEqual(summary['caption_layout_recovery_unresolved'],1)


class CaptionLayoutRolesTest(unittest.TestCase):
    def test_restored_caption_is_informational_and_v6_stays_unchanged(self):
        source=page(figure());clean,_=extract(source,URL)
        old=old_review(source,URL,extracted_raw=clean.raw)
        new=review(source,URL,extracted_raw=clean.raw)
        self.assertEqual(old['status'],'explicit-residue')
        self.assertEqual(new['status'],'no-explicit-residue')
        self.assertEqual(new['policy'],POLICY)
        self.assertFalse(new['admitted'])
        self.assertTrue(any(f['role']=='caption-content' and f['decision']=='informational' for f in new['findings']))
        self.assertEqual(old_review(source,URL,extracted_raw=clean.raw),old)

    def test_credits_mixed_credits_and_unsafe_layout_remain_blocking(self):
        for value,style,end in [('Фото: Анна Примерова','width: 640px','<br>'),
                                ('Схема — Фото: Анна Примерова','width: 640px','<br>'),
                                ('Схема','display:none','<br>'),
                                ('Схема ','width: 640px','<br>Вторая строка')]:
            with self.subTest(value=value,style=style,end=end):
                source=page(figure(value,style=style,end=end));result=review(source,URL,extracted_raw=value+('Вторая строка' if 'Вторая' in end else ''))
                self.assertEqual(result['status'],'explicit-residue')

    def test_other_roles_and_invalid_source_paths_not_reclassified(self):
        source=page(figure())
        for xpath in ['//*[','/not-found','//figcaption | //p']:
            old=dict(policy='old',status='explicit-residue',admitted=False,findings=[dict(role='image-caption-residue',decision='reject',source_xpath=xpath),dict(role='primary-byline-conflict',decision='hold')])
            with self.subTest(xpath=xpath),patch('bench.residual_roles_v7.previous',return_value=old):
                new=review(source,URL,extracted_raw='')
            self.assertEqual(new['findings'],old['findings'])
            self.assertEqual(new['status'],'explicit-residue')

    def test_caption_beside_quotation_or_attribution_is_not_reclassified(self):
        for insertion in ['<blockquote>Реплика.</blockquote>','<cite>Имя говорящего</cite>',
                          '<p itemprop="author">Имя</p>']:
            with self.subTest(insertion=insertion):
                source=page(figure().replace('<img src="image.png">','<img src="image.png">'+insertion))
                raw='Наблюдаемый результат опыта.'
                old=old_review(source,URL,extracted_raw=raw);new=review(source,URL,extracted_raw=raw)
                self.assertEqual(old['status'],'explicit-residue')
                self.assertEqual(new['status'],old['status'])
                self.assertEqual(new['findings'],old['findings'])

    def test_old_safe_caption_and_empty_scope_keep_semantics(self):
        source=page('<figure><img src="image.png"><figcaption>Схема устройства</figcaption></figure>')
        clean,_=extract(source,URL);old=old_review(source,URL,extracted_raw=clean.raw);new=review(source,URL,extracted_raw=clean.raw)
        self.assertEqual({k:v for k,v in old.items() if k!='policy'},{k:v for k,v in new.items() if k!='policy'})
        self.assertEqual(review('',URL,extracted_raw='')['status'],'not-applicable')
