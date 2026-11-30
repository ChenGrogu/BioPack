"""Append-only full-data development runs before the formal heldout freeze."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.execution import run
from biopack.validation import validate_inputs

STUDY=Path('D:/BioPack/formal-study-20261125')
BASE='sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064'


def prepare():
    dest=STUDY/'calibration-inputs-01';dest.mkdir(exist_ok=False)
    rows=[]
    with process.runtime_session():
        for kind,source in [('airway',ROOT/'artifacts/arena-airway-20261125'),('atac',ROOT/'artifacts/arena-atac-20261125/downloads')]:
            cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cpus','4','--memory','12288m','--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,size=128m']
            for src,target,ro in [(ROOT/'evaluation/formal_prepare_full.py','/prepare.py',True),(source,'/source',True),(dest,'/outputs',False)]:
                cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
            cmd+=['--entrypoint','python',BASE,'/prepare.py',kind,'--source','/source','--output','/outputs']
            start=time.monotonic()
            with (dest/(kind+'.log')).open('w',encoding='utf-8') as log:
                result=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=900)
            row=dict(kind=kind,command=cmd,returncode=result.returncode,elapsed_seconds=time.monotonic()-start,status='passed' if result.returncode==0 else 'failed')
            rows.append(row);write_json(dest/'preparation-report.json',rows);print(kind,row['status'],flush=True)
    return rows


def freeze():
    dest=STUDY/'calibration-protocol-01.json';require(not dest.exists(),'E_OUTPUT_EXISTS','Freeze exists')
    from biopack.common import tools_registry
    tool_map={t['tool_id']:t for t in tools_registry() if not t.get('bundle')}
    atac=read_json(ROOT/'artifacts/arena-atac-20261125/registry.json')['tools']
    print('paired tools',[k for k in tool_map if 'paired' in k],flush=True)
    runs=[];files={}
    for reqpath in sorted((STUDY/'calibration-inputs-01').glob('*/request.json')):
        req=read_json(reqpath);validate_inputs(req,reqpath.parent)
        if req['contract_id'].startswith('differential_expression'):
            methods=[t for t in tool_map.values() if t['contract_id']==req['contract_id']]
            image=BASE
        else:
            methods=atac;image='sha256:15c4f1d0fd97cb8263dac46e5d0ab1d6f3565baa63a168d551fe442f2e809793'
        require(len(methods)==2,'E_PROTOCOL','Expected two development methods per task')
        for t in methods:
            runs.append(dict(dataset=reqpath.parent.name,request=str(reqpath),request_sha256=sha256(reqpath),tool=t,image=image))
        for p in reqpath.parent.iterdir():
            if p.is_file():files[str(p)]=sha256(p)
    for folder,glob in [('biopack','*.py'),('task_specs','*.json'),('data_types','*.json'),('tools','*.json')]:
        for p in (ROOT/folder).rglob(glob):files[str(p)]=sha256(p)
    for name in ['formal_calibration.py','formal_prepare_full.py','atac_compare.py','atac_reference_signac.py','atac_reference_signac.R','atac_reference_snap_canonical.py','airway_paired_reference.py','airway_paired_reference.R']:
        p=ROOT/'evaluation'/name;files[str(p)]=sha256(p)
    write_json(dest,dict(stage='development_full_scale_calibration',formal_heldout=False,runs=runs,files=files,reference_tolerances={'atac_normalized_gram':1e-5,'de_rtol':1e-6,'de_atol':1e-8},resource_limits=dict(cpus=4,memory_mb=12288,timeout_seconds=1800),measured_cost=None,manual_adaptation='developer authored, not automatic'))
    print('frozen',len(runs),'runs',len(files),'files',flush=True)


def execute(attempt):
    protocol=read_json(STUDY/'calibration-protocol-01.json')
    dest=STUDY/f'calibration-analysis-{attempt:02d}';dest.mkdir(exist_ok=False)
    os.environ['BIOPACK_JOB_ROOT']=str(STUDY/'runtime-jobs')
    rows=[]
    with process.runtime_session():
        for case in protocol['runs']:
            for path,expected in protocol['files'].items():require(sha256(path)==expected,'E_FROZEN',f'Changed calibration file: {path}')
            output=dest/case['dataset']/case['tool']['tool_id'];start=time.monotonic()
            row={k:case[k] for k in ('dataset','request','request_sha256','image')};row.update(tool=case['tool']['tool_id'],status='not_run',output=str(output))
            try:
                result=run(row['tool'],case['request'],output,'docker',image=case['image'],tool_record=case['tool'])
                row.update(status=result['status'],errors=result.get('errors',[]))
                if (output/'result.json').exists():row['result_sha256']=sha256(output/'result.json')
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row)
            write_json(dest/'report.json',dict(status='running',runs=rows,planned=len(protocol['runs'])))
            print(case['dataset'],row['tool'],row['status'],round(row['elapsed_seconds'],1),flush=True)
    write_json(dest/'report.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,planned=len(protocol['runs']),protocol_sha256=sha256(STUDY/'calibration-protocol-01.json'),formal_heldout=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','freeze','run']);p.add_argument('--attempt',type=int,default=1);args=p.parse_args()
    if args.phase=='prepare':prepare()
    elif args.phase=='freeze':freeze()
    else:execute(args.attempt)
