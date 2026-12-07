"""Evidence rules shared by scanner and publication."""
import re
from datetime import date, datetime, time, timedelta, timezone

TBILISI = timezone(timedelta(hours=4))
MONTHS = 'january february march april may june july august september october november december'.split()
MANUAL_FIELDS = ('languages', 'work_format', 'current_url')

def deadline_passed(value, at):
    if not value:
        return False
    try:
        end = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if end.tzinfo is None:
            end = (datetime.combine(end.date(), time.max) if len(value) == 10 else end).replace(tzinfo=TBILISI)
        return end < datetime.fromisoformat(at.replace('Z', '+00:00'))
    except (AttributeError, TypeError, ValueError):
        return False

def fresh_manual_confirmation(record, checked_at):
    """Keep recent human evidence through an unavailable source, not explicit closure."""
    try:
        manual = datetime.fromisoformat(record['manual_verified_at'].replace('Z', '+00:00'))
        now = datetime.fromisoformat(checked_at.replace('Z', '+00:00'))
        return timedelta(0) <= now - manual < timedelta(hours=48)
    except (KeyError, AttributeError, TypeError, ValueError):
        return False

def jobsge_deadline(published, deadline, observed_at):
    """Infer year only from two date labels and the known observation date."""
    try:
        observed = datetime.fromisoformat(observed_at.replace('Z', '+00:00')).astimezone(TBILISI).date()
        def parts(label):
            m = re.fullmatch(r'\s*(\d{1,2})\s+([a-z]+)(?:\s+(\d{4}))?\s*', label, re.I)
            if not m:
                raise ValueError('Unrecognized date label')
            return (MONTHS.index(m[2].lower()) + 1, int(m[1]), int(m[3]) if m[3] else None)
        pm, pd, py = parts(published)
        dm, dd, dy = parts(deadline)
        start = date(py or observed.year, pm, pd)
        if not py and start > observed:
            start = date(observed.year - 1, pm, pd)
        end = date(dy or start.year + ((dm, dd) < (pm, pd)), dm, dd)
        if not 0 <= (end - start).days <= 93 or not 0 <= (observed - start).days <= 120:
            return None
        return datetime.combine(end, time(23, 59, 59, 999999), TBILISI).isoformat()
    except (AttributeError, TypeError, ValueError):
        return None

def record_deadline(job):
    current = job.get('current_source') or {}
    value = job.get('reviewed_deadline_at') or current.get('deadline_at') or job.get('deadline_at')
    if not value and job.get('source_id') == 'jobsge':
        value = jobsge_deadline(current.get('source_published_label') or job.get('source_published_label'),
                                current.get('source_deadline_label') or job.get('source_deadline_label'),
                                job.get('first_seen_at') or job.get('last_verified_at'))
    return value

def preserve_reviewed_fields(job):
    reviewed = job.get('reviewed_fields') or {}
    for key in MANUAL_FIELDS:
        val = reviewed.get(key)
        if isinstance(val, str) and val and (key != 'current_url' or val.startswith('https://')):
            job[key] = val

def source_coverage(sources, history, latest, attempted_at):
    """Whole-list success is distinct from detail errors and track-only sources."""
    last_ok = {}
    last_run = {}
    def summarize(reports):
        result = {}
        for item in reports:
            key = item.get('source_id')
            row = result.setdefault(key, dict(ok=False, failed=False, returned=None))
            if item.get('status') == 'ok':
                row.update(ok=True, returned=item.get('returned'))
            elif item.get('status') in ('error', 'detail_error'):
                row['failed'] = True
        return result
    for run in sorted(history + [dict(run_at=attempted_at, results=latest)], key=lambda x: x.get('run_at') or ''):
        at = run.get('run_at')
        if not at:
            continue
        for key, row in summarize(run.get('results') or []).items():
            last_run[key] = at
            if row['ok'] and not row['failed']:
                last_ok[key] = at
    current = summarize(latest)
    rows = []
    for source in sources:
        if not source.get('enabled'):
            continue
        key = source['id']
        row = current.get(key, {})
        status = ('partial' if row.get('failed') else 'ok') if row.get('ok') else ('error' if row.get('failed') else 'not_checked')
        mode = {'public_page': 'page', 'curated': 'recheck'}.get(source['adapter'], 'search')
        rows.append(dict(id=key, name=source.get('company', key), mode=mode, status=status,
                         returned=row.get('returned'), last_attempt_at=last_run.get(key), last_success_at=last_ok.get(key)))
    return rows
