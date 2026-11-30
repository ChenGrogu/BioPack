"""Same frozen seed study, new SSD outputs and verified input-copy reclamation."""
from pathlib import Path
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import study
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation.experiment_storage import run_with_receipt
from evaluation.embedding_seed_stability import compare


def main():
    original=Path('D:/BioPack/formal-study-20261125');ssd=ROOT/'artifacts/formal-recovery-20261126'
    out=ssd/'atac-seed-sensitivity-01';out.mkdir(exist_ok=False)
    lock_path=original/'atac-seed-selection-03/lock.json';selection=lock_path.parent
    record=dict(status='waiting_for_cgs_and_counting_fits',driver_sha256=sha256(__file__),lock_sha256=sha256(lock_path),
        source_request_changes=False,scientific_protocol_changes=False,planned_new_analyses=12,
        biological_accuracy=None,formal_heldout=False)
    write_json(out/'report.json',record);tick=time.monotonic()
    gates=[ssd/'pycistopic-original-references-06/report.json',ssd/'bulk-atac-count-analysis-01/report.json']
    try:
        while not all(p.exists() and read_json(p)['status'] in ('passed','failed','blocked','incomplete') for p in gates):
            require(time.monotonic()-tick<43200,'E_UPSTREAM_TIMEOUT','Finite12h prerequisite wait expired');time.sleep(10)
        study.verify_files(read_json(lock_path)['files'])
        job_root=ROOT/'.runtime/formal-seed-jobs-20261126';os.environ['BIOPACK_JOB_ROOT']=str(job_root)
        actual_run=study.run
        def run_and_release(*args,**kwargs):return run_with_receipt(actual_run,job_root,*args,**kwargs)
        # Transport wrapper only; frozen dispatcher source and scientific methods stay unchanged.
        study.run=run_and_release
        try:result=study.execute(lock_path,out/'analysis')
        finally:study.run=actual_run
        record['analysis_status']=result['status']
        analysis=read_json(out/'analysis/report.json')
        policy=read_json(selection/'protocol.json')
        require(sha256(policy['comparator'])==policy['comparator_sha256'],'E_FROZEN','Predeclared seed metric changed')
        base=read_json(original/'atac-binary-analysis-01/report.json')['runs']+read_json(original/'arena-added-analysis-01/report.json')['runs']
        rows=[]
        for source in policy['source_requests']:
            for method in read_json(selection/'manifest.json')['methods']:
                row=dict(dataset=source['dataset'],method=method['id'],status='not_run')
                try:
                    prior=next(r for r in base if r['dataset']==source['dataset'] and r['method']==method['id'] and r['runtime']=='docker')
                    chosen=[prior]+[next(r for r in analysis['runs'] if r['dataset']==source['dataset']+'_seed'+str(seed) and r['method']==method['id']) for seed in (29,43)]
                    require(all(r['status']=='passed' for r in chosen),'E_EXECUTION','Missing successful seed output')
                    row.update(status='passed',comparisons=compare([dict(seed=seed,output=r['output']) for seed,r in zip((17,29,43),chosen)]))
                except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_STABILITY'),error=str(exc))
                rows.append(row)
        write_json(out/'stability.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,
            new_independent_studies=0,biological_accuracy=None,baseline_seed17_is_existing_evidence=True))
        record.update(status='passed' if analysis['status']=='passed' and all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows)
    except Exception as exc:record.update(status='blocked',error=str(exc),code=getattr(exc,'code','E_EXECUTION'))
    write_json(out/'report.json',record)


if __name__=='__main__':main()
