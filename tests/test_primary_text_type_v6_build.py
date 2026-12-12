"""Review-required учитывается до очистки, дедупликации и квот."""
import unittest
from unittest.mock import patch
from bench.candidates import caption_presence as candidate
from bench import primary_text_type_v6 as policy
import test_cc_clean_version as fixture
from test_primary_text_type_v6 import EVENT, SALE, publisher
from test_publication_body import zavtra


class PrimaryTextV6BuildTest(unittest.TestCase):
    def run_build(self, source, selected_policy=policy.POLICY, host='xakep.ru'):
        return fixture.CleanVersionBuildTest().run_build(candidate.VERSION, host=host, source=source,
            config_extra={'primary_text_policy': selected_policy, 'max_words': 100000})

    def test_actual_announcement_holds_precede_extraction_and_dedup(self):
        for source in [publisher(EVENT,'Компания проводит технический тур'),
                       publisher(SALE,'Новая книга об устройстве систем')]:
            with self.subTest(source=source), patch.object(candidate,'extract',side_effect=AssertionError('hold extracted')), \
                 patch.object(fixture.build,'deduplicate',wraps=fixture.build.deduplicate)as dedup:
                selected,summary,raw,norm,_=self.run_build(source)
                self.assertEqual(selected,[]);self.assertEqual(raw,[]);self.assertEqual(norm,[])
                self.assertEqual(dedup.call_args.args[0],[])
                self.assertEqual(summary['primary_text_type_review_required'],1)
                self.assertEqual(summary['primary_text_type:primary-announcement-review-required'],1)

    def test_each_review_status_is_separate_from_a_quality_rejection(self):
        source=publisher('<p>Автор объясняет результаты исследования.</p>','Результаты')
        for status in policy.HOLD_STATUSES:
            with self.subTest(status=status),patch.object(policy,'review',return_value=dict(policy=policy.POLICY,status=status,markers=['synthetic'],requires_review=True,quality_decision=None,admitted=False)), \
                 patch.object(candidate,'extract',side_effect=AssertionError('hold extracted')):
                selected,summary,_,_,_=self.run_build(source)
                self.assertEqual(selected,[]);self.assertEqual(summary['primary_text_type_review_required'],1)

    def test_normal_authored_article_keeps_bytes_metadata_and_roles(self):
        source=publisher('<p>Мы сопоставили результаты.</p><blockquote>Чужое мнение.</blockquote>'
                         '<p>Здесь собственное подробное объяснение автора.</p>','Разбор систем')
        before=self.run_build(source,'explicit-primary-text-v5');after=self.run_build(source)
        self.assertEqual(len(after[0]),1);self.assertEqual(after[2:4],before[2:4])
        for key in ['raw_sha256','sha256','warc_sha256','extraction_metadata']:
            self.assertEqual(after[0][0][key],before[0][0][key])
        self.assertEqual(after[0][0]['primary_text_review'],before[0][0]['primary_text_review']|dict(policy=policy.POLICY))

    def test_old_policy_and_old_determined_rejection_are_preserved(self):
        source=publisher(EVENT,'Компания проводит технический тур')
        selected,summary,_,_,_=self.run_build(source,'explicit-primary-text-v5')
        self.assertEqual(len(selected),1)
        self.assertEqual(summary.get('primary_text_type_review_required',0),0)
        source=zavtra('<p>Полный фрагмент.</p>','Из книги Условного Автора «Системы»')
        with patch.object(candidate,'extract',side_effect=AssertionError('old rejection extracted')):
            selected,summary,_,_,_=self.run_build(source,host='zavtra.ru')
        self.assertEqual(selected,[]);self.assertEqual(summary['primary_text_type:explicit-primary-book-excerpt'],1)
        self.assertEqual(summary.get('primary_text_type_review_required',0),0)


if __name__=='__main__':unittest.main()
