import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('commit_guard', Path(__file__).resolve().parents[1] / 'scripts/check_commit.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class NormGuardTest(unittest.TestCase):
    def test_v62_v63_recipes_support_declared_policies_and_reject_unknown_versions_and_masks(self):
        import json
        value = dict(clean_version='clean-v62-fotorama-captions-candidate',
                     completeness_policy='explicit-source-cut-v1',
                     primary_text_policy='explicit-primary-text-v3',
                     residual_role_policy='article-residual-roles-v10')
        check = lambda v: guard.norm_problems('norms/article-blog/config.json', json.dumps(v).encode())
        self.assertEqual(check(value), [])
        self.assertEqual(check(value | dict(clean_version='clean-v63-caption-entities-candidate',
                                           residual_role_policy='article-residual-roles-v11')), [])
        self.assertEqual(check(value | dict(clean_version='clean-v64-terminal-feedback-candidate',
                                           residual_role_policy='article-residual-roles-v11')), [])
        self.assertEqual(check(value | dict(clean_version='clean-v66-caption-presence-candidate',
                                           residual_role_policy='article-residual-roles-v11')), [])
        self.assertEqual(check(value | dict(primary_text_policy='explicit-primary-text-v6')), [])
        for cleaner in ['clean-v60-reviewed-body-repairs-candidate', 'clean-v61-body-completion-candidate']:
            self.assertEqual(check(value | dict(clean_version=cleaner,
                                               residual_role_policy='article-residual-roles-v9')), [])
        for invalid in [dict(clean_version='clean-v64-caption-entities-candidate'),
                        dict(primary_text_policy='explicit-primary-text-v7'),
                        dict(clean_version='clean-v67-caption-presence-candidate'),
                        dict(clean_version='clean-v63-fotorama-captions-candidate'),
                        dict(residual_role_policy='article-residual-roles-v12'),
                        dict(exclude_ids=['one-document']), dict(exclude_urls=['https://example.test/one'])]:
            self.assertTrue(check(value | invalid))

    def test_language_policy_requires_named_policy_and_pinned_model(self):
        import json
        def check(value):
            return guard.norm_problems('norms/article-blog/config.json', json.dumps(value).encode())
        valid = dict(language_policy='py3langid-0.4.0-russian-v1', dependencies={'py3langid': '0.4.0'})
        self.assertEqual(check(valid), [])
        for value in [valid | {'language_policy': None}, valid | {'language_policy': 'future'},
                      valid | {'dependencies': {}}, valid | {'dependencies': {'py3langid': 'future'}}]:
            self.assertTrue(check(value))

    def test_v58_complete_recipe_is_supported_without_arbitrary_future_versions(self):
        import json
        value = dict(clean_version='clean-v58-norm-extraction-candidate',
                     completeness_policy='explicit-source-cut-v1',
                     primary_text_policy='explicit-primary-text-v3',
                     residual_role_policy='article-residual-roles-v8')
        check = lambda v: guard.norm_problems('norms/article-blog/config.json', json.dumps(v).encode())
        self.assertEqual(check(value), [])
        self.assertEqual(check(value | {'clean_version': 'clean-v57-caption-tables-candidate'}), [])
        self.assertEqual(check(value | {'clean_version': 'clean-v59-native-body-repairs-candidate'}), [])
        self.assertTrue(check(value | {'clean_version': 'clean-v59-unknown'}))
        self.assertTrue(check(value | {'residual_role_policy': 'article-residual-roles-v9-unknown'}))
        self.assertTrue(check(value | {'exclude_urls': ['https://example.test/article']}))

    def test_completeness_policy_requires_supported_cleaner(self):
        import json
        def check(value):
            return guard.norm_problems('norms/article-blog/config.json', json.dumps(value).encode())
        valid = dict(completeness_policy='explicit-source-cut-v1', clean_version='clean-v20-technical-markup-candidate')
        self.assertEqual(check(valid), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v21-editorial-roles-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v22-keyboard-chords-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v23-blogspot-uniform-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v29-contextual-blocks-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v31-text-tables-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v32-signed-inserts-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v38-rendered-data-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v39-comment-results-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v40-terminal-navigation-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v43-blog-residue-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v47-quoted-captions-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v48-article-captions-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v49-caption-credits-candidate'}), [])
        self.assertEqual(check(valid | {'clean_version': 'clean-v57-caption-tables-candidate'}), [])
        for value in [valid | {'completeness_policy': None}, valid | {'completeness_policy': 'future'},
                      valid | {'clean_version': []}, valid | {'clean_version': {}},
                      valid | {'clean_version': 'clean-v3'}, valid | {'clean_version': 'clean-v30-unknown-candidate'},
                      {'completeness_policy': 'explicit-source-cut-v1'}]:
            self.assertTrue(check(value))

    def test_publication_policy_requires_explicit_supported_value(self):
        import json
        def check(value):
            return guard.norm_problems('norms/article-blog/config.json', json.dumps({'publication_policy':value}).encode())
        self.assertEqual(check('primary-advertorial-v1'), [])
        for value in [None, True, 'future', [], {}]:
            self.assertTrue(check(value))

    def test_legacy_profile_query_is_not_a_local_home(self):
        self.assertIsNone(guard.PRIVATE.search('/Users/Profile.aspx?uid=1'))
        for suffix in ['Example/project','Example','Profile.aspx/project','Profile.aspx']:
            with self.subTest(suffix=suffix):self.assertIsNotNone(guard.PRIVATE.search('/Users/'+suffix))
        self.assertIsNotNone(guard.PRIVATE.search('/home/'+'example/project'))
        self.assertIsNotNone(guard.PRIVATE.search('/Users/Profile.aspx?uid=1/Users/'+'Example'))

    def test_primary_text_policy_cannot_contain_an_arbitrary_mask_or_private_path(self):
        import json
        def check(value):
            return guard.norm_problems('norms/article-blog/config.json', json.dumps({'primary_text_policy':value}).encode())
        self.assertEqual(check('explicit-primary-text-v1'), [])
        self.assertEqual(check('explicit-primary-text-v2'), [])
        self.assertEqual(check('explicit-primary-text-v3'), [])
        self.assertEqual(check('explicit-primary-text-v4'), [])
        for value in [None, True, 'future', [], {}, {'exclude': ['one-document']}]:
            self.assertTrue(check(value))

    def test_residual_role_policy_does_not_accept_a_document_mask(self):
        import json
        def check(value):
            return guard.norm_problems('norms/article-blog/config.json', json.dumps({'residual_role_policy': value}).encode())
        self.assertEqual(check('explicit-residual-roles-v1'), [])
        self.assertEqual(check('explicit-residual-roles-v2'), [])
        self.assertEqual(check('explicit-residual-roles-v3'), [])
        self.assertEqual(check('article-residual-roles-v5'), [])
        self.assertEqual(check('article-residual-roles-v6'), [])
        self.assertEqual(check('article-residual-roles-v8'), [])
        for value in [None, True, 'future', [], {}, {'exclude': ['one-document']}]:
            self.assertTrue(check(value))

    def test_only_named_provenance_policy_is_allowed(self):
        import json
        def check(policy):return guard.norm_problems('norms/article-blog/config.json',json.dumps(dict(provenance_policy=policy)).encode())
        self.assertEqual(check('rsdn-primary-header-v1'),[])
        self.assertEqual(check('rsdn-primary-header-profile-v2'),[])
        self.assertEqual(check('rsdn-primary-header-profile-translation-v3'),[])
        self.assertEqual(check('primary-source-rsdn-habr-kontur-v6'),[])
        self.assertEqual(check('primary-header-rsdn-habr-v4'),[])
        self.assertEqual(check('primary-source-rsdn-habr-v5'),[])
        self.assertEqual(check('primary-source-rsdn-habr-kontur-liveinternet-v7'),[])
        self.assertEqual(check('primary-source-series-v8'),[])
        self.assertEqual(check('primary-source-livejournal-v9'),[])
        for policy in (None,True,'private-file','unknown'):
            self.assertTrue(check(policy))

    def test_domain_limits_do_not_publish_personal_profiles(self):
        import json
        for field in ['candidate_limits','index_blocks']:
            def check(value):return guard.norm_problems('norms/article-blog/config.json',json.dumps({field:value}).encode())
            self.assertEqual(check({'example.org':600}),[])
            for value in [{'writer.livejournal.com':600},{'writer.wordpress.com':600},{'example.org/@writer':600},{'example.org':True},{'example.org':0}]:
                self.assertTrue(check(value))

    def test_norm_aggregates_only(self):
        self.assertEqual(guard.norm_problems('norms/article-blog/groups.csv',
            b'domain,snapshot,subgenre,documents,sha256\nexample.org,CC-MAIN-2021-04,column,10,' + b'a'*64 + b'\n'), [])
        for path, data in [('norms/article-blog/texts.csv', b'text'),
                           ('norms/article-blog/config.json', b'{"salt":"private"}'),
                           ('norms/article-blog/domains.csv', b'domain,source_url\n')]:
            self.assertTrue(guard.norm_problems(path, data))

    def test_pause_allows_only_unique_platform_domains(self):
        import json
        def check(value):return guard.norm_problems('norms/article-blog/config.json',json.dumps({'paused_domains':value}).encode())
        for value in [[],['telegra.ph','teletype.in']]:
            self.assertEqual(check(value),[])
        for value in [None,True,{},'telegra.ph',[True],[{}],['telegra.ph','telegra.ph'],
                      ['writer.livejournal.com'],['teletype.in/@writer'],['https://telegra.ph'],['.example.org']]:
            with self.subTest(value=value):self.assertTrue(check(value))

    def test_results_still_checked(self):
        self.assertTrue(guard.is_result('result.json', b'{"kind":"pairwise"}'))
        self.assertFalse(guard.is_result('result.json', b'{"text":"x"}'))


if __name__ == '__main__':
    unittest.main()
