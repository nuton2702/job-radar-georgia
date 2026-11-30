import sys,unittest,json,tempfile,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from posting_checks import check_posting
from radar import run,ROOT
class Client:
    def __init__(self,response,final=None):self.response=response;self.final_urls=final or {}
    def get(self,url):return self.response
class PostingChecks(unittest.TestCase):
    job={'id':'j','title':'Support Agent','company':'Example','external_id':'123','url':'https://jobs.ge/en/?view=jobs&id=123','source_id':'jobsge'}
    src={'id':'jobsge','company':'Jobs.ge','adapter':'jobsge','url':'https://jobs.ge/en/','enabled':True}
    def test_sitewide_410_does_not_close_jobs(self):
        self.assertEqual(check_posting(self.job,self.src,Client((410,'')),False)[0],'unavailable')
        self.assertEqual(check_posting(self.job,self.src,Client((410,'')),True)[0],'missing')
    def test_empty_posting_is_missing(self):
        body='Ad title: Provided By: Published: / Deadline: All Jobs'
        self.assertEqual(check_posting(self.job,self.src,Client((200,body)),False)[0],'missing')
    def test_workable_explicit_redirect(self):
        j=dict(self.job,url='https://apply.workable.com/j/ABC')
        c=Client((200,''),{j['url']:'https://apply.workable.com/company/?not_found=true'})
        self.assertEqual(check_posting(j,dict(self.src,adapter='workable'),c)[0],'closed')
    def test_full_run_checks_saved_job_despite_failed_discovery(self):
        class DiscoveryFails:
            def get(self,url):
                if '?view=jobs' in url:return 200,'Ad title: Support Agent Provided By: Example Published: 1 November / Deadline: 30 December '+('Customer support duties. '*20)
                return 503,''
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            for name in ('search-config.json','update-status.json'):shutil.copy(ROOT/'dist/data'/name,d/name)
            for name,data in [('jobs.json',[dict(self.job,status='needs_review')]),('sources.json',[self.src]),('platforms.json',[]),('projects.json',[]),('check-history.json',[])]:
                (d/name).write_text(json.dumps(data))
            run(d,DiscoveryFails(),'2026-11-30T10:00:00Z')
            job=json.loads((d/'jobs.json').read_text())[0]
            self.assertEqual(job['status'],'verified')
            self.assertIn('Direct Jobs.ge',job['last_check_result']['evidence'])
