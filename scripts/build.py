"""Generate a consistent, versioned frontend snapshot from working JSON."""
import hashlib,json
from review_rules import record_deadline, preserve_reviewed_fields, source_coverage
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];d=ROOT/'dist/data'
def read(n):return json.loads((d/n).read_text())
bundle={'jobs':read('jobs.json'),'platforms':read('platforms.json'),'excluded':read('excluded-platforms.json'),'projects':read('projects.json'),'update':read('update-status.json'),'config':read('search-config.json')}
for job in bundle['jobs']:
    preserve_reviewed_fields(job)
    if record_deadline(job):job['effective_deadline_at']=record_deadline(job)
status=bundle['update']
status['source_coverage']=source_coverage(read('sources.json'),read('source-history.json') if (d/'source-history.json').exists() else [],status.get('source_results',[]),status.get('last_run_at'))
bundle['version']=hashlib.sha256(json.dumps(bundle,sort_keys=True).encode()).hexdigest()[:16]
encoded=json.dumps(bundle,ensure_ascii=False,separators=(',',':'))
(d/'bundle.json').write_text(encoded)
(ROOT/'dist/data.js').write_text('window.RADAR_DATA='+encoded.replace('</','<\\/')+';')
print('Built',bundle['version'],len(bundle['jobs']),'jobs')
