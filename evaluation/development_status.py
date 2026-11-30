"""Read an existing development attempt without launching or mutating anything."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path


def read(path):
    if not path.is_file():return None
    try:return json.loads(path.read_text(encoding='utf-8-sig'))
    except json.JSONDecodeError:return {'read_status':'updating_retry_later'}


def status(folder):
    folder=Path(folder).resolve();report=read(folder/'report.json')
    result=dict(observed_utc=datetime.now(timezone.utc).isoformat(),folder=str(folder),report=report,
        scope='Read-only status; running stages are not accepted scientific results',attempts=[])
    for state_path in sorted(folder.glob('*/state.json')):
        state=read(state_path) or {};worker=state_path.parent;usage=read(worker/'model/usage.json') or {}
        calls=usage.get('calls',[])
        item=dict(worker=worker.name,status=state.get('status'),stage=state.get('stage'),
            code=state.get('code'),error=state.get('error'),image_id=state.get('image_id'),
            model=dict(calls=len(calls),completed=sum(c.get('status')=='passed' for c in calls),
                input_tokens=sum((c.get('usage') or {}).get('input_tokens',0) for c in calls),
                output_tokens=sum((c.get('usage') or {}).get('output_tokens',0) for c in calls),
                last_call={k:calls[-1].get(k) for k in ('purpose','status','elapsed_seconds')} if calls else None),
            repairs=[{k:r.get(k) for k in ('index','stage','status','image_id','tests','code','error')} for r in state.get('attempts',[])],
            sif_tests=state.get('sif_tests'),log_tails=[])
        # Neither model prompts nor controller configurations are read here.
        for log in sorted(worker.glob('**/logs/native_cgs.log')):
            with log.open('rb') as f:
                f.seek(max(0,log.stat().st_size-2000));tail=f.read().decode('utf8',errors='replace')
            item['log_tails'].append(dict(path=str(log),updated_utc=datetime.fromtimestamp(log.stat().st_mtime,timezone.utc).isoformat(),tail=tail))
        result['attempts'].append(item)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('folder');args=parser.parse_args()
    print(json.dumps(status(args.folder),ensure_ascii=False,indent=2))
