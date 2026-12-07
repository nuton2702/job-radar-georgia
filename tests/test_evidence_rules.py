import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from radar import ROOT, SourceError, apply_result, run
from posting_checks import check_posting
from review_rules import deadline_passed, jobsge_deadline, preserve_reviewed_fields, source_coverage


class EvidenceRules(unittest.TestCase):
    def test_coverage_does_not_treat_error_or_page_as_discovery(self):
        src = [{'id': 'jobs', 'adapter': 'jobsge', 'enabled': True},
               {'id': 'linkedin', 'adapter': 'public_page', 'enabled': True},
               {'id': 'partial', 'adapter': 'lever', 'enabled': True}]
        history = [{'run_at': '2026-12-04T06:00:00Z', 'results': [{'source_id': 'jobs', 'status': 'ok'}]}]
        latest = [{'source_id': 'jobs', 'status': 'error'}, {'source_id': 'linkedin', 'status': 'ok'},
                  {'source_id': 'partial', 'status': 'ok'}, {'source_id': 'partial', 'status': 'detail_error'}]
        rows = {r['id']: r for r in source_coverage(src, history, latest, '2026-12-06T06:00:00Z')}
        self.assertEqual(rows['jobs']['status'], 'error')
        self.assertEqual(rows['jobs']['last_success_at'], '2026-12-04T06:00:00Z')
        self.assertEqual(rows['linkedin']['mode'], 'page')
        self.assertEqual(rows['partial']['status'], 'partial')
        self.assertIsNone(rows['partial']['last_success_at'])

    def test_deadline_is_inclusive_and_handles_year_rollover(self):
        end = jobsge_deadline('22 December', '10 January', '2027-01-04T12:00:00+04:00')
        self.assertTrue(end.startswith('2027-01-10T23:59:59'))
        self.assertFalse(deadline_passed(end, '2027-01-10T23:59:59+04:00'))
        self.assertTrue(deadline_passed(end, '2027-01-11T00:00:00+04:00'))
        self.assertIsNone(jobsge_deadline('22 December', '01 March 2026', '2027-01-04T12:00:00+04:00'))
        self.assertIsNone(jobsge_deadline('Unknown', '10 January', '2027-01-04T12:00:00+04:00'))

    def test_open_jobsge_page_does_not_override_deadline(self):
        class Client:
            def get(self, url):
                return 200, '<p>Ad title: Support</p><p>Provided By: Example</p><p>Published: 19 November / Deadline: 01 December</p>' + '<p>Application details. </p>' * 30
        job = dict(external_id='42', title='Support', company='Example', url='https://jobs.ge/en/?view=jobs&id=42')
        src = dict(adapter='jobsge', url='https://jobs.ge/en/')
        self.assertEqual(check_posting(job, src, Client(), at='2026-12-01T01:00:00Z')[0], 'verified')
        self.assertEqual(check_posting(job, src, Client(), at='2026-12-06T01:00:00Z')[0], 'closed')

    def test_refresh_preserves_reviewed_fields_and_error_does_not_close(self):
        class Client:
            def get(self, url):
                return 200, json.dumps([{'id':'a','text':'English Customer Support','hostedUrl':'https://jobs.lever.co/x/a','categories':{'location':'Georgia'},'workplaceType':'onsite'}])
        class Bad:
            def get(self, url):
                raise SourceError('temporary error')
        cfg = json.loads((ROOT / 'dist/data/search-config.json').read_text())
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            for name, value in dict(jobs=[], platforms=[], projects=[], **{'check-history': [], 'search-config': cfg,
                    'sources': [dict(id='example', company='Example', adapter='lever', enabled=True, url='https://api.lever.co/x')],
                    'update-status': {}}).items():
                (d / (name + '.json')).write_text(json.dumps(value))
            run(d, Client(), '2026-12-05T06:00:00Z')
            rows = json.loads((d / 'jobs.json').read_text())
            rows[0]['reviewed_fields'] = dict(languages='RU B2+ / EN B2+', work_format='Remote', current_url='https://example.com/apply')
            (d / 'jobs.json').write_text(json.dumps(rows))
            run(d, Client(), '2026-12-06T06:00:00Z')
            row = json.loads((d / 'jobs.json').read_text())[0]
            self.assertEqual((row['languages'], row['work_format'], row['current_url']), ('RU B2+ / EN B2+', 'Remote', 'https://example.com/apply'))
            run(d, Bad(), '2026-12-07T06:00:00Z')
            row = json.loads((d / 'jobs.json').read_text())[0]
            self.assertEqual(row['status'], 'needs_review')
            self.assertEqual(row['last_verified_at'], '2026-12-06T06:00:00Z')

    def test_manual_confirmation_survives_unavailable_source_only_while_fresh(self):
        at = '2026-12-07T07:00:00Z'
        rec = dict(id='manual', status='verified', manual_verified_at=at, last_verified_at=at)
        trail = []
        url = 'https://jobs.ge/en/?id=42&view=jobs'
        apply_result(rec, 'unavailable', '2026-12-08T07:00:00Z', 'HTTP 410', url, trail)
        self.assertEqual(rec['status'], 'verified')
        self.assertEqual(rec['last_check_result']['outcome'], 'unavailable')
        self.assertEqual(rec['last_verified_at'], at)
        closed = copy.deepcopy(rec)
        apply_result(closed, 'closed', '2026-12-08T08:00:00Z', 'Confirmed deadline passed', url, trail)
        self.assertEqual(closed['status'], 'closed')
        apply_result(rec, 'unavailable', '2026-12-09T07:00:00Z', 'HTTP 410', url, trail)
        self.assertEqual(rec['status'], 'needs_review')


if __name__ == '__main__':
    unittest.main()
