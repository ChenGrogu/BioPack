"""One bounded, serial study batch; never a recurring automation.

Native feasibility, classification diagnostics and other large scientific jobs
finish before the heldout comparison. No failed family is dropped. The real
human controls stay pending and are never synthesized here.
"""
from datetime import datetime,timezone
from pathlib import Path
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from evaluation.formal_heldout_prepare import prepare,STUDY
from evaluation.experiment_supervisor import supervise
from evaluation.experiment_judge import judge


def main():
    out=STUDY/'heldout-batch-plan-02';out.mkdir(exist_ok=False)
    gates=[STUDY/'serial-recovery-batch-02/batch.json',STUDY/'arena-added-references-01/report.json',
           STUDY/'classification-analysis-01/report.json',STUDY/'macs3-heldout-original-references-03/report.json']
    prerequisites=[STUDY/(name+'/report.json') for name in ('scpred-original-references-02','limmavoom-original-references-01',
                    'pycistopic-original-references-03','macs3-heldout-original-references-03','bounded-sif-calibration-01')]
    record=dict(status='waiting_for_scientific_and_development_jobs',created_utc=datetime.now(timezone.utc).isoformat(),
        driver_sha256=sha256(__file__),pid=os.getpid(),gates=list(map(str,gates)),prerequisites=list(map(str,prerequisites)),
        max_wait_seconds=86400,expected_auto_attempts=12,human_baseline='not_run_waiting_real_operators',
        heldout_generation_started=False,attempts=[])
    write_json(out/'batch.json',record);start=time.monotonic()
    try:
        active={'running','waiting','waiting_for_active_analyses','waiting_for_active_jobs'}
        while not all(p.exists() and read_json(p).get('status') not in active for p in gates):
            require(time.monotonic()-start<record['max_wait_seconds'],'E_UPSTREAM_TIMEOUT','Bounded prerequisite wait expired; no formal case launched')
            time.sleep(10)
        record['upstream_reports']={str(p):dict(status=read_json(p).get('status'),sha256=sha256(p)) for p in prerequisites}
        write_json(out/'batch.json',record)
        require(all(read_json(p)['status']=='passed' for p in prerequisites),'E_PREREQUISITE','All four predeclared native method references and transport feasibility must pass; no family removed')
        prepare(attempt=2,final=True)
        lock_path=STUDY/'heldout-selection-01/lock.json';lock=read_json(lock_path)
        destination=STUDY/'heldout-comparison-01';destination.mkdir(exist_ok=False)
        record.update(status='running',lock=str(lock_path),lock_sha256=sha256(lock_path))
        for case in lock['execution_order']:
            record['attempts'].append(dict(case=case['case'],arm=case['arm'],status='not_run'))
        write_json(out/'batch.json',record)
        for row in record['attempts']:
            # Whole attempts run serially and never start while another tracked
            # large analysis is active. Storage conditions are host evidence.
            import psutil
            row['host_free_bytes']={drive:psutil.disk_usage(drive+':/').free for drive in ('C','D','E')}
            row['host_memory_available_bytes']=psutil.virtual_memory().available
            require(row['host_free_bytes']['C']>1*2**30 and row['host_free_bytes']['E']>2*2**30 and row['host_free_bytes']['D']>20*2**30,
                    'E_HOST_STORAGE','Preserve artifacts and stop batch before exhausting host storage')
            verify_files(lock['files']);name=row['case']+'__'+row['arm'];attempt=destination/name
            record['heldout_generation_started']=True;row['status']='running';write_json(out/'batch.json',record)
            tick=time.monotonic()
            with process.runtime_session():
                supervision=supervise(lock_path,row['case'],row['arm'],attempt)
                row['supervision']=supervision['status']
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
        record.update(status='completed_all_attempts',successful_attempts=sum(r['status']=='passed' for r in record['attempts']),
                      attempted_denominator=12,human_baseline='not_run_waiting_real_operators',monetary_cost=None)
    except Exception as exc:
        record.update(status='blocked_prerequisite_or_host' if not record['heldout_generation_started'] else 'interrupted_incomplete',
                      code=getattr(exc,'code','E_BATCH'),error=str(exc))
    record['elapsed_seconds_including_wait']=time.monotonic()-start
    write_json(out/'batch.json',record);print(record['status'],flush=True)


if __name__=='__main__':main()
