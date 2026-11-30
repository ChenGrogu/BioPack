"""Serial actual model attempts after full-data development work, all rows kept."""
from datetime import datetime,timezone
from pathlib import Path
import os
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.study import verify_files
from evaluation.formal_heldout_freeze_v2 import main as prepare,STUDY,SSD
from evaluation.formal_serial_recovery_v3 import idle
from evaluation.experiment_supervisor import supervise
from evaluation.experiment_judge import judge


def main():
    out=SSD/'heldout-batch-plan-03';out.mkdir(exist_ok=False)
    frozen_drivers={str(ROOT/'evaluation'/name):sha256(ROOT/'evaluation'/name) for name in
                    ('formal_heldout_freeze_v2.py','formal_heldout_prepare.py','formal_heldout_batch_v3.py')}
    record=dict(status='waiting_for_full_data_development',driver_files=frozen_drivers,created_utc=datetime.now(timezone.utc).isoformat(),
                human_baseline='not_run_waiting_real_operators',independent_labels='pending_real_reviewer',planned_families=4,planned_rows=12,
                actual_generation_attempts=0,heldout_generation_started=False,attempts=[])
    write_json(out/'batch.json',record);start=time.monotonic()
    try:
        gate=SSD/'bulk-atac-full-chain-01/report.json'
        while not gate.exists() or read_json(gate)['status'] not in ('passed','failed','incomplete','blocked'):
            require(time.monotonic()-start<172800,'E_UPSTREAM_TIMEOUT','Bounded48h prerequisite wait expired');time.sleep(10)
        verify_files(frozen_drivers);idle()
        lock_path=prepare();lock=read_json(lock_path)
        destination=STUDY/'heldout-comparison-01';destination.mkdir(exist_ok=False)
        record.update(status='running',lock=str(lock_path),lock_sha256=sha256(lock_path),upstream_report_sha256=sha256(gate),
                      eligible_families=len(lock['cases']),attempts=lock['execution_order'])
        write_json(out/'batch.json',record)
        for row in record['attempts']:
            if row['status']=='blocked_prerequisite':
                row['reason']='Final native feasibility prerequisite failed; retained planned row; no generation or replacement'
                row['native_evidence']=next(r for r in lock['feasibility'] if r['family']==row['case'])
                write_json(out/'batch.json',record);continue
            idle();require(shutil.disk_usage('D:/').free>20*1024**3,'E_HOST_STORAGE','Data volume reserve insufficient')
            verify_files(lock['files']);name=row['case']+'__'+row['arm'];attempt=destination/name
            record['heldout_generation_started']=True;record['actual_generation_attempts']+=1
            row.update(status='running',started_utc=datetime.now(timezone.utc).isoformat(),output=str(attempt))
            write_json(out/'batch.json',record);tick=time.monotonic()
            with process.runtime_session():
                supervision=supervise(lock_path,row['case'],row['arm'],attempt);row['supervision']=supervision['status']
                verdict=destination/(name+'.external-judge.json')
                try:
                    result=judge(lock_path,row['case'],attempt,verdict)
                    row.update(status=result['status'],external_judge=str(verdict),external_judge_sha256=sha256(verdict),
                               fidelity=result['fidelity'],budget_compliant=result['budget_compliant'])
                except Exception as exc:
                    row.update(status='failed',code=getattr(exc,'code','E_JUDGE'),error=str(exc),external_judge='not_completed')
                    if row['code']=='E_FROZEN':raise
            row['elapsed_seconds_including_external_judging']=time.monotonic()-tick
            write_json(out/'batch.json',record);print(name,row['status'],flush=True)
        record.update(status='completed_eligible_attempts_and_recorded_blocked_rows',successful_attempts=sum(r['status']=='passed' for r in record['attempts']),
                      blocked_denominator=sum(r['status']=='blocked_prerequisite' for r in record['attempts']),monetary_cost=None,
                      reporting='Always show four candidate families,12 planned rows,actual launched attempts and passed generated deliveries separately')
    except Exception as exc:
        record.update(status='interrupted_incomplete' if record['heldout_generation_started'] else 'blocked_prerequisite_or_host',
                      code=getattr(exc,'code','E_BATCH'),error=str(exc))
    record['elapsed_seconds_including_wait']=time.monotonic()-start
    write_json(out/'batch.json',record);print(record['status'],flush=True)


if __name__=='__main__':main()
