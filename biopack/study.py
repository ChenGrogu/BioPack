"""Frozen multi-image analysis matrices; packaging and scientific judging stay separate.

Unlike the original pilot arena this accepts independent bundles per method and
keeps unavailable candidates in the denominator. A run is never a fidelity pass
until a separately frozen original-method comparison is attached and checked.
"""
import argparse
import copy
from datetime import datetime, timezone
import inspect
import os
from pathlib import Path
import re
import time

from biopack import process
from biopack.arena import archive_source_ids
from biopack.common import ROOT, read_json, write_json, require, sha256, resolve, plugin
from biopack.execution import run
from biopack.packaging.controller import run_bundle
from biopack.validation import validate_inputs, validate_output


def identifier(value):
    require(isinstance(value,str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}',value),'E_STUDY','Invalid study identifier')
    return value


def verify_files(files):
    for name, digest in files.items():
        p=Path(name)
        require(p.is_file() and sha256(p)==digest,'E_FROZEN',f'Changed or missing frozen file: {p}')


def freeze(manifest_path, output):
    manifest_path=Path(manifest_path).resolve();output=Path(output).resolve()
    require(not output.exists(),'E_OUTPUT_EXISTS','Use a fresh lock; old attempts must remain intact')
    plan=read_json(manifest_path)
    require(set(plan)=={'study_id','stage','protocol','methods','datasets','runtimes','metrics'},'E_STUDY','Study manifest fields differ from the version 1 specification')
    identifier(plan['study_id'])
    require(plan['stage'] in ('development_full_scale','formal_showcase'),'E_STUDY','Unknown study stage')
    frozen=copy.deepcopy(plan);files={};common={}
    def pin(value):
        path=resolve(manifest_path.parent,value)
        require(path.is_file(),'E_ASSET',f'Missing frozen file: {path}')
        files[str(path)]=sha256(path)
        return str(path)
    frozen['protocol']=pin(plan['protocol']);protocol=read_json(frozen['protocol'])
    require(protocol.get('selection_fixed_before_run') is True and protocol.get('metrics_fixed_before_run') is True,'E_PROTOCOL','Selection and evaluation policy must be fixed before analysis')
    require(protocol.get('data_kind')=='published_real_data','E_PROTOCOL','This study driver requires real-data manifests')
    require(isinstance(protocol.get('limits'),dict) and isinstance(protocol.get('limitations'),list),'E_PROTOCOL','Resource limits and limitations required')
    pin(manifest_path)
    common[frozen['protocol']]=files[frozen['protocol']]
    common[str(manifest_path)]=files[str(manifest_path)]
    for directory,patterns in [('biopack',('*.py','*.R')),('task_specs',('*.json',)),('data_types',('*.json',)),('extensions',('*.json',)),('tools',('*.json',))]:
        for pattern in patterns:
            for p in sorted((ROOT/directory).rglob(pattern)):
                pin(p);common[str(p)]=files[str(p)]
    for key in ('methods','datasets','runtimes'):
        require(isinstance(plan[key],list) and plan[key],'E_STUDY',f'{key} must not be empty')
        ids=[identifier(x['id']) for x in plan[key]]
        require(len(ids)==len(set(ids)),'E_STUDY',f'Duplicate {key} IDs')
    input_paths=set();input_hashes=set()
    for dataset in frozen['datasets']:
        require(set(dataset)=={'id','contract_id','request','cohort','phase','preparation_receipt'},'E_STUDY','Dataset requires explicit cohort, phase and preparation evidence')
        require(dataset['phase'] in ('initial','added_dataset'),'E_STUDY','Unknown dataset phase')
        dataset['request']=pin(dataset['request']);dataset['preparation_receipt']=pin(dataset['preparation_receipt'])
        request=read_json(dataset['request']);require(request['contract_id']==dataset['contract_id'],'E_INCOMPATIBLE','Request/interface disagreement')
        spec,_=validate_inputs(request,Path(dataset['request']).parent)
        dataset['definition_lifecycle']=spec['lifecycle'];dataset['request_sha256']=files[dataset['request']]
        dataset['files']={dataset['request']:files[dataset['request']],dataset['preparation_receipt']:files[dataset['preparation_receipt']]}
        for item in request['inputs'].values():
            for field in ('path','index'):
                if item.get(field):
                    p=pin(resolve(Path(dataset['request']).parent,item[field]));dataset['files'][p]=files[p];input_paths.add(p);input_hashes.add(files[p])
        require(request['execution']['network'] is False,'E_PROTOCOL','Main analysis must run offline')
        for resource in ('cpus','memory_mb','timeout_seconds'):
            require(resource in protocol['limits'] and request['execution'][resource]<=protocol['limits'][resource],'E_PROTOCOL',f'Request exceeds predeclared {resource} budget')
    for method in frozen['methods']:
        required={'id','family','contract_id','state','reason','bundle','fixed_tool','image_id','sif','oci_archive','conversion_receipt','phase'}
        require(set(method)==required,'E_STUDY','Method manifest needs explicit bundle or fixed-adapter fields and availability state')
        require(method['state'] in ('delivered','failed','blocked','incompatible','not_run'),'E_STUDY','Unknown method state')
        require(method['phase'] in ('initial','added_method'),'E_STUDY','Unknown method phase')
        method['files']={}
        if method['state']!='delivered':
            require(bool(method['reason']),'E_STUDY','Unavailable methods need a reason')
            continue
        require(bool(method['bundle']) != bool(method['fixed_tool']),'E_STUDY','Provide exactly one bundle or fixed tool record')
        require(re.fullmatch(r'sha256:[a-f0-9]{64}',method['image_id'] or ''),'E_IMAGE','Docker identity must be pinned')
        if method['bundle']:
            method['bundle']=pin(method['bundle']);bundle=read_json(method['bundle']);method['files'][method['bundle']]=files[method['bundle']]
            require(bundle['contract_id']==method['contract_id'] and bundle['image_id']==method['image_id'],'E_INCOMPATIBLE','Bundle identity differs from selection')
            method['tool_record']=bundle['tool']
            for asset in bundle.get('assets',[]):
                asset_root=(Path(method['bundle']).parent/'assets').resolve()
                asset_path=resolve(asset_root,asset['filename'])
                require(asset_path.is_relative_to(asset_root),'E_PATH','Tool asset escapes its bundle asset directory')
                p=pin(asset_path)
                require(files[p]==asset['sha256'],'E_CHECKSUM','Bundle asset changed')
                require(p not in input_paths and files[p] not in input_hashes,'E_ASSET','Private model assets must not alias scientific inputs')
                method['files'][p]=files[p]
        else:
            method['fixed_tool']=pin(method['fixed_tool']);method['files'][method['fixed_tool']]=files[method['fixed_tool']]
            method['tool_record']=read_json(method['fixed_tool'])
            require(method['tool_record']['contract_id']==method['contract_id'],'E_INCOMPATIBLE','Fixed tool/interface disagreement')
            require(not method['tool_record'].get('assets'),'E_ASSET','Asset-dependent methods need a bundle with frozen assets')
        if any(rt['backend']!='docker' for rt in frozen['runtimes']):
            for name in ('sif','oci_archive','conversion_receipt'):
                method[name]=pin(method[name]);method['files'][method[name]]=files[method[name]]
            receipt=read_json(method['conversion_receipt'])
            require(receipt['sif']['status']=='passed' and receipt['docker_archive']['status']=='passed','E_IMAGE','SIF build did not pass')
            require(receipt['sif']['sha256']==files[method['sif']] and receipt['docker_archive']['sha256']==files[method['oci_archive']],'E_CHECKSUM','Conversion artifact changed')
            _,ids=archive_source_ids(method['oci_archive']);require(method['image_id'] in ids,'E_IMAGE','SIF and Docker have different OCI origins')
            if method['bundle']:
                declared=read_json(method['bundle'])['artifacts']
                for key,name in [('sif','sif'),('docker_archive','oci_archive')]:
                    expected=resolve(Path(method['bundle']).parent,declared[key]['path'])
                    require(str(expected)==method[name] and declared[key]['sha256']==files[method[name]],'E_IMAGE','Bundle runtime paths differ from frozen delivery artifacts')
    evaluator_files={}
    for cid,metric in frozen['metrics'].items():
        require(set(metric)=={'entrypoint','parameters','assets'},'E_STUDY','Metric needs explicit entrypoint, parameters and evaluator assets')
        source=inspect.getsourcefile(plugin(metric['entrypoint']));require(source,'E_METRIC','Metric source not inspectable');p=pin(source);evaluator_files[p]=files[p]
        for name,item in metric['assets'].items():
            identifier(name);require(set(item)=={'path','sha256'},'E_ASSET','Evaluator asset needs path/hash')
            p=pin(item['path']);require(files[p]==item['sha256'],'E_CHECKSUM','Evaluator asset changed')
            require(p not in input_paths and files[p] not in input_hashes,'E_EVAL_LEAK','Evaluation truth is also a method input')
            for method in frozen['methods']:
                require(p not in method['files'] and files[p] not in method['files'].values(),'E_EVAL_LEAK','Evaluation truth is also a tool asset')
            item['path']=p;evaluator_files[p]=files[p]
    for rt in frozen['runtimes']:
        require(set(rt)=={'id','backend','helper_image'},'E_STUDY','Runtime needs explicit backend and optional helper identity')
        require(rt['backend'] in ('docker','singularity','apptainer'),'E_RUNTIME','Containers required')
        if rt['helper_image']:
            require(rt['backend']!='docker' and re.fullmatch(r'sha256:[a-f0-9]{64}',rt['helper_image']),'E_IMAGE','Pin the helper identity')
    pairs=[(ds['id'],m['id']) for ds in frozen['datasets'] for m in frozen['methods'] if ds['contract_id']==m['contract_id']]
    require(pairs,'E_STUDY','No task-compatible method/data pairs')
    frozen.update(lock_version='1.0.0',frozen_at=datetime.now(timezone.utc).isoformat(),files=files,common_files=common,evaluator_files=evaluator_files,planned_pairs=len(pairs),planned_runtime_rows=len(pairs)*len(frozen['runtimes']),historical_results_imported=False,independent_fidelity='not_run')
    write_json(output,frozen)
    return {'status':'passed','lock':str(output),'sha256':sha256(output),'planned_runtime_rows':frozen['planned_runtime_rows']}


def execute(lock_path, output):
    lock_path=Path(lock_path).resolve();output=Path(output).resolve();lock=read_json(lock_path)
    require(not output.exists(),'E_OUTPUT_EXISTS','A new attempt needs a fresh directory')
    verify_files(lock['files']);output.mkdir(parents=True);write_json(output/'lock.snapshot.json',lock)
    rows=[];started=time.monotonic()
    report={'study_id':lock['study_id'],'stage':lock['stage'],'lock_sha256':sha256(lock_path),'status':'running','planned':lock['planned_runtime_rows'],'runs':rows,'fidelity':'not_run','algorithm_ranking':None,'historical_result_reuse':False}
    write_json(output/'report.json',report)
    with process.runtime_session():
        for rt in lock['runtimes']:
            for ds in lock['datasets']:
                for method in lock['methods']:
                    if method['contract_id']!=ds['contract_id']:continue
                    out=output/'runs'/rt['id']/ds['id']/method['id'];begin=time.monotonic()
                    row={'dataset':ds['id'],'cohort':ds['cohort'],'method':method['id'],'family':method['family'],'runtime':rt['id'],'request_sha256':ds['request_sha256'],'status':'not_run','output':str(out),'metrics':None,'fidelity':'not_run','runtime_scope':'docker_linux' if rt['backend']=='docker' else ('native_sif_in_nonroot_linux_helper' if rt['helper_image'] else 'native_sif_direct_host')}
                    try:
                        if method['state']!='delivered':
                            row.update(status='blocked' if method['state']=='blocked' else 'not_run',candidate_state=method['state'],reason=method['reason'])
                        else:
                            verify_files(lock['common_files']);verify_files(ds['files']);verify_files(method['files']);verify_files(lock['evaluator_files'])
                            if method['bundle']:
                                result=run_bundle(method['bundle'],ds['request'],out,rt['backend'],runtime_helper=rt['helper_image'])
                            else:
                                result=run(method['tool_record']['tool_id'],ds['request'],out,rt['backend'],image=method['image_id'] if rt['backend']=='docker' else method['sif'],tool_record=method['tool_record'],runtime_helper=rt['helper_image'])
                            row.update(status=result['status'],errors=result.get('errors',[]))
                            if result['status']=='passed':
                                require(result['tool']==method['tool_record']['tool_id'] and result['version']==method['tool_record']['version'],'E_VERSION','Executed tool/version differs from frozen choice')
                                req=read_json(ds['request']);_,data=validate_inputs(req,Path(ds['request']).parent);validate_output(req,data,result['outputs']['core'],out)
                                if ds['contract_id'] in lock['metrics']:
                                    metric=lock['metrics'][ds['contract_id']]
                                    kwargs={'assets':metric['assets']} if metric['assets'] else {}
                                    row['metrics']=plugin(metric['entrypoint'])(req,data,result,out,metric['parameters'],**kwargs)
                                row['result_sha256']=sha256(out/'result.json')
                    except KeyboardInterrupt:
                        row.update(status='cancelled',reason='Operator interrupt');row['elapsed_seconds']=time.monotonic()-begin;rows.append(row);report.update(status='cancelled',elapsed_seconds=time.monotonic()-started);write_json(output/'report.json',report);raise
                    except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
                    row['elapsed_seconds']=time.monotonic()-begin;rows.append(row);write_json(output/'report.json',report)
                    print(rt['id'],ds['id'],method['id'],row['status'],flush=True)
    report.update(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',elapsed_seconds=time.monotonic()-started,passed=sum(r['status']=='passed' for r in rows),completed=len(rows),model_cost=None)
    write_json(output/'report.json',report)
    return {k:v for k,v in report.items() if k!='runs'}


if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    f=sub.add_parser('freeze');f.add_argument('--manifest',required=True);f.add_argument('--output',required=True)
    r=sub.add_parser('run');r.add_argument('--lock',required=True);r.add_argument('--output',required=True)
    a=p.parse_args();print(freeze(a.manifest,a.output) if a.command=='freeze' else execute(a.lock,a.output))
