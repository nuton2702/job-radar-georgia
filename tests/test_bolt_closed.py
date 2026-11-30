import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from radar import check_bolt_page,apply_result

class Client:
    def __init__(self,code,body):self.response=(code,body)
    def get(self,url):return self.response

class BoltClosure(unittest.TestCase):
    def result(self,code,body):
        return check_bolt_page({'url':'https://bolt.eu/en/careers/positions/test/'},Client(code,body))[0]
    def test_explicit_closure(self):
        self.assertEqual(self.result(200,'<h1>This position is no longer available</h1>'),'closed')
    def test_translation_in_script_is_not_closure(self):
        self.assertEqual(self.result(200,'<script><h1>This position is no longer available</h1></script><h1>Support Specialist</h1>'),'unavailable')
    def test_http_errors_do_not_close(self):
        for code in (403,429,500):self.assertEqual(self.result(code,'<h1>Job closed</h1>'),'unavailable')
    def test_missing_requires_repeated_evidence(self):
        self.assertEqual(self.result(404,''),'missing')
    def test_explicit_closure_preserves_verification_date(self):
        r={'id':'test','status':'verified','last_verified_at':'2026-11-27T06:00:00Z'};h=[]
        apply_result(r,'closed','2026-11-30T09:00:00Z','Explicit closure','https://bolt.eu/',h)
        self.assertEqual(r['status'],'closed')
        self.assertEqual(r['last_verified_at'],'2026-11-27T06:00:00Z')
        self.assertEqual(h[-1]['outcome'],'closed')
