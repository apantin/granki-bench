import unittest

from bench.candidates.code_boundaries import extract as previous
from bench.candidates.formatted_code import VERSION, extract
from test_code_boundaries import page, URL


class FormattedCodeTest(unittest.TestCase):
    def test_standalone_formatted_commands_configuration_and_output_are_masked(self):
        bodies = [
            '<nobr>client&gt;</nobr> CHECK;',
            '<strong>worker_id = 7</strong><br>log_file = /opt/app/state',
            '<nobr>client&gt;</nobr> STATUS;<br><strong>Active_Workers: 7</strong><br>Elapsed_ms: 42',
            '<a href="https://example.org/option"></a><nobr>worker_id</nobr> = 7',
            '<span><b>client&gt;</b></span> RUN;<br><em>// Комментарий программы.</em>',
        ]
        for body in bodies:
            with self.subTest(body=body):
                clean, meta = extract(page('<p>Начало.</p><br><code>'+body+'</code><br><p>Вывод.</p>'), URL)
                self.assertEqual(clean.raw.count('[КОД]'), 1)
                self.assertEqual(clean.code_blocks, 1)
                self.assertIn('Начало.', clean.raw)
                self.assertIn('Вывод.', clean.raw)
                self.assertNotIn('worker_id', clean.raw)
                self.assertEqual(meta['masked_formatted_code_blocks'], 1)

    def test_formatted_inline_identifier_does_not_hide_an_instruction(self):
        source = page('<br><code><nobr>client&gt;</nobr> STATUS;<br><strong>Active_Workers: 7</strong>'
                      '<br><br>Добавьте в секцию [worker] имя <nobr>node-2</nobr>:</code><br>')
        clean, meta = extract(source, URL)
        self.assertIn('Добавьте в секцию [worker] имя node-2:', clean.raw)
        self.assertEqual(clean.raw.count('[КОД]'), 1)
        self.assertNotIn('Active_Workers', clean.raw)
        self.assertEqual(meta['preserved_formatted_code_prose_groups'], 1)
        self.assertEqual(meta['formatted_code_prose_review_required'], 1)

    def test_code_prose_code_order_and_single_mask_for_adjacent_program_groups(self):
        source = page('<br><code><nobr>client&gt;</nobr> SAVE;<br><br>worker_id = 7;<br><br>'
                      'Теперь проверьте результат.<br><br><strong>client&gt;</strong> CHECK;</code><br>')
        clean, _ = extract(source, URL)
        self.assertEqual(clean.raw.count('[КОД]'), 2)
        self.assertIn('[КОД]\n\nТеперь проверьте результат.\n\n[КОД]', clean.raw)

    def test_ambiguous_single_line_boundary_does_not_erase_own_prose(self):
        source = page('<br><code><nobr>client&gt;</nobr> RUN;<br>Теперь сохраните результат.</code><br>')
        old, _ = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertEqual(clean, old)
        self.assertIn('Теперь сохраните результат.', clean.raw)
        self.assertEqual(meta['unresolved_formatted_code_blocks'], 1)

    def test_inline_typed_unknown_and_credited_roles_keep_old_bytes(self):
        bodies = [
            '<p>Встроенный <code><strong>worker_id = 7</strong></code> параметр.</p>',
            '<br><code class="language-python"><strong>worker_id = 7</strong><br><br>Своя инструкция.</code><br>',
            '<br><code><strong>Просто авторское пояснение.</strong></code><br>',
            '<br><code><a href="https://example.org/author">Автор</a><br>worker_id = 7</code><br>',
            '<br><code><strong itemprop="author">worker_id = 7</strong></code><br>',
            '<br><code><span class="comment">Это комментарий программы.</span><br><nobr>client&gt;</nobr> RUN;</code><br>',
            '<br><code><strong>client&gt;</strong> RUN;<br><br>Note the changed order.</code><br>',
            '<br><code><strong onclick="run()">worker_id = 7</strong></code><br>',
        ]
        for body in bodies:
            with self.subTest(body=body):
                source = page(body)
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_previously_recovered_prose_and_old_versions_stay_unchanged(self):
        source = page('<br><code>client&gt; SAVE;<br><br>Теперь проверьте результат.</code><br>')
        old, _ = previous(source, URL)
        clean, meta = extract(source, URL)
        self.assertEqual(clean, old)
        self.assertEqual(meta['masked_formatted_code_blocks'], 0)
        self.assertEqual(meta['clean_version'], VERSION)

    def test_other_hosts_do_not_gain_a_new_role(self):
        source = page('<br><code><strong>worker_id = 7</strong></code><br>')
        url = 'https://example.org/post'
        self.assertEqual(extract(source, url)[0], previous(source, url)[0])

    def test_real_builder_masks_only_typed_listing_and_keeps_own_instruction(self):
        from test_cc_clean_version import CleanVersionBuildTest
        selected, summary, raw, _, _ = CleanVersionBuildTest().run_build(
            VERSION, host='habr.com', config_extra={'completeness_policy': 'explicit-source-cut-v1'},
            source=page('<p>Самостоятельное техническое объяснение.</p><br><code>'
                        '<nobr>client&gt;</nobr> STATUS;<br><br>'
                        'Добавьте в секцию [worker] новое имя:</code><br><p>Авторский вывод.</p>'))
        self.assertEqual(len(selected), 1)
        self.assertEqual(summary['clean_version'], VERSION)
        self.assertEqual(selected[0]['extraction_metadata']['masked_formatted_code_blocks'], 1)
        self.assertEqual(raw[0].count('[КОД]'), 1)
        self.assertIn('Добавьте в секцию [worker] новое имя:', raw[0])

    def test_real_builder_preserves_blogspot_primary_binding_guard(self):
        from test_blogspot_post import page as blog_page
        from test_cc_clean_version import CleanVersionBuildTest
        selected, summary, _, _, _ = CleanVersionBuildTest().run_build(
            VERSION, host='example.blogspot.com', source=blog_page(title='<h3>Неопределённая шапка</h3>'))
        self.assertEqual(selected, [])
        self.assertEqual(summary['blogspot_unbound_primary_post'], 1)


if __name__ == '__main__':
    unittest.main()
