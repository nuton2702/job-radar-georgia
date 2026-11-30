import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from adapters import jobsge_missing_detail
from radar import HttpClient
class JobsGeRemoved(unittest.TestCase):
    def test_removed_codes(self):
        for code in (404,410):self.assertTrue(jobsge_missing_detail(code,''))
    def test_empty_template(self):
        self.assertTrue(jobsge_missing_detail(200,'<div>Ad title:</div><div>Provided By:</div><div>Published: / Deadline:</div><a>All Jobs</a>'))
    def test_active_and_failures(self):
        self.assertFalse(jobsge_missing_detail(200,'Ad title: Support Provided By: Employer Published: 1 November / Deadline: 30 November Description'))
        self.assertFalse(jobsge_missing_detail(200,''))
        self.assertFalse(jobsge_missing_detail(503,'Ad title: Provided By: Published: / Deadline:'))
    def test_missing_robots_does_not_block_posting(self):
        c=HttpClient({'jobs.ge'});calls=[]
        def raw(url):
            calls.append(url)
            return (410,'') if url.endswith('/robots.txt') else (200,'posting')
        c.raw=raw
        self.assertEqual(c.get('https://jobs.ge/en/?view=jobs&id=1'),(200,'posting'))
        self.assertEqual(len(calls),2)
