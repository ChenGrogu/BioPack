"""Append-only development evaluation of one SingleR workflow.

Uses the existing arena, container transport, validation and metric reader.
This script is an experiment driver, not a method-selection branch in BioPack.
"""
import argparse
import copy
import os
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.arena import freeze, execute, verify, archive_source_ids
from biopack.common import ROOT, read_json, write_json, sha256, require, plugin
from biopack.execution import run
from biopack.validation import validate_inputs, validate_output
from singler_compare import compare, RTOL, ATOL


def check_protocol(root):
    protocol=read_json(root/'reference-protocol.json')
    verify({'files':protocol['files']})
    verify(read_json(root/'arena.lock.json'))
    return protocol


def prepare(root):
    require(not (root/'arena.lock.json').exists(),'E_OUTPUT_EXISTS','Keep prior frozen attempts')
    parent=ROOT/'artifacts/arena-annotation-recovery-20261125'
    prior=read_json(parent/'arena.lock.json');verify(prior)
    image=read_json(root/'build-01/receipt.json')['image_id']
    actual=process.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],text=True).strip()
    require(actual==image,'E_IMAGE','Built image absent')
    write_json(root/'registry.json',{'tools':[read_json(root/'tool.json')]})
    old_registry=os.environ.get('BIOPACK_BUNDLE_REGISTRY')
    os.environ['BIOPACK_BUNDLE_REGISTRY']=str(root/'registry.json')
    try:
        plan={key:copy.deepcopy(prior[key]) for key in ('stage','contract_id','metric')}
        plan.update(arena_id='muraro-singler-increment-20261125',methods=[{'id':'singler','tool':'singler-reference'}],
                    datasets=[{'id':d['id'],'request':d['request']} for d in prior['datasets']],
                    runtimes=[{'id':'docker','backend':'docker','image':image}])
        write_json(root/'arena.json',plan)
        freeze(root/'arena.json',root/'arena.lock.json')
    finally:
        if old_registry is None:os.environ.pop('BIOPACK_BUNDLE_REGISTRY',None)
        else:os.environ['BIOPACK_BUNDLE_REGISTRY']=old_registry
    refs=root/'reference-code';refs.mkdir()
    for name in ('singler_reference.py','singler_reference.R'):
        shutil.copyfile(ROOT/'evaluation'/name,refs/name)
    files=[ROOT/'evaluation'/name for name in ('singler_reference.py','singler_reference.R','singler_compare.py','singler_round.py')]
    files += list(refs.iterdir())+[root/'tool.json',root/'registry.json',root/'build-01/context/context-manifest.json']
    files += [root/'build-01/context'/e['path'] for e in read_json(root/'build-01/context/context-manifest.json')['files']]
    write_json(root/'reference-protocol.json',{'status':'frozen_before_analysis','image_id':image,
               'files':{str(p):sha256(p) for p in files},'rtol':RTOL,'atol':ATOL,
               'identity_and_pruning':'exact ordered strings; native NA preserved',
               'comparison':'labels, margin, pruning and all original scores',
               'reference_preparation':'separate Python TSV serialization and independent direct R call',
               'same_environment':'same pinned image; not independently reconstructed installation',
               'scientific_runs_started':False,'source_lock_sha256':sha256(parent/'arena.lock.json')})
    return {'status':'passed','lock':str(root/'arena.lock.json')}


def references(root, attempt):
    protocol=check_protocol(root)
    lock=read_json(root/'arena.lock.json')
    arena=read_json(root/f'attempt-{attempt:02d}/report.json')
    require(arena['status']=='passed','E_REFERENCE','Need accepted adapter outputs')
    out=root/f'reference-{attempt:02d}'
    require(not out.exists(),'E_OUTPUT_EXISTS','Keep reference attempts');out.mkdir()
    rows=[]
    for ds in lock['datasets']:
        check_protocol(root)
        request=Path(ds['request']);req=read_json(request)
        allowed={request.resolve()} | {(request.parent/d['path']).resolve() for d in req['inputs'].values()}
        require({p.resolve() for p in request.parent.iterdir()}==allowed,'E_EVAL_LEAK','Input mount contains undeclared files')
        dest=out/ds['id'];dest.mkdir();work=dest/'work';work.mkdir()
        actual=root/f'attempt-{attempt:02d}'/ds['id']/'singler'/'docker'
        # The arena defines its directory order; read it instead of guessing.
        row=next(r for r in arena['runs'] if r['dataset']==ds['id'])
        actual=Path(row['output'])
        cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
             '--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','1','--memory','2048m',
             '--tmpfs','/tmp:rw,size=64m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work',
             '-e','OPENBLAS_NUM_THREADS=1','-e','OMP_NUM_THREADS=1']
        for source,target,ro in [(request.parent,'/inputs',True),(root/'reference-code','/reference',True),(dest,'/outputs',False),(work,'/work',False)]:
            cmd+=['--mount',f'type=bind,source={source},target={target}'+(',readonly' if ro else '')]
        cmd+=['--entrypoint','python',protocol['image_id'],'/reference/singler_reference.py',
              '--request','/inputs/'+request.name,'--output','/outputs']
        started=time.monotonic();item={'dataset':ds['id'],'method':'singler','command':cmd,'status':'not_run'}
        try:
            with (dest/'runtime.log').open('w',encoding='utf-8') as log:
                completed=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=180)
            item['returncode']=completed.returncode
            require(completed.returncode==0,'E_REFERENCE','Direct original call failed; see runtime.log')
            item['comparison']=compare(actual,dest);item['status']='passed'
        except Exception as exc:item.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
        item['elapsed_seconds']=time.monotonic()-started;rows.append(item)
        write_json(out/'report.json',{'status':'running','runs':rows})
    result={'status':'passed' if all(r['status']=='passed' for r in rows) else 'failed','planned':len(rows),
            'passed':sum(r['status']=='passed' for r in rows),'independent_fits':len(rows),'runs':rows,
            'protocol_sha256':sha256(root/'reference-protocol.json')}
    write_json(out/'report.json',result)
    return {k:v for k,v in result.items() if k!='runs'}


def sif_runs(root, attempt):
    protocol=check_protocol(root);lock=read_json(root/'arena.lock.json')
    refs=root/f'reference-{attempt:02d}'
    require(read_json(refs/'report.json')['status']=='passed','E_REFERENCE','Need independent comparisons')
    delivery=root/'delivery';receipt=read_json(delivery/'image-artifacts.json')
    sif=delivery/'image.sif';archive=delivery/'image.docker.tar'
    require(sha256(sif)==receipt['sif']['sha256'] and sha256(archive)==receipt['docker_archive']['sha256'],
            'E_CHECKSUM','Changed image artifacts')
    _,ids=archive_source_ids(archive)
    require(protocol['image_id'] in ids,'E_IMAGE','SIF has different OCI provenance')
    helpers=read_json(ROOT/'artifacts/arena-annotation-recovery-20261125/sif-helpers.json')
    out=root/f'sif-attempt-{attempt:02d}';require(not out.exists(),'E_OUTPUT_EXISTS','Keep SIF attempts');out.mkdir()
    files={str(p):sha256(p) for p in refs.rglob('*.tsv')}
    write_json(out/'protocol.json',{'reference_files':files,'helpers':helpers,'sif_sha256':sha256(sif),
                                  'scope':'Non-root offline native SIF in Docker Linux helper; direct host/HPC not_run'})
    rows=[]
    for runtime,helper in helpers.items():
        for ds in lock['datasets']:
            check_protocol(root);verify({'files':files})
            dest=out/runtime/ds['id'];start=time.monotonic()
            item={'runtime':runtime,'dataset':ds['id'],'method':'singler','output':str(dest),'status':'not_run'}
            try:
                result=run('singler-reference',ds['request'],dest,runtime,image=str(sif),
                           tool_record=read_json(root/'tool.json'),runtime_helper=helper)
                require(result['status']=='passed','E_EXECUTION',str(result.get('errors')))
                req=read_json(ds['request']);_,data=validate_inputs(req,Path(ds['request']).parent)
                validate_output(req,data,result['outputs']['core'],dest)
                item['comparison']=compare(dest,refs/ds['id'])
                metric=lock['metric'];item['metrics']=plugin(metric['entrypoint'])(req,data,result,dest,metric['parameters'],assets=metric['assets'])
                item['status']='passed'
            except Exception as exc:item.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
            item['elapsed_seconds']=time.monotonic()-start;rows.append(item)
            write_json(out/'report.json',{'status':'running','runs':rows})
    result={'status':'passed' if all(r['status']=='passed' for r in rows) else 'failed','planned':len(rows),
            'passed':sum(r['status']=='passed' for r in rows),'independent_fits_added':0,'runs':rows,
            'direct_host_hpc':'not_run','scope':'Native SIF in non-root offline Docker helpers'}
    write_json(out/'report.json',result)
    return {k:v for k,v in result.items() if k!='runs'}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['prepare','docker','reference','sif'])
    parser.add_argument('--root',required=True);parser.add_argument('--attempt',type=int,default=1)
    args=parser.parse_args();root=Path(args.root).resolve()
    os.environ['BIOPACK_JOB_ROOT']=str(root/'runtime-jobs')
    if args.phase=='prepare':result=prepare(root)
    elif args.phase=='docker':
        check_protocol(root);result=execute(root/'arena.lock.json',root/f'attempt-{args.attempt:02d}')
    elif args.phase=='reference':result=references(root,args.attempt)
    else:result=sif_runs(root,args.attempt)
    print({k:v for k,v in result.items() if k!='runs'})
    raise SystemExit(0 if result['status']=='passed' else 1)
