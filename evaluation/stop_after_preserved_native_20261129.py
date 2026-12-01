"""Stop only the identified failed-storage trial worker after native preservation.

Does not stop WSL, Docker, or an unfinished scientific fit. This intervention
is explicitly separate from the original automatic result.
"""
import datetime
import json
from pathlib import Path
import sys
import time
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require

def main():
    out=ROOT/'artifacts/gpb-implementation-20261129/storage-stop-01';out.mkdir(exist_ok=False)
    receipt=ROOT/'artifacts/pycistopic-development-20261129/selection-02/runtime-jobs/c7a9bc8d31b04ce780ed86aad3ff4e01/work/mount-failure-preservation-20261129/receipt.json'
    case_output='D:/BioPack/pycistopic-development-20261129-02/pycistopic__full_development'
    def matches(args):
        normalized=[str(x).replace('\\','/').lower() for x in args]
        return any(x.endswith('/evaluation/experiment_onboarding_recovery.py') for x in normalized) and case_output.lower() in normalized and 'pycistopic' in normalized and 'full' in normalized
    candidates=[p for p in psutil.process_iter(['pid','create_time','cmdline']) if matches(p.info['cmdline'] or [])]
    require(len(candidates)==1,'E_OWNERSHIP','Expected exactly one known worker')
    worker=candidates[0];started=worker.create_time()
    record={'status':'waiting_native_preservation','worker_pid':worker.pid,'worker_created':started,
        'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'reason':'Confirmed ENODEV on active output mount; prevent futile model repairs after fitting',
        'manual_runtime_intervention':True,'adapter_modified':False,'scientific_success_claimed':False,
        'native_preservation':str(receipt),'maximum_wait_seconds':7200}
    save=lambda:write_json(out/'report.json',record)
    save();deadline=time.monotonic()+7200
    try:
        while time.monotonic()<deadline:
            if not worker.is_running():record['status']='worker_ended_without_intervention';break
            try:preserved=read_json(receipt) if receipt.exists() else {}
            except json.JSONDecodeError:time.sleep(1);continue
            if preserved.get('status')=='preserved_native_files':
                require(set(preserved['files'])=={'coordinates.npy','native.json'},'E_EVIDENCE','Incomplete native preservation')
                for name,meta in preserved['files'].items():require(sha256(receipt.parent/name)==meta['sha256'],'E_CHECKSUM','Preserved file changed')
                require(worker.create_time()==started and matches(worker.cmdline()),'E_OWNERSHIP','Worker identity changed')
                record.update(status='stopping_worker_after_preservation',preservation_receipt_sha256=sha256(receipt));save()
                # Terminate only the controller worker. Its existing parent
                # supervisor waits for it and cleans only its labelled containers.
                worker.terminate();worker.wait(timeout=30)
                record.update(status='stopped_followup_after_storage_failure',native_fit_outputs_preserved=True)
                break
            if preserved.get('status') in ('preservation_failed','deadline_without_complete_files'):
                record.update(status='no_stop_incomplete_preservation',preservation_status=preserved['status']);break
            time.sleep(1)
        else:record['status']='wait_budget_expired_no_worker_stop'
    except Exception as exc:record.update(status='intervention_failed',error=repr(exc))
    record['ended_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();save()

if __name__=='__main__':main()
