"""Independent checks of saved postings, including when discovery fails."""
import json,re
from urllib.parse import urlsplit,parse_qs

def check_posting(job,src,client,list_healthy=False,at=None):
    from radar import text,SourceError,now_iso
    from review_rules import deadline_passed, jobsge_deadline
    at=at or now_iso()
    from adapters import jobsge_missing_detail
    kind=src['adapter']
    url=job.get('current_url') or job['url']
    if kind=='jobsge':
        identity=job.get('external_id') or parse_qs(urlsplit(url).query).get('id',[''])[0]
        if not identity.isdigit():return 'unavailable','Missing posting ID',url
        url=src['url'].split('?')[0]+'?view=jobs&id='+identity
    try:code,body=client.get(url)
    except SourceError as e:return 'unavailable','Direct posting check: '+str(e),url
    final_url=getattr(client,'final_urls',{}).get(url,url)
    if kind=='workable' and urlsplit(final_url).hostname=='apply.workable.com' and parse_qs(urlsplit(final_url).query).get('not_found')==['true']:
        return 'closed','Workable redirects this specific posting to not_found=true',url
    if code in (404,410):
        # A site-wide 410 must not close every posting. The list is the control.
        outcome='missing' if list_healthy else 'unavailable'
        return outcome,f'Direct posting HTTP {code}; source list healthy={list_healthy}',url
    if code!=200:return 'unavailable',f'Direct posting HTTP {code}',url
    visible=re.sub(r'<(script|style|template)\b[^>]*>.*?</\1>','',body,flags=re.S|re.I)
    clean=text(visible)
    if kind=='jobsge' and jobsge_missing_detail(code,body):
        return 'missing','Jobs.ge returned its empty posting template with no title, employer or dates',url
    headings=' '.join(text(x) for x in re.findall(r'<h[1-3]\b[^>]*>(.*?)</h[1-3]>',visible,re.S|re.I))
    if re.search(r'(?:job|position|vacancy)(?:\s+opening)?\s+(?:is\s+)?(?:no longer available|no longer open|has been filled|has been closed|not found)|no longer accepting applications',headings,re.I):
        return 'closed','Explicit closure on specific posting: '+headings[:400],url
    title=job.get('current_source',{}).get('title') or job['title']
    company=job.get('current_source',{}).get('company') or job['company']
    if kind=='jobsge' and all(label in clean for label in ('Ad title:','Provided By:','Deadline:')) and title.casefold() in clean.casefold() and company.casefold() in clean.casefold() and len(clean)>300:
        labels=re.search(r'Published:\s*([^/]+)\s*/\s*Deadline:\s*(\d{1,2}\s+[A-Za-z]+(?:\s+\d{4}\b)?)',clean)
        if labels and deadline_passed(jobsge_deadline(labels[1],labels[2],at),at):
            return 'closed','Application deadline on Jobs.ge has passed',url
        return 'verified','Direct Jobs.ge posting contains matching title, employer and description',url
    if kind=='pharmbills' and title.casefold() in headings.casefold() and '/apply/'+urlsplit(url).path.rstrip('/').split('/')[-1] in body:
        return 'verified','Direct Pharmbills posting has matching heading and specific application link',url
    for blob in re.findall(r'<script[^>]*type=[\"\x27]application/ld\+json[\"\x27][^>]*>(.*?)</script>',body,re.S|re.I):
        try:data=json.loads(blob)
        except ValueError:continue
        rows=data if isinstance(data,list) else data.get('@graph',[data]) if isinstance(data,dict) else []
        for row in rows:
            if not isinstance(row,dict) or row.get('@type')!='JobPosting':continue
            if text(row.get('title')).casefold()!=title.casefold():continue
            if company.casefold() not in json.dumps(row.get('hiringOrganization',{})).casefold():continue
            if deadline_passed(row.get('validThrough'),at):return 'closed','JobPosting validThrough has passed',url
            if text(row.get('title')).casefold()==title.casefold() and text(row.get('description')) and company.casefold() in json.dumps(row.get('hiringOrganization',{})).casefold():
                return 'verified','Specific posting contains matching JobPosting title and employer',url
    return 'unavailable','Direct posting was retrieved but identity/open status could not be confirmed',url