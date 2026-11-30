"""Standalone verifier for a version-bound, portable real-data example bank.

Requires BioPack analysis dependencies. Executes content checks only, no method.
"""
import argparse
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import biopack
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.validation import validate_inputs, validate_output


def contained(root,relative):
    root=Path(root).resolve()
    require(not Path(relative).is_absolute() and ':' not in str(relative),'E_PATH','Example path must be relative')
    path=(root/relative).resolve()
    require(path.is_relative_to(root),'E_PATH','Example path escapes the bank')
    return path


def validate_case(root,case):
    request_path=contained(root,case['request'])
    require(sha256(request_path)==case['request_sha256'],'E_CHECKSUM','Example request changed')
    request=read_json(request_path)
    require(request['contract_id']==case['contract_id'],'E_CONTRACT','Example interface changed')
    for desc in request['inputs'].values():
        path=(request_path.parent/desc['path']).resolve()
        require(path.is_relative_to(Path(root).resolve()),'E_PATH','Example input escapes bank')
    row={k:case[k] for k in ('id','kind','contract_id','expected')};start=time.monotonic();phase='input'
    try:
        _,loaded=validate_inputs(request,request_path.parent)
        if case['kind'] in ('output','output_negative'):
            phase='output'
            result_path=contained(root,case['result'])
            require(sha256(result_path)==case['result_sha256'],'E_CHECKSUM','Example result receipt changed')
            result=read_json(result_path)
            expected_status='expected_invalid_fixture' if case['kind']=='output_negative' else 'passed'
            require(result['status']==expected_status,'E_EVIDENCE','Output receipt/fixture status differs')
            require(result['contract_id']==request['contract_id'],'E_CONTRACT','Output receipt interface differs')
            validate_output(request,loaded,result['outputs']['core'],result_path.parent)
        row.update(observed='accepted',code=None);del loaded
    except Exception as exc:
        row.update(observed='rejected' if getattr(exc,'code',None) else 'execution_error',code=getattr(exc,'code',None),error=str(exc))
    row['phase']=phase
    row['correct']=row['observed']==case['expected'] and (case['expected']=='accepted' or
        (row['code']==case['expected_error_code'] and (case['kind']!='output_negative' or phase=='output')))
    row['elapsed_seconds']=time.monotonic()-start
    return row


def verify(manifest_path,output):
    manifest_path=Path(manifest_path).resolve();root=manifest_path.parent;manifest=read_json(manifest_path)
    output=Path(output).resolve();require(not output.exists(),'E_OUTPUT_EXISTS','Keep earlier verification receipts')
    for relative,expected in manifest['engine_files'].items():
        prefix,relative_path=relative.split('/',1)
        require(prefix in ('code','resources'),'E_ENGINE_VERSION','Unknown validation engine namespace')
        parent=Path(biopack.__file__).resolve().parent if prefix=='code' else ROOT
        require(sha256(contained(parent,relative_path))==expected,'E_ENGINE_VERSION','Installed validation engine differs from this example bank: '+relative)
    for relative,expected in manifest['files'].items():
        require(sha256(contained(root,relative))==expected,'E_CHECKSUM','Example bank content changed: '+relative)
    rows=[];record=dict(status='running',manifest_sha256=sha256(manifest_path),runs=rows,new_method_runs=0,new_native_fits=0,
        independent_review='pending',profile_lifecycle_promotion=False)
    write_json(output,record)
    for case in manifest['cases']:
        rows.append(validate_case(root,case));write_json(output,record)
        print(case['id'],rows[-1]['observed'],rows[-1].get('code'),flush=True)
    record.update(status='passed_portable_example_checks' if all(r['correct'] for r in rows) else 'failed_example_checks',
        passed=sum(r['correct'] for r in rows),total=len(rows),valid_inputs=sum(r['kind']=='input_positive' for r in rows),
        invalid_inputs=sum(r['kind']=='input_negative' for r in rows),historical_outputs=sum(r['kind']=='output' for r in rows),
        invalid_outputs=sum(r['kind']=='output_negative' for r in rows))
    write_json(output,record);print(record['status'],flush=True)
    return record


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();record=verify(args.manifest,args.output)
    sys.exit(0 if record['status']=='passed_portable_example_checks' else 1)
