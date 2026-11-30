"""Use successful generated components in the existing arenas, no regeneration.

The two original methods are replayed with the exact portable request bytes
used in the formal trial. This avoids claiming byte identity after path repair.
Generated trial results are reused explicitly, never counted as new analyses.
"""
from pathlib import Path
import importlib
import os
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require,plugin
from biopack.execution import run
from biopack.study import verify_files
from biopack.validation import validate_inputs,validate_output
from evaluation import native_container
from evaluation.experiment_storage import run_with_receipt
from evaluation.formal_serial_recovery_v3 import idle

SSD=ROOT/'artifacts/formal-recovery-20261126';STUDY=Path('D:/BioPack/formal-study-20261125')


def main():
    out=SSD/'generated-arena-increment-03';out.mkdir(exist_ok=False)
    sources={'scpred':['scpred_original.py','scpred_original.R','scpred_compare.py'],
             'limma_voom':['limma_voom_original.py','limma_voom_original.R'],
             'pycistopic':['pycistopic_original.py','pycistopic_compare.py']}
    code=out/'reference';code.mkdir()
    for names in sources.values():
        for name in names:shutil.copyfile(ROOT/'evaluation'/name,code/name)
    added=read_json(STUDY/'arena-added-selection-01/lock.json')
    pairs=dict(scpred='baron_added_donor_4',limma_voom='mammary_basal_6',pycistopic='atac_pbmc_10246')
    protocol=dict(driver_sha256=sha256(__file__),files={str(p):sha256(p) for p in code.iterdir()},
                  added_selection_sha256=sha256(STUDY/'arena-added-selection-01/lock.json'),families=list(pairs),
                  selection='Only unchanged Full-arm packages that pass external judgment; failed candidates remain blocked rows',
                  counterfactual=False,generated_algorithm_modifications=False,reference_tolerances='Existing frozen comparators, unchanged',
                  exact_request_policy='Replay two existing methods against the two exact formal requests; reuse original generated results explicitly',
                  added_data_policy='Original third-data request unchanged, new generated method Docker/SIF plus independent native call; no new cohort claim')
    write_json(out/'protocol.json',protocol)
    record=dict(status='waiting_for_formal_attempts',runs=[],planned_families=3,protocol_sha256=sha256(out/'protocol.json'),human_work_seconds=None)
    write_json(out/'report.json',record);start=time.monotonic()
    def save():write_json(out/'report.json',record)
    try:
        gate=SSD/'multivi-prefit-diagnostics-02/report.json'
        while not gate.exists() or read_json(gate)['status'] not in ('prefit_diagnostics_complete','incomplete_diagnostics','blocked_diagnostics'):
            require(time.monotonic()-start<432000,'E_UPSTREAM_TIMEOUT','Bounded five-day wait expired');time.sleep(10)
        gate=SSD/'heldout-batch-plan-04/batch.json'
        batch=read_json(gate);require(batch.get('lock'),'E_PREREQUISITE','No formal frozen run available')
        lock=read_json(batch['lock']);verify_files(lock['files']);verify_files(protocol['files'])
        jobroot=ROOT/'.runtime/generated-arena-jobs-03';os.environ['BIOPACK_JOB_ROOT']=str(jobroot)
        record['status']='running';record['formal_batch_sha256']=sha256(gate);save()
        with process.runtime_session():
            for family,third in pairs.items():
                row=dict(family=family,status='not_run',common_request_replays=[],added_data_runs=[]);record['runs'].append(row);save()
                try:
                    trial=next((r for r in batch['attempts'] if r['case']==family and r['arm']=='full'),None)
                    require(trial and trial['status']=='passed','E_UPSTREAM','Full generated package not externally accepted; no replacement or assisted repair')
                    case=next(c for c in lock['cases'] if c['id']==family);state=read_json(Path(trial['output'])/'state.json')
                    tool=read_json(state['tool']);native_image=case['native_parent_image_id']
                    originals=[m for m in added['methods'] if m['contract_id']==case['contract_id']]
                    require(len(originals)==2,'E_PROTOCOL','Two existing methods required')
                    row.update(status='running',generated_tool=str(state['tool']),image_id=state['image_id'],
                               reused_trial_report=trial['external_judge'],reused_trial_report_sha256=trial['external_judge_sha256'],
                               reused_generated_run_count=4,new_generated_initial_fits=0)
                    save()
                    for request in case['requests']:
                        request=Path(request);request_hash=sha256(request)
                        for method in originals:
                            verify_files(method['files'])
                            for backend in ('docker','singularity'):
                                idle();dest=out/family/'common-requests'/request.parent.name/method['id']/backend;tick=time.monotonic()
                                r=run_with_receipt(run,jobroot,method['id'],request,dest,backend,image=method['image_id'] if backend=='docker' else method['sif'],
                                                   tool_record=method['tool_record'],runtime_helper=lock['singularity_helper'] if backend=='singularity' else None)
                                rr=dict(method=method['id'],runtime=backend,request=str(request),request_sha256=request_hash,status=r['status'],output=str(dest),
                                        elapsed_seconds=time.monotonic()-tick,claim='Byte-identical generated-trial request executed by existing method; path transport repair is not silently ignored')
                                row['common_request_replays'].append(rr);save();require(r['status']=='passed','E_EXECUTION',str(r.get('errors',[])))
                    dataset=next(d for d in added['datasets'] if d['id']==third);rp=Path(dataset['request']);verify_files(dataset['files'])
                    for backend in ('docker','singularity'):
                        idle();dest=out/family/'third-data'/backend;tick=time.monotonic()
                        r=run_with_receipt(run,jobroot,tool['tool_id'],rp,dest,backend,image=state['image_id'] if backend=='docker' else str(Path(trial['output'])/'images/image.sif'),
                                           tool_record=tool,asset_root=Path(trial['output'])/'assets',runtime_helper=lock['singularity_helper'] if backend=='singularity' else None)
                        rr=dict(dataset=third,runtime=backend,status=r['status'],output=str(dest),request_sha256=sha256(rp),elapsed_seconds=time.monotonic()-tick)
                        row['added_data_runs'].append(rr);save();require(r['status']=='passed','E_EXECUTION',str(r.get('errors',[])))
                        metric=added['metrics'].get(case['contract_id'])
                        if metric:
                            req=read_json(rp);_,data=validate_inputs(req,rp.parent);validate_output(req,data,r['outputs']['core'],dest)
                            kwargs={'assets':metric['assets']} if metric['assets'] else {}
                            rr['metrics']=plugin(metric['entrypoint'])(req,data,r,dest,metric['parameters'],**kwargs);del data;save()
                    # A third independent original call uses the same pinned
                    # code, versions and comparator already chosen before trial.
                    idle();dest=out/family/'third-data/original';dest.mkdir();work=STUDY/'generated-arena-native-work-03'/family;work.mkdir(parents=True)
                    req=read_json(rp);cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
                        '--security-opt','no-new-privileges','--cpus',str(req['execution']['cpus']),'--memory',str(req['execution']['memory_mb'])+'m',
                        '--tmpfs','/tmp:rw,size=1536m','--shm-size','1536m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work',
                        '-e','OPENBLAS_NUM_THREADS=1','-e','OMP_NUM_THREADS=1']
                    mounts=[(code,'/reference',True),(rp,'/inputs/request.json',True),(dest,'/outputs',False),(work,'/work',False)]
                    for d in req['inputs'].values():
                        require('\\' not in d['path'],'E_PATH','Frozen independent script uses Linux basename; explicit new transport attempt needed')
                        mounts.append(((rp.parent/d['path']).resolve(),'/inputs/'+Path(d['path']).name,True))
                    for p,target,ro in mounts:cmd+=['--mount',f'type=bind,source={p},target={target}'+(',readonly' if ro else '')]
                    python='/opt/reference-env/bin/python' if family=='pycistopic' else 'python'
                    cmd+=['--entrypoint',python,native_image,'/reference/'+sources[family][0],'/inputs/request.json','/outputs']
                    with (dest/'runtime.log').open('w',encoding='utf8') as log:completed=native_container.run(cmd,log,req['execution']['timeout_seconds'],row)
                    require(completed.returncode==0,'E_REFERENCE','Third complete native call failed')
                    row['independent_original']=dict(output=str(dest),receipt_sha256=sha256(dest/'receipt.json'))
                    for rr in row['added_data_runs']:
                        if case['comparator']['kind']=='native_bulk':
                            from evaluation.experiment_judge import native_bulk
                            rr['comparison']=native_bulk(rr['output'],dest,case['comparator']['columns'])
                        else:
                            module,name=case['comparator']['entrypoint'].split(':');rr['comparison']=getattr(importlib.import_module(module),name)(rr['output'],dest)
                    row['status']='passed'
                except Exception as exc:row.update(status='blocked' if getattr(exc,'code',None)=='E_UPSTREAM' else 'failed',code=getattr(exc,'code','E_INCREMENT'),error=str(exc))
                save();print(family,row['status'],flush=True)
        record['status']='passed' if len(record['runs'])==3 and all(r['status']=='passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:record.update(status='blocked',code=getattr(exc,'code','E_INCREMENT'),error=str(exc))
    record['elapsed_seconds_including_wait']=time.monotonic()-start;save()


if __name__=='__main__':main()
