"""Синтетические проверки контекста говорящего и подписи с датировкой."""
import unittest
from unittest.mock import patch

from bench.candidates.norm_extraction import extract, recover, _extract_captions
from bench.candidates.caption_tables import extract as previous
from bench.candidates.native_context_repairs import recover as repair_context
from test_publication_body import zavtra

T = 'https://journal.tinkoff.ru/example'
Z = 'https://zavtra.ru/blogs/example'
NAME = 'Анна Примерова'
POSITION = 'два года живёт в другом городе'
LABEL = 'Илл. Неизвестный мастер. Прогулка у реки. 1830-е гг.'


def story(name=NAME, position=POSITION, text='Слова участницы. «Свою речь сохраняю».'):
    return ('<div class="highlight highlight--with-author highlight--with-heading"><div class="with-aside">'
            '<h2 class="heading">Рассказ участницы</h2>'
            '<div class="article-author article-author--unlinked" itemscope itemprop="author" itemtype="http://schema.org/Person">'
            '<div class="article-author__img-wrapper"><img src="portrait.png" alt=""></div>'
            '<div class="article-author__text"><div class="article-author__name" itemprop="name">' + name
            + '</div><div class="article-author__position">' + position + '</div></div></div>'
            '<p class="paragraph">' + text + '</p></div></div>')


def page(body):
    return ('<html><head><meta name="author" content="Автор Примеров"></head><body><article>'
            '<h1>Несколько рассказов</h1><div class="article-body"><p>Введение.</p>' + body
            + '<p>Авторский вывод.</p><pre>print(1)</pre></div></article></body></html>')


def gallery(label=LABEL):
    return ('<p><strong>' + label + '</strong></p><div class="photogall" contenteditable="false" '
            'data-pg="gallery-data"><img src="illustration.png"></div>')


class NativeContextRepairsTest(unittest.TestCase):
    def test_guest_context_restored_with_native_words_and_primary_author_unchanged(self):
        source = page(story())
        old, before = previous(source, T)
        self.assertNotIn(NAME, old.raw)
        clean, meta = extract(source, T)
        self.assertIn(NAME + '\n\n' + POSITION, clean.raw)
        self.assertEqual(clean.raw.replace(NAME + '\n\n' + POSITION + '\n\n', ''), old.raw)
        self.assertIn('«Свою речь сохраняю».', clean.raw)
        self.assertEqual(meta['restored_native_speaker_attributions'], 1)
        self.assertEqual(meta['unresolved_native_context_repairs'], 0)
        self.assertEqual(clean.code_blocks, old.code_blocks)
        self.assertEqual(previous(source, T), (old, before))
        for k in ('author', 'author_method', 'title', 'date', 'extraction_method'):
            self.assertEqual(meta.get(k), before.get(k))
        self.assertNotEqual(meta.get('author'), NAME)
        self.assertLess(clean.raw.index('Рассказ участницы'), clean.raw.index(NAME))
        self.assertLess(clean.raw.index(POSITION), clean.raw.index('Слова участницы.'))

    def test_multiple_speakers_and_soft_hyphen_keep_each_context(self):
        second = 'Ирина Проверова'
        source = page(story() + story(second, 'живёт в ма\u00adленьком городе', 'Второй рассказ.'))
        clean, meta = extract(source, T)
        self.assertEqual(meta['restored_native_speaker_attributions'], 2)
        self.assertIn('ма\u00adленьком', clean.raw)
        self.assertIn('маленьком', clean.norm)
        self.assertLess(clean.raw.index(NAME), clean.raw.index(second))
        self.assertLess(clean.raw.index(second), clean.raw.index('Второй рассказ.'))

    def test_header_byline_primary_author_and_missing_heading_or_bio_not_promoted(self):
        for body in [story().replace('Анна Примерова', 'Автор Примеров'),
                     story(position=''), story().replace('<h2 class="heading">Рассказ участницы</h2>', ''),
                     story().replace('highlight--with-heading', 'other-layout')]:
            with self.subTest(body=body):
                source = page(body)
                self.assertEqual(extract(source, T)[0], previous(source, T)[0])
                self.assertEqual(extract(source, T)[1]['restored_native_speaker_attributions'], 0)

    def test_hidden_or_unsafe_speaker_context_is_not_recovered(self):
        for old, new in [('<div class="with-aside">', '<div class="with-aside" hidden>'),
                         ('class="article-author__text"', 'class="article-author__text" style="display:none"'),
                         ('class="article-author__position"', 'class="article-author__position" aria-hidden="true"'),
                         ('itemscope itemprop="author"', 'onclick="handler()" itemscope itemprop="author"')]:
            with self.subTest(new=new):
                source = page(story().replace(old, new))
                self.assertEqual(extract(source, T)[0], previous(source, T)[0])
                self.assertEqual(extract(source, T)[1]['restored_native_speaker_attributions'], 0)

    def test_meaningful_illustration_caption_and_date_are_restored(self):
        source = zavtra('<p>До иллюстрации.</p>' + gallery() + '<p>После иллюстрации.</p>')
        old, before = previous(source, Z)
        self.assertNotIn('1830-е', old.raw)
        clean, meta = extract(source, Z)
        self.assertIn(LABEL, clean.raw)
        self.assertEqual(clean.raw.replace(LABEL + '\n\n', ''), old.raw)
        self.assertEqual(meta['restored_mixed_illustration_captions'], 1)
        self.assertEqual(meta['unresolved_native_context_repairs'], 0)
        self.assertEqual(previous(source, Z), (old, before))
        self.assertLess(clean.raw.index('До иллюстрации'), clean.raw.index(LABEL))
        self.assertLess(clean.raw.index(LABEL), clean.raw.index('После иллюстрации'))

    def test_pure_credit_quote_and_untyped_gallery_do_not_get_new_permission(self):
        for body in [gallery('Илл. Анна Примерова'), '<blockquote>' + gallery() + '</blockquote>',
                     gallery().replace('class="photogall"', 'class="unknown"'),
                     gallery().replace('data-pg="gallery-data"', ''),
                     gallery().replace('contenteditable="false"', 'contenteditable="true"'),
                     gallery().replace('class="photogall"', 'class="photogall" hidden'),
                     gallery().replace('class="photogall"', 'class="photogall" style="display:none"'),
                     gallery().replace('<p><strong>', '<p hidden><strong>')]:
            with self.subTest(body=body):
                source = zavtra(body)
                self.assertEqual(extract(source, Z)[0], previous(source, Z)[0])
                self.assertEqual(extract(source, Z)[1]['restored_mixed_illustration_captions'], 0)

    def test_preservation_failure_rolls_back_to_input_and_keeps_hold(self):
        source = page(story());before, meta = _extract_captions(source, T)
        clean, new = repair_context(source, T, before, meta, extractor=lambda *args: (before, meta))
        self.assertEqual(clean, before)
        self.assertEqual(new['restored_native_speaker_attributions'], 0)
        self.assertEqual(new['unresolved_native_context_repairs'], 1)
        with self.assertRaises(ValueError):
            repair_context(source, T, before, meta | {'clean_version': 'wrong'}, extractor=_extract_captions)

    def test_verified_cache_and_fresh_extraction_are_equivalent(self):
        source = page(story());before, metadata = previous(source, T)
        self.assertEqual(recover(source, T, before, metadata), extract(source, T))


if __name__ == '__main__':
    unittest.main()
