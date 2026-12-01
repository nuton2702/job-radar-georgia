import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from curated_sources import curated,softgarden
from radar import classify
class Client:
 def __init__(self,pages):self.pages=pages
 def get(self,url):return self.pages[url]
class SourceTests(unittest.TestCase):
 def test_softgarden_text_deadline_overrides_stale_schema(self):
  src=dict(id='tp',company='TP Georgia',url='https://example.test/en/vacancies')
  j=dict(title='English Back Office Expert',description='Please apply in English by 04.12.2020.',validThrough='2099-01-01T00:00:00Z',hiringOrganization={'name':'TP Georgia'},**{'@type':'JobPosting'})
  c=Client({src['url']:(200,'<a href="../job/123?l=en">Job</a>'),'https://example.test/job/123?l=en':(200,'<script type="application/ld+json">'+json.dumps(j)+'</script>Apply Online')})
  self.assertEqual(softgarden(src,c),[]);self.assertEqual(src['_record_results']['123']['outcome'],'closed')
 def test_curated_closure_and_error(self):
  p=dict(external_id='1',title='Support',url='https://example.test/job',open_markers=['Apply'])
  for code,body,outcome in [(200,'<h1>Support</h1>No longer accepting applications','closed'),(503,'','unavailable'),(200,'<h1>Other</h1>Apply','unavailable')]:
   src=dict(id='x',postings=[p]);self.assertEqual(curated(src,Client({p['url']:(code,body)})),[]);self.assertEqual(src['_record_results']['1']['outcome'],outcome)
 def test_only_explicit_entry_role_exception(self):
  cfg=json.loads((Path(__file__).resolve().parents[1]/'dist/data/search-config.json').read_text())
  for title,expected in [('Support Manager – Junior',True),('Senior Support Manager',False),('Support Manager',False)]:
   rec=dict(title=title,company='SOFTSWISS',geography='Georgia',description='',work_format='Unknown',employment_type='Full-time')
   self.assertEqual(classify(rec,cfg) is not None,expected)
if __name__=='__main__':unittest.main()
