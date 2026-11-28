import unittest
from html import escape

from bench.candidates.formatted_code import extract as previous
from bench.candidates.command_reference import VERSION, extract, reference_lines
from test_publication_body import xakep
from test_technical_markup import listing

URL = 'https://xakep.ru/example-reference/'
REFERENCE = ('inspect <group>', '    показ текущих значений для выбранной группы',
             '    <group> := [primary|secondary]', '        primary — основная группа',
             '        secondary — дополнительная группа',
             'store <group> <delay> [end]', '    сохранение выбранных значений в память',
             '    <delay> — интервал ожидания в секундах',
             '    end — необязательный признак завершения ввода',
             'activate', '    примените сохраненные значения перед следующим запуском')


def reference(lines=REFERENCE):
    return listing(tuple(escape(line) for line in lines))


class CommandReferenceTest(unittest.TestCase):
    def test_entire_reference_survives_between_two_real_programs(self):
        source = xakep('<p>Перед примером.</p>'+listing()+
                       '<p>Описание команд для работы с настройками.</p>'+reference()+
                       '<p>После справки.</p>'+listing(('value = 7;',)))
        old, _ = previous(source, URL); clean, meta = extract(source, URL)
        self.assertEqual(old.code_blocks, 3)
        self.assertEqual(clean.code_blocks, 2)
        self.assertEqual(clean.raw.count('[КОД]'), 2)
        self.assertNotIn('показ текущих значений', old.raw)
        for line in REFERENCE:
            self.assertIn(line.strip(), clean.raw)
        self.assertLess(clean.raw.index('inspect <group>'), clean.raw.index('activate'))
        self.assertIn('После справки.', clean.raw)
        self.assertEqual(meta['preserved_command_reference_blocks'], 1)
        self.assertEqual(meta['preserved_command_reference_lines'], len(REFERENCE))
        self.assertEqual(meta['command_reference_review_required'], 1)
        self.assertEqual(meta['clean_version'], VERSION)

    def test_comments_literals_operators_and_partial_references_stay_masked(self):
        for extra in ['    // Русский комментарий программы.', '    # Русский комментарий программы.',
                      '    "Русская строка программы."', "    'Русская строка программы.'",
                      '    value = 2; // русское пояснение', '    return значение функции;',
                      'execute()', '    Unknown English instruction.']:
            with self.subTest(extra=extra):
                source = xakep('<p>Описание команд.</p>'+reference(REFERENCE+(extra,)))
                clean, meta = extract(source, URL)
                self.assertEqual(clean, previous(source, URL)[0])
                self.assertEqual(meta['preserved_command_reference_blocks'], 0)
                self.assertEqual(meta['unresolved_command_reference_blocks'], 1)

    def test_each_command_needs_its_own_explanation_and_one_has_parameters(self):
        for lines in [('first', 'second', '    Полное пояснение второй команды.'),
                      ('first', '    Свое пояснение первой команды.', 'second', '    Пояснение второй команды.'),
                      ('inspect <group>', '    Свое пояснение первой команды.', 'second'),
                      ('inspect <group>', '    Свое пояснение единственной команды.')]:
            with self.subTest(lines=lines):
                self.assertFalse(reference_lines(lines))

    def test_program_output_and_missing_context_do_not_become_prose(self):
        for context in ['Вывод команды help: описание команд.', 'Программа выведет список команд.',
                        'Результат: описание параметров.', 'Пример программы.', '']:
            with self.subTest(context=context):
                source=xakep('<p>'+context+'</p>'+reference())
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_unsafe_unknown_and_foreign_attribution_markup_is_not_repaired(self):
        base = reference()
        for block in [base.replace('class="highlight shell"', 'class="highlight shell" cite="https://example.org/source"'),
                      base.replace('class="token"', 'class="token" itemprop="author"', 1),
                      base.replace('class="token"', 'class="token" onclick="run()"', 1),
                      base.replace('<span class="token">', '<span class="token" data-other="yes">', 1),
                      base.replace('class="token"', 'class="string"', 1),
                      base.replace('class="token"', 'class="comment"', 1),
                      base.replace('class="token"', 'class="s2"', 1),
                      base.replace('    показ текущих', '    показ<br> текущих', 1),
                      base.replace('class="l l2"', 'class="l l7"'),
                      base.replace('<div class="wrapper">', '<div class="other">')]:
            with self.subTest(block=block):
                source=xakep('<p>Описание команд.</p>'+block)
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])

    def test_quotes_tables_inline_and_other_hosts_keep_previous_bytes(self):
        for body in ['<blockquote><p>Описание команд.</p>'+reference()+'</blockquote>',
                     '<table><tr><td><p>Описание команд.</p>'+reference()+'</td></tr></table>',
                     '<p>Описание команд.'+reference()+'</p>']:
            with self.subTest(body=body):
                source=xakep(body)
                self.assertEqual(extract(source, URL)[0], previous(source, URL)[0])
        source=xakep('<p>Описание команд.</p>'+reference())
        self.assertEqual(extract(source, 'https://example.org/post')[0], previous(source, 'https://example.org/post')[0])

    def test_real_builder_preserves_reference_and_records_its_review_requirement(self):
        from test_cc_clean_version import CleanVersionBuildTest
        selected, summary, raw, _, _ = CleanVersionBuildTest().run_build(
            VERSION, source=xakep('<p>Описание команд для работы с настройками.</p>'+reference()),
            config_extra={'completeness_policy':'explicit-source-cut-v1'})
        self.assertEqual(len(selected), 1)
        self.assertIn('примените сохраненные значения', raw[0])
        self.assertEqual(summary['clean_version'], VERSION)
        self.assertEqual(selected[0]['extraction_metadata']['command_reference_review_required'], 1)

    def test_real_builder_keeps_blogspot_primary_binding_guard(self):
        from test_blogspot_post import page
        from test_cc_clean_version import CleanVersionBuildTest
        selected, summary, _, _, _ = CleanVersionBuildTest().run_build(
            VERSION, host='example.blogspot.com', source=page(title='<h3>Неопределённая шапка</h3>'))
        self.assertEqual(selected, [])
        self.assertEqual(summary['blogspot_unbound_primary_post'], 1)


if __name__ == '__main__':
    unittest.main()
