import unittest
from lxml import html
from bench.candidates.diagnostic_outputs import repair, extract, VERSION
from bench.candidates.struck_text import extract as previous
from unittest.mock import patch
import test_cc_clean_version as build_tests

class DiagnosticOutputTests(unittest.TestCase):
 def check(self,body,expected):
  main=html.fromstring('<article>'+body+'</article>');before=html.tostring(main);counts=repair(main)
  self.assertEqual(len(counts[0]),expected)
  if not expected:self.assertEqual(html.tostring(main),before)
  return main,counts
 def test_explicit_error_keeps_message_and_neighbours(self):
  m,_=self.check('<p>Получаем сообщение об ошибке</p><pre>Unexpected token near closing bracket.</pre><p>Продолжение объяснения.</p>',1)
  self.assertFalse(m.xpath('.//pre'));self.assertEqual(m.xpath('./p/text()'),['Получаем сообщение об ошибке','Unexpected token near closing bracket.','Продолжение объяснения.'])
 def test_single_code_table_output_can_be_unwrapped(self):
  m,_=self.check('<p>Получаем сообщение об ошибке:</p><table class="code"><tr><td><pre>Error: missing argument</pre></td></tr></table><p>Дальнейшие действия.</p>',1)
  self.assertFalse(m.xpath('.//table'));self.assertEqual(m.xpath('./p/text()')[-2:],['Error: missing argument','Дальнейшие действия.'])
 def test_real_program_stays_maskable(self):
  self.check('<p>Получаем сообщение об ошибке</p><pre>throw new Error("missing argument");</pre>',0)
 def test_program_language_is_not_overridden(self):
  self.check('<p>Error message:</p><pre class="language-python">UnexpectedToken</pre>',0)
 def test_mixed_command_and_output_is_not_split_by_guess(self):
  self.check('<p>Получаем сообщение об ошибке</p><pre>utility --run\nError: missing argument</pre>',0)
 def test_quote_and_navigation_are_not_recovered(self):
  for role in ['blockquote','nav']:
   with self.subTest(role=role):self.check('<'+role+'><p>Error message:</p><pre>Error: missing argument</pre></'+role+'>',0)
 def test_prose_in_table_cannot_be_dropped(self):
  self.check('<p>Error message:</p><table class="code"><tr><td>Сохранить эту строку.<pre>Error: missing argument</pre></td></tr></table>',0)
 def test_no_error_introduction_leaves_source_unchanged(self):
  self.check('<p>Рассмотрим такой пример.</p><pre>Error: missing argument</pre>',0)

 def test_table_width_is_cosmetic(self):
  m,_=self.check('<p>Error message:</p><table class="code" width="100%"><tr><td><pre>Error: missing argument</pre></td></tr></table>',1)
  self.assertEqual(m.xpath('./p/text()')[-1],'Error: missing argument')
 def test_width_does_not_override_hidden_style(self):
  self.check('<p>Error message:</p><table class="code" width="100%" style="display:none"><tr><td><pre>Error: missing argument</pre></td></tr></table>',0)

 def test_hidden_introduction_does_not_authorize_output(self):
  self.check('<p hidden>Error message:</p><pre>Error: missing argument</pre>',0)
  self.check('<p style="display:none">Error message:</p><pre>Error: missing argument</pre>',0)
 def test_shell_prompt_and_untyped_function_stay_programs(self):
  for line in ['$ tool --error', 'report_error("unexpected")', 'assert "unexpected"']:
   with self.subTest(line=line):self.check('<p>Error message:</p><pre>'+line+'</pre>',0)


def page(body):
 return ('<html><head><meta name="author" content="Автор Примеров"></head><body>'
         '<h1>Проверка результата</h1><div id="post-content-body">'
         '<p>Самостоятельное объяснение результата.</p>'+body+'</div></body></html>')

URL='https://habr.com/ru/articles/123/'
BODY='<p>Получаем сообщение об ошибке:</p><table class="code" width="100%"><tr><td><pre>Error: missing argument</pre></td></tr></table><p>Продолжение объяснения.</p>'

class DiagnosticExtractionTests(unittest.TestCase):
 def test_reextraction_preserves_other_prose_code_attribution_and_old_version(self):
  source=page(BODY+'<pre>print("a separate program")</pre>');before,old=previous(source,URL);clean,meta=extract(source,URL)
  self.assertIn('Error: missing argument',clean.raw);self.assertEqual(clean.code_blocks,before.code_blocks-1)
  self.assertIn('[КОД]',clean.raw);self.assertIn('Продолжение объяснения.',clean.raw)
  for key in ['author','author_method','title','date','extraction_method']:self.assertEqual(meta.get(key),old.get(key))
  self.assertEqual(meta['recovered_diagnostic_messages'],1);self.assertEqual(meta['diagnostic_messages_review_required'],1);self.assertEqual(meta['clean_version'],VERSION)
  self.assertEqual(previous(source,URL),(before,old))
 def test_ambiguous_duplicate_message_keeps_previous_bytes(self):
  for body in [BODY+BODY, '<p>Error: missing argument</p>'+BODY]:
   source=page(body);before,_=previous(source,URL);clean,meta=extract(source,URL)
   self.assertEqual(clean,before);self.assertEqual(meta['recovered_diagnostic_messages'],0);self.assertGreater(meta['unresolved_diagnostic_messages'],0)
 def test_unexpected_content_metadata_or_code_change_rolls_back(self):
  source=page(BODY);before,old=previous(source,URL);good,goodmeta=extract(source,URL)
  for after,metadata in [(before.__class__('Потерянный контекст.\n','Потерянный контекст.\n',before.code_blocks-1),old), (good,old|{'author':'Другой автор'}), (before,old)]:
   with self.subTest(metadata=metadata.get('author')):
    with patch('bench.candidates.diagnostic_outputs.previous',side_effect=[(before,old),(after,metadata)]):clean,meta=extract(source,URL)
    self.assertEqual(clean,before);self.assertEqual(meta['recovered_diagnostic_messages'],0);self.assertEqual(meta['unresolved_diagnostic_messages'],1)
 def test_unbound_body_returns_previous_bytes(self):
  source=page(BODY);before,_=previous(source,URL)
  with patch('bench.candidates.diagnostic_outputs.choose_main',return_value=(None,'none')), patch('bench.candidates.diagnostic_outputs.choose_editorial_main',return_value=(None,'none')):clean,meta=extract(source,URL)
  self.assertEqual(clean,before);self.assertEqual(meta['recovered_diagnostic_messages'],0)
 def test_builder_requires_explicit_new_candidate(self):
  selected,summary,raw,_,_=build_tests.CleanVersionBuildTest.run_build(self,VERSION,host='habr.com',source=page(BODY),config_extra={'completeness_policy':'explicit-source-cut-v1'})
  self.assertEqual(len(selected),1);self.assertIn('Error: missing argument',raw[0]);self.assertEqual(summary['clean_version'],VERSION);self.assertEqual(selected[0]['extraction_metadata']['recovered_diagnostic_messages'],1)

if __name__=='__main__':unittest.main()
