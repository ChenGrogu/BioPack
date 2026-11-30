"""Prospective conditional seed checks of an unchanged generated scPred package.

Selected before formal generation. Each added seed has an independent native
reference, so ignoring the requested seed cannot masquerade as stability.
"""
from pathlib import Path
import copy
import os
import shutil
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require,plugin
from biopack.execution import run
from biopack.study import verify_files
from biopack.validation import validate_inputs,validate_output
from evaluation import native_container
from evaluation.experiment_storage import run_with_receipt
from evaluation.formal_serial_recovery_v3 import idle
from evaluation.scpred_compare import compare

STUDY=Path('D:/BioPack/formal-study-20261125')
SSD=ROOT/'artifacts/formal-recovery-20261126'


def main():
    out=SSD/'generated-scpred-seeds-02';out.mkdir(exist_ok=False)
    prior=SSD/'generated-scpred-seeds-01'
    old_report=read_json(prior/'report.json')
    require(old_report['status']=='blocked' and all(r['status']=='blocked' and not r.get('generated_output') for r in old_report['runs']),
            'E_CONTINUATION','Only previously unexecuted seed rows can be resumed')
    protocol=read_json(prior/'protocol.json')
    require(protocol['formal_generation_attempts_at_selection']==0,'E_PROTOCOL','Use prospectively selected seed policy only')
    files=protocol['files'];verify_files(files)
    requests=protocol['requests'];metric=protocol['metric'];code=prior/'reference'
    batch_path=SSD/'heldout-batch-plan-04/batch.json'
    write_json(out/'continuation.json',dict(prior_protocol=str(prior/'protocol.json'),
        prior_protocol_sha256=sha256(prior/'protocol.json'),prior_report_sha256=sha256(prior/'report.json'),
        driver_sha256=sha256(__file__),selection_changed=False,
        reason='Earlier queue blocked before any seed fit because Full scPred was unstarted; resume unchanged selected requests'))
    record=dict(status='waiting_for_recorded_analyses_and_environment_export',runs=[],planned_rows=6,
        protocol_sha256=sha256(prior/'protocol.json'),human_control='not_run',new_independent_studies=0)
    write_json(out/'report.json',record);started=time.monotonic()
    def save():write_json(out/'report.json',record)
    try:
        gate=SSD/'human-environment-delivery-02/report.json'
        while not gate.is_file() or read_json(gate)['status'] not in ('prepared_not_issued','blocked'):
            require(time.monotonic()-started<432000,'E_UPSTREAM_TIMEOUT','Bounded five-day wait expired');time.sleep(10)
        verify_files(files);idle();batch=read_json(batch_path)
        trial=next((r for r in batch.get('attempts',[]) if r['case']=='scpred' and r['arm']=='full'),None)
        if not trial or trial['status']!='passed':
            record['runs']=[dict(**r,status='blocked',code='E_UPSTREAM',reason='Full scPred not externally accepted; no assisted substitute') for r in requests]
            record['status']='blocked';save();return
        lock=read_json(batch['lock']);verify_files(lock['files']);case=next(c for c in lock['cases'] if c['id']=='scpred')
        state_path=Path(trial['output'])/'state.json';state=read_json(state_path);tool=read_json(state['tool'])
        require(not state['human_interventions'],'E_ASSISTED','Generated package was manually changed')
        inc=read_json(SSD/'generated-arena-increment-03/report.json')
        third_ok=any(r['family']=='scpred' and r['status']=='passed' for r in inc['runs'])
        record.update(status='running',generated_state_sha256=sha256(state_path),tool_sha256=sha256(state['tool']),
            image_id=state['image_id'],native_image_id=case['native_parent_image_id'],formal_judge_sha256=trial['external_judge_sha256'])
        save();jobroot=ROOT/'.runtime/generated-scpred-seed-jobs-02';os.environ['BIOPACK_JOB_ROOT']=str(jobroot)
        workroot=STUDY/'generated-scpred-seed-outputs-02';workroot.mkdir(exist_ok=False)
        with process.runtime_session():
            for item in requests:
                row=dict(item,status='not_run');record['runs'].append(row);save();tick=time.monotonic()
                try:
                    require(item['phase']!='added_dataset' or third_ok,'E_UPSTREAM','Third dataset increment did not pass; retain both blocked seed rows')
                    idle();verify_files(files);verify_files(lock['files'])
                    rp=Path(item['request']);req=read_json(rp);root=workroot/f"{item['dataset']}-seed-{item['seed']}";root.mkdir()
                    actual=root/'generated'
                    result=run_with_receipt(run,jobroot,tool['tool_id'],rp,actual,'docker',image=state['image_id'],
                                            tool_record=tool,asset_root=Path(trial['output'])/'assets')
                    row.update(generated_output=str(actual),generated_result_sha256=sha256(actual/'result.json'))
                    require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                    idle();native=root/'original';native.mkdir();work=root/'work';work.mkdir()
                    cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
                         '--cap-drop','ALL','--security-opt','no-new-privileges','--cpus',str(req['execution']['cpus']),
                         '--memory',str(req['execution']['memory_mb'])+'m','--tmpfs','/tmp:rw,size=128m',
                         '--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1']
                    mounts=[(code,'/reference',True),(rp,'/inputs/request.json',True),(native,'/outputs',False),(work,'/work',False)]
                    mounts.extend((Path(d['path']),'/inputs/'+Path(d['path']).name,True) for d in req['inputs'].values())
                    for p,target,ro in mounts:cmd+=['--mount',f'type=bind,source={p},target={target}'+(',readonly' if ro else '')]
                    cmd+=['--entrypoint','python',case['native_parent_image_id'],'/reference/scpred_original.py','/inputs/request.json','/outputs']
                    with (native/'runtime.log').open('w',encoding='utf8') as log:
                        completed=native_container.run(cmd,log,req['execution']['timeout_seconds'],row)
                    require(completed.returncode==0,'E_REFERENCE','Original fit failed; no seed/tolerance fallback')
                    row.update(native_output=str(native),comparison=compare(actual,native),
                               reference_sha256=sha256(native/'reference.tsv'),native_receipt_sha256=sha256(native/'receipt.json'))
                    _,loaded=validate_inputs(req,rp.parent);validate_output(req,loaded,result['outputs']['core'],actual)
                    row['metrics']=plugin(metric['entrypoint'])(req,loaded,result,actual,metric['parameters'],assets=metric['assets']);del loaded
                    row['status']='passed'
                except Exception as exc:row.update(status='blocked' if getattr(exc,'code',None)=='E_UPSTREAM' else 'failed',code=getattr(exc,'code','E_SEED'),error=str(exc))
                row['elapsed_seconds']=time.monotonic()-tick;save();print(row['dataset'],row['seed'],row['status'],flush=True)
        record['status']='passed' if len(record['runs'])==6 and all(r['status']=='passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:record.update(status='blocked',code=getattr(exc,'code','E_STUDY'),error=str(exc))
    record['elapsed_seconds_including_wait']=time.monotonic()-started;save()


if __name__=='__main__':main()
