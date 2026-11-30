"""Finite supplementary full-data runs after the controlled automatic attempts.

Never overlap the timing comparison with seed reruns or large development BAMs.
Prerequisite failures remain visible and do not prevent independent work.
"""
from pathlib import Path
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from biopack.study import execute

STUDY=Path('D:/BioPack/formal-study-20261125')


def seeds():
    import evaluation.formal_atac_seeds as module
    module.SELECT=STUDY/'atac-seed-selection-03'
    execute(module.SELECT/'lock.json',STUDY/'atac-seed-analysis-01')
    module.summarize()


def k562():
    from evaluation.formal_macs3_references import main
    main('macs3-k562-reference-selection-02','macs3-k562-original-references-02')


def main():
    out=STUDY/'post-comparison-batch-01';out.mkdir(exist_ok=False)
    os.environ['BIOPACK_JOB_ROOT']=str(STUDY/'runtime-jobs')
    gates=[STUDY/'serial-recovery-batch-02/batch.json',STUDY/'heldout-batch-plan-02/batch.json',STUDY/'fragment-content-audit-01/report.json']
    record=dict(status='waiting_for_controlled_comparison',driver_sha256=sha256(__file__),pid=os.getpid(),
        gates=list(map(str,gates)),stages=[],max_wait_seconds=172800,formal_heldout=False,
        human_baseline='not_run_waiting_real_operators')
    write_json(out/'batch.json',record);start=time.monotonic()
    try:
        terminal={'finished_check_stage_reports','completed_all_attempts','blocked_prerequisite_or_host','interrupted_incomplete','passed','failed','incomplete','blocked'}
        while not all(p.exists() and read_json(p).get('status') in terminal for p in gates):
            require(time.monotonic()-start<record['max_wait_seconds'],'E_UPSTREAM_TIMEOUT','Bounded supplementary wait expired')
            time.sleep(10)
        record['upstream_reports']={str(p):dict(status=read_json(p)['status'],sha256=sha256(p)) for p in gates}
        record['status']='running';write_json(out/'batch.json',record)
        for name,fn in [('atac_seed_sensitivity',seeds),('k562_complete_native_peak_calls',k562)]:
            row=dict(stage=name,status='running');record['stages'].append(row);write_json(out/'batch.json',record);tick=time.monotonic()
            try:fn();row['status']='finished_check_stage_reports'
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-tick;write_json(out/'batch.json',record);print(name,row['status'],flush=True)
        record['status']='finished_check_stage_reports'
    except Exception as exc:record.update(status='blocked',code=getattr(exc,'code','E_BATCH'),error=str(exc))
    record['elapsed_seconds_including_wait']=time.monotonic()-start;write_json(out/'batch.json',record)


if __name__=='__main__':main()
