"""Bounded serial queue; never interrupt or rewrite the original attempts."""
from pathlib import Path
from datetime import datetime, timezone
import json
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'artifacts/gpb-prospective-20261129'


def main():
    folder=BASE/'followup-queue-01';folder.mkdir(exist_ok=False)
    record=dict(status='waiting_original_batch',steps=[],started_utc=datetime.now(timezone.utc).isoformat())
    def save(): (folder/'report.json').write_text(json.dumps(record,indent=2),encoding='utf8')
    save();tick=time.monotonic()
    try:
        while json.loads((BASE/'batch-01/batch.json').read_text(encoding='utf8'))['status']!='completed_four_frozen_attempts':
            if time.monotonic()-tick>9000: raise TimeoutError('Original batch did not finish within queue wait budget')
            time.sleep(10)
        for name,timeout in [('prepare_gpb_inherited_replay_20261129.py',300),('run_gpb_inherited_replay_20261129.py',15000),('deliver_gpb_prospective_20261129.py',4500)]:
            row=dict(script=name,status='running',started_utc=datetime.now(timezone.utc).isoformat());record['steps'].append(row)
            record['status']='running';save();print(name,'starting',flush=True)
            with (folder/(name+'.log')).open('wb') as stream:
                child=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'evaluation'/name)],cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,timeout=timeout)
            row.update(status='completed' if child.returncode==0 else 'failed',returncode=child.returncode,ended_utc=datetime.now(timezone.utc).isoformat());save()
            if child.returncode: raise RuntimeError(f'{name} exited {child.returncode}; inspect retained log')
        record['status']='completed_inspect_scientific_reports'
    except Exception as exc:record.update(status='blocked',error=str(exc))
    record['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(record['status'],flush=True)


if __name__=='__main__':main()
