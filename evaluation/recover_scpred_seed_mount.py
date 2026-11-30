"""Resume only missing seed work after a recorded removable-drive mount failure.

Original requests, images, scientific code and comparison tolerances are retained.
Native input mounts use checksum-verified SSD copies; the request bytes do not change.
"""
import argparse
import copy
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require, plugin
from biopack.study import verify_files
from biopack.execution import run
from biopack.validation import validate_inputs, validate_output
from evaluation.bounded_native_container_v3 import run as native_run
from evaluation.experiment_storage import run_with_receipt
from evaluation.formal_serial_recovery_v3 import idle
from evaluation.scpred_compare import compare

BASE = ROOT / 'artifacts/training-recovery-20261127'


def recovery_plan(prior, lock):
    require(prior['status'] == 'blocked_remaining_not_run', 'E_HISTORY', 'A terminal blocked attempt is required')
    require(len(prior['runs']) == len(lock['requests']) == 6, 'E_SELECTION', 'Keep all six selected seed rows')
    plan = []
    for index, (row, selected) in enumerate(zip(prior['runs'], lock['requests'])):
        require(all(row[k] == selected[k] for k in ('dataset', 'seed', 'request_sha256')),
                'E_SELECTION', 'Recovery cannot change seed selection or request bytes')
        adapter = row.get('adapter_analysis_status') == 'passed'
        native = row.get('native', {}).get('status') == 'passed'
        compared = row.get('comparison', {}).get('status') == 'passed'
        if row['status'] == 'passed':
            require(adapter and native and compared, 'E_EVIDENCE', 'Prior success lacks complete evidence')
        else:
            require(not native and not compared, 'E_HISTORY', 'This recovery does not replace completed scientific comparisons')
        plan.append(dict(index=index, dataset=row['dataset'], seed=row['seed'],
            adapter_action='reuse' if adapter else 'execute',
            native_action='reuse' if native else 'execute'))
    return plan


def verified_stage(source, target, expected):
    source, target = Path(source), Path(target)
    require(source.is_file() and sha256(source) == expected, 'E_CHECKSUM', 'Original input differs from frozen request')
    require(not target.exists(), 'E_OUTPUT_EXISTS', 'Never replace an existing staged input')
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    require(sha256(target) == expected, 'E_CHECKSUM', 'SSD input copy differs')
    return dict(source=str(source), staged=str(target), sha256=expected, bytes=target.stat().st_size)


def verify_recovery(folder):
    folder = Path(folder)
    protocol = read_json(folder/'protocol.json'); report = read_json(folder/'report.json')
    require(sha256(folder/'protocol.json') == report['recovery_protocol_sha256'], 'E_CHECKSUM', 'Recovery protocol changed')
    verify_files(protocol['files'])
    prior = read_json(protocol['prior_report']); lock = read_json(report['lock'])
    plan = recovery_plan(prior, lock)
    require(plan == protocol['plan'], 'E_SELECTION', 'Recovery plan changed')
    for p, row, old in zip(plan, report['runs'], prior['runs']):
        require(all(row[k] == old[k] for k in ('dataset', 'seed', 'request_sha256')), 'E_SELECTION', 'Recovery row changed')
        if p['adapter_action'] == 'reuse':
            require(all(row[k] == old[k] for k in ('generated_output','generated_result_sha256','adapter_analysis_status')),
                    'E_EVIDENCE', 'Recovered adapter does not refer to the accepted prior result')
        if p['native_action'] == 'reuse':
            require(all(row[k] == old[k] for k in ('native','comparison','metrics')), 'E_EVIDENCE', 'Accepted prior comparison replaced')
    return dict(prior_report=protocol['prior_report'], prior_report_sha256=sha256(protocol['prior_report']),
        protocol_sha256=sha256(folder/'protocol.json'),
        reused_adapter_analyses=sum(p['adapter_action']=='reuse' for p in plan),
        reused_independent_reference_fits=sum(p['native_action']=='reuse' for p in plan),
        new_adapter_analyses=sum(p['adapter_action']=='execute' and r.get('adapter_analysis_status')=='passed' for p,r in zip(plan,report['runs'])),
        new_independent_reference_fits=sum(p['native_action']=='execute' and r.get('native',{}).get('status')=='passed' for p,r in zip(plan,report['runs'])))


def prepare(output):
    # Import for evidence validation only; this preparation is not a scientific fit.
    from evaluation.summarize_training_recovery_20261127 import seed_checks
    prior_path = BASE/'recovered-scpred-seeds-01/report.json'
    seed_checks(prior_path.parent)
    prior = read_json(prior_path); lock_path = Path(prior['lock']); lock = read_json(lock_path)
    plan = recovery_plan(prior, lock)
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    files = dict(lock['files']); files.update({str(p):sha256(p) for p in (Path(__file__),prior_path,lock_path)})
    staged = {}
    for p in plan:
        if p['native_action'] == 'reuse': continue
        row = prior['runs'][p['index']]; request = Path(row['request']); req = read_json(request)
        inputs = {}
        for role, desc in req['inputs'].items():
            source = (request.parent/desc['path']).resolve()
            target = out/'inputs'/row['dataset']/source.name
            require(len({Path(d['path']).name for d in req['inputs'].values()}) == len(req['inputs']),
                    'E_PATH', 'Native input names must be unambiguous')
            key = str(source)
            if key not in staged: staged[key] = verified_stage(source,target,desc['sha256'])
            inputs[role] = staged[key]
            files[str(target)] = desc['sha256']
        p['input_copies'] = inputs
    # Keep actions separate from copy receipts for deterministic review.
    copies = {str(p['index']):p.pop('input_copies') for p in plan if 'input_copies' in p}
    for row in prior['runs']:
        if row.get('adapter_analysis_status') == 'passed':
            root=Path(row['generated_output']); result=read_json(root/'result.json')
            files[str(root/'result.json')]=row['generated_result_sha256']
            for desc in result['outputs'].values(): files[str(root/desc['path'])]=desc['sha256']
        if row.get('native',{}).get('status') == 'passed':
            root=Path(row['native']['output'])
            files[str(root/'receipt.json')]=row['native']['receipt_sha256']
            files[str(root/'reference.tsv')]=row['native']['reference_sha256']
    verify_files(files)
    write_json(out/'protocol.json',dict(status='frozen_before_execution',created_utc=datetime.now(timezone.utc).isoformat(),
        prior_report=str(prior_path),lock=str(lock_path),files=files,plan=plan,input_copies=copies,
        change='Only native input bind sources move to verified E-drive copies; exact original request retained.',
        scientific_algorithm_edits=0,manual_adapter_edits=0,new_model_calls=0,new_images=0,
        resources='Original request CPU, memory, seed and 3600-second timeout. Serial offline containers.',
        scope='Development recovery after host mount failure; original attempt and primary failures remain unchanged.'))
    print(out/'protocol.json',flush=True)


def execute(output):
    out=Path(output).resolve(); require(not (out/'report.json').exists(),'E_OUTPUT_EXISTS','Never overwrite an execution report')
    protocol=read_json(out/'protocol.json'); prior=read_json(protocol['prior_report'])
    lock_path=Path(protocol['lock']); lock=read_json(lock_path); rows=copy.deepcopy(prior['runs'])
    record=dict(status='running',lock=str(lock_path),lock_sha256=sha256(lock_path),runs=rows,
        recovery_protocol_sha256=sha256(out/'protocol.json'),started_utc=datetime.now(timezone.utc).isoformat(),
        heldout=False,planned_new_adapter_analyses=2,planned_new_independent_reference_fits=3,
        new_model_calls=0,manual_adapter_edits=0,original_attempts_unchanged=True)
    def save():
        record.update(completed_adapter_analyses=sum(r.get('adapter_analysis_status')=='passed' for r in rows),
            completed_independent_reference_fits=sum(r.get('native',{}).get('status')=='passed' for r in rows),
            passed_comparisons=sum(r.get('comparison',{}).get('status')=='passed' for r in rows))
        write_json(out/'report.json',record)
    save(); jobroot=ROOT/'.runtime/recovered-scpred-seed-jobs-02'
    previous=os.environ.get('BIOPACK_JOB_ROOT'); os.environ['BIOPACK_JOB_ROOT']=str(jobroot)
    try:
        verify_files(protocol['files'])
        with process.runtime_session():
            for plan in protocol['plan']:
                if plan['native_action']=='reuse': continue
                index=plan['index']; row=rows[index]; started=time.monotonic()
                for key in ('native','code','error','comparison','metrics'): row.pop(key,None)
                row['status']='running'; save()
                try:
                    idle(); require(shutil.disk_usage('C:/').free>5*1024**3,'E_HOST_STORAGE','Require 5 GiB C-drive reserve')
                    verify_files(protocol['files'])
                    request=Path(row['request']); req=read_json(request)
                    root=out/f"{index:02d}_{row['dataset']}_seed_{row['seed']}"; root.mkdir()
                    if plan['adapter_action']=='execute':
                        actual=root/'generated'; row['generated_output']=str(actual); save()
                        result=run_with_receipt(run,jobroot,lock['tool']['tool_id'],request,actual,'docker',
                            image=lock['image_id'],tool_record=lock['tool'],asset_root=Path(lock['asset_root']))
                        row['generated_result_sha256']=sha256(actual/'result.json')
                        require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                        row['adapter_analysis_status']='passed'; save()
                    else:
                        actual=Path(row['generated_output']); result=read_json(actual/'result.json')
                    idle(); native=root/'original'; native.mkdir(); work=root/'work'; work.mkdir()
                    cmd=['docker','run','--network','none','--read-only','--user','65532:65532',
                        '--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','256',
                        '--cpus',str(req['execution']['cpus']),'--memory',str(req['execution']['memory_mb'])+'m',
                        '--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work',
                        '-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1']
                    mounts=[(Path(lock['reference_code']),'/reference',True),(request,'/inputs/request.json',True),
                        (native,'/outputs',False),(work,'/work',False)]
                    for desc in protocol['input_copies'][str(index)].values():
                        path=Path(desc['staged']); require(sha256(path)==desc['sha256'],'E_CHECKSUM','Staged input changed')
                        mounts.append((path,'/inputs/'+path.name,True))
                    for path,target,ro in mounts:
                        cmd+=['--mount',f'type=bind,source={path},target={target}'+(',readonly' if ro else '')]
                    cmd+=['--entrypoint','python',lock['native_image_id'],'/reference/scpred_original.py','/inputs/request.json','/outputs']
                    row['native']=dict(status='running',output=str(native)); save()
                    with (native/'runtime.log').open('w',encoding='utf8') as log:
                        completed=native_run(cmd,log,req['execution']['timeout_seconds'],row['native'],checkpoint=save)
                    receipt=native/'receipt.json'
                    require(completed.returncode==0 and receipt.exists() and read_json(receipt)['status']=='passed',
                            'E_REFERENCE','Native fit incomplete; retain original seed and tolerance')
                    row['native'].update(status='passed',receipt_sha256=sha256(receipt),reference_sha256=sha256(native/'reference.tsv'))
                    row['comparison']=compare(actual,native)
                    _,loaded=validate_inputs(req,request.parent)
                    validate_output(req,loaded,result['outputs']['core'],actual)
                    metric=lock['metric']; row['metrics']=plugin(metric['entrypoint'])(req,loaded,result,actual,metric['parameters'],assets=metric['assets'])
                    del loaded; row['status']='passed'
                except Exception as exc:
                    row.update(status='failed',code=getattr(exc,'code','E_RECOVERY'),error=str(exc))
                    if row.get('native',{}).get('status')=='running': row['native']['status']='failed'
                    if row['code'].startswith(('E_HOST','E_RUNTIME_HOST','E_ACTIVE','E_USER','E_FROZEN')): raise
                finally:
                    row['recovery_elapsed_seconds']=time.monotonic()-started; save()
                print(row['dataset'],row['seed'],row['status'],flush=True)
        verify_files(protocol['files'])
        record['status']='passed_development_seed_checks' if all(r['status']=='passed' for r in rows) else 'incomplete'
    except Exception as exc:
        record.update(status='blocked_remaining_not_run',code=getattr(exc,'code','E_RECOVERY'),error=str(exc))
    finally:
        if previous is None: os.environ.pop('BIOPACK_JOB_ROOT',None)
        else: os.environ['BIOPACK_JOB_ROOT']=previous
    record['ended_utc']=datetime.now(timezone.utc).isoformat(); save()
    record['recovery_counts']=verify_recovery(out); save(); print(record['status'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('action',choices=['prepare','run']);parser.add_argument('--output',required=True)
    args=parser.parse_args(); (prepare if args.action=='prepare' else execute)(args.output)
