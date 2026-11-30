"""Real-operator activity journal; never backfill estimated measurements."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ACTIVITIES=('source_review','environment','adapter','debugging','waiting','break','uncollected','stopped')
ACTIVE={'source_review','environment','adapter','debugging'}


def now(): return datetime.now(timezone.utc).isoformat()
def digest(obj): return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def file_digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@contextmanager
def exclusive(folder):
    guard=folder/'.writer.lock'
    with guard.open('x',encoding='utf8') as f: f.write(now())
    try: yield
    finally: guard.unlink()


def events(folder):
    record=json.loads((folder/'operator.json').read_text(encoding='utf8'))
    previous=digest(record); rows=[]
    path=folder/'events.jsonl'
    for line in path.read_text(encoding='utf8').splitlines() if path.exists() else []:
        item=json.loads(line); actual=item.pop('event_sha256')
        if item['previous_sha256']!=previous or digest(item)!=actual: raise ValueError('Activity journal integrity failed')
        item['event_sha256']=actual; rows.append(item); previous=actual
    return record,rows


def initialize(folder,operator,casepack,experience,assistance):
    folder=Path(folder);casepack=Path(casepack).resolve()
    if not casepack.is_file(): raise ValueError('A fixed casepack manifest must exist')
    record=dict(operator_id=operator,experience=experience,assistance_policy=assistance,
        created_at_utc=now(),casepack_manifest=str(casepack),casepack_sha256=file_digest(casepack),
        measurements='Actual operator events only; no retrospectively estimated times',
        evidence_boundary='Self-reported activities with integrity chain; not independently proven operator identity or work')
    folder.mkdir(parents=True,exist_ok=False)
    (folder/'operator.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
    return record


def event(folder,activity,note='',uncollected=False):
    folder=Path(folder)
    if activity not in ACTIVITIES: raise ValueError('Unknown activity')
    with exclusive(folder):
        record,rows=events(folder)
        if rows and rows[-1]['activity']=='stopped': raise ValueError('Completed attempt is immutable; start a new attempt')
        if file_digest(record['casepack_manifest'])!=record['casepack_sha256']: raise ValueError('Casepack changed')
        timestamp=now()
        if rows and datetime.fromisoformat(timestamp)<datetime.fromisoformat(rows[-1]['timestamp_utc']):
            raise ValueError('Clock moved backwards; do not invent elapsed time')
        item=dict(timestamp_utc=timestamp,activity=activity,note=note,preceding_interval_uncollected=bool(uncollected),
            previous_sha256=rows[-1]['event_sha256'] if rows else digest(record))
        item['event_sha256']=digest(item)
        with (folder/'events.jsonl').open('a',encoding='utf8') as f:
            f.write(json.dumps(item,ensure_ascii=False)+'\n'); f.flush()
    return item


def report(folder):
    record,rows=events(Path(folder)); totals={a:0.0 for a in ACTIVITIES if a!='stopped'}
    for left,right in zip(rows,rows[1:]):
        seconds=(datetime.fromisoformat(right['timestamp_utc'])-datetime.fromisoformat(left['timestamp_utc'])).total_seconds()
        if seconds<0: raise ValueError('Negative elapsed time')
        totals['uncollected' if right['preceding_interval_uncollected'] else left['activity']]+=seconds
    return dict(operator_id=record['operator_id'],casepack_sha256=record['casepack_sha256'],
        status='stopped' if rows and rows[-1]['activity']=='stopped' else 'in_progress',
        event_count=len(rows),closed_interval_seconds=totals,active_seconds=sum(totals[a] for a in ACTIVE),
        closed_wall_seconds=sum(totals.values()),open_interval_seconds=None,
        unrecorded_pre_start_time=None,monetary_cost=None,automatic_or_developer_times_substituted=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    q=sub.add_parser('start');q.add_argument('--output',type=Path,required=True);q.add_argument('--operator',required=True)
    q.add_argument('--casepack',type=Path,required=True);q.add_argument('--experience',required=True)
    q.add_argument('--assistance',choices=['no_code_generation_llm','human_plus_llm'],required=True)
    q=sub.add_parser('event');q.add_argument('--output',type=Path,required=True);q.add_argument('--activity',choices=ACTIVITIES,required=True)
    q.add_argument('--note',default='');q.add_argument('--uncollected-since-previous',action='store_true')
    q=sub.add_parser('report');q.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.command=='start': result=initialize(a.output,a.operator,a.casepack,a.experience,a.assistance)
    elif a.command=='event': result=event(a.output,a.activity,a.note,a.uncollected_since_previous)
    else: result=report(a.output)
    print(json.dumps(result,ensure_ascii=False,indent=2))
