"""Bounded official-board discovery and rechecks of manually reviewed postings."""
import copy,html,json,re
from datetime import datetime,timezone
from urllib.parse import urljoin,urlsplit

def page_text(body):
    from radar import text
    return text(re.sub(r'<(script|style|template)\b[^>]*>.*?</\1>','',body,flags=re.S|re.I))

def deadline_passed(value):
    return bool(value and datetime.fromisoformat(value.replace('Z','+00:00')) < datetime.now(timezone.utc))

def curated(src,client):
    from radar import SourceError
    out=[];src['_record_results']={}
    for saved in src['postings']:
        rec=copy.deepcopy(saved);url=rec['url'];identity=rec['external_id']
        try:
            code,body=client.get(url);clean=page_text(body)
            if code!=200:raise SourceError(f'HTTP {code}')
            headings=page_text(' '.join(re.findall(r'<h1\b[^>]*>(.*?)</h1>',body,re.S|re.I)))
            closed=bool(re.search(r'no longer accepting applications|vacancy (?:is )?closed|вакансия (?:находится в архиве|закрыта)',clean,re.I))
            if closed or deadline_passed(rec.get('deadline_at')):
                src['_record_results'][identity]=dict(outcome='closed',url=url,evidence='Explicit closure or reviewed application deadline passed');continue
            heading_title=page_text(rec.pop('heading_title',rec['title']))
            if not heading_title or heading_title.casefold() not in headings.casefold() or not all(m.casefold() in clean.casefold() for m in rec.pop('open_markers')):
                raise SourceError('Posting identity or application content changed; review required')
            rec.update(source_id=src['id'],source=urlsplit(url).hostname,evidence='Direct posting: matching heading, employer/requirements and application content; deadline not passed',kind='job')
            out.append(rec)
        except SourceError as e:
            src['_record_results'][identity]=dict(outcome='unavailable',url=url,evidence=str(e))
            src.setdefault('_detail_errors',[]).append(dict(url=url,error=str(e)))
    return out

def softgarden(src,client):
    from radar import SourceError,make_record,text
    code,body=client.get(src['url'])
    if code!=200:raise SourceError(f'HTTP {code}')
    links={re.search(r'/job/(\d+)',u)[1]:urljoin(src['url'],html.unescape(u)) for u in re.findall(r'href=[\"\x27]([^\"\x27]+/job/[^\"\x27]+)',body)}
    if not links:raise SourceError('No readable job links; no closures inferred')
    src['_record_results']={};out=[]
    for identity,url in list(links.items())[:30]:
        try:
            code,detail=client.get(url)
            if code!=200:raise SourceError(f'HTTP {code}')
            blobs=re.findall(r'<script[^>]*type=[\"\x27]application/ld\+json[\"\x27][^>]*>(.*?)</script>',detail,re.S|re.I)
            rows=[json.loads(x) for x in blobs];j=next((x for x in rows if isinstance(x,dict) and x.get('@type')=='JobPosting'),None)
            if not j or src['company'].casefold()!=j.get('hiringOrganization',{}).get('name','').casefold():raise SourceError('Missing matching JobPosting')
            description=text(j.get('description',''))
            deadline=re.search(r'apply.*?by\s+(\d{2})\.(\d{2})\.(\d{4})',description,re.I)
            end=f'{deadline[3]}-{deadline[2]}-{deadline[1]}T23:59:59+04:00' if deadline else j.get('validThrough')
            if deadline_passed(end):
                src['_record_results'][identity]=dict(outcome='closed',url=url,evidence='Application deadline in official posting passed');continue
            if 'Apply Online' not in page_text(detail):raise SourceError('No application action')
            address=j.get('jobLocation',{}).get('address',{})
            loc=', '.join(address.get(k,'') for k in ['addressLocality','addressCountry'])
            rec=make_record(src,identity,j['title'],url,loc,description,'Full-time' if 'FULL_TIME' in j.get('employmentType',[]) else 'Уточнить','Office' if re.search(r'location.*?office',description,re.I) else 'Unknown',j.get('datePosted'))
            rec.update(kind='job',evidence='Official career board plus matching JobPosting and application action; application deadline checked',deadline_at=end)
            # Reviewed factual annotations survive automatic source refreshes.
            rec.update(src.get('annotations',{}).get(identity,{}));out.append(rec)
        except (SourceError,ValueError,TypeError) as e:
            src['_record_results'][identity]=dict(outcome='unavailable',url=url,evidence=str(e))
            src.setdefault('_detail_errors',[]).append(dict(url=url,error=str(e)))
    return out
