"""Append-only real-data development experiment using the generic scheduler."""
import argparse
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.arena import verify,archive_source_ids
from biopack.execution import run
from biopack.validation import validate_inputs,validate_output
from atac_compare import compare

ROOT_RUN=ROOT/'artifacts/arena-atac-20261125'

def protocol(root):
    p=read_json(root/'analysis-protocol.json');verify({'files':p['files']});return p

def prepare(root):
    require(not (root/'analysis-protocol.json').exists(),'E_OUTPUT_EXISTS','Do not overwrite protocol')
    build=read_json(root/'build-02/receipt.json');require(build['status']=='passed','E_IMAGE','Build not passed')
    # Native SIF helpers unpack into memory. Reserve this overhead before any fit,
    # preserving the initial 3 GiB preparation requests and all count receipts.
    execution_inputs=root/'execution-inputs';execution_inputs.mkdir()
    for original in sorted((root/'prepared').glob('*/request.json')):
        target=execution_inputs/original.parent.name
        shutil.copytree(original.parent,target)
        request=read_json(target/'request.json');request['execution']['memory_mb']=6144
        write_json(target/'request.json',request)
    write_json(root/'analysis-resource-plan.json',{'status':'fixed_before_analysis','memory_mb':6144,
        'cpus':2,'timeout_seconds':300,'reason':'reserve native SIF helper unpacking overhead',
        'initial_requests_preserved':'prepared/; original 3072 MiB estimates not executed',
        'measured_peak_memory_bytes':None,'build_memory_limit':'not independently enforced/measured'})
    refs=root/'reference-code';refs.mkdir()
    for name in ('atac_reference_signac.py','atac_reference_signac.R','atac_reference_snap.py'):
        shutil.copyfile(ROOT/'evaluation'/name,refs/name)
    files=list(refs.iterdir())+[ROOT/'evaluation'/n for n in ('atac_round.py','atac_compare.py','atac_prepare_data.py')]
    files += list((ROOT/'adapters/atac_embedding').glob('*'))
    files += list((ROOT/'biopack').rglob('*.py'))
    files += list((ROOT/'task_specs').rglob('*.json'))+list((ROOT/'data_types').rglob('*.json'))
    files += [root/'registry.json',root/'development-plan.json',root/'preparation-protocol.json',root/'analysis-resource-plan.json']
    files += list((root/'prepared').rglob('*.json'))+list((root/'prepared').rglob('*.h5ad'))
    files += list(execution_inputs.rglob('*'))
    context=root/'build-02/context';manifest=read_json(context/'context-manifest.json')
    files += [context/'context-manifest.json']+[context/x['path'] for x in manifest['files']]
    for p in execution_inputs.glob('*/request.json'):validate_inputs(read_json(p),p.parent)
    result={'status':'frozen_before_analysis','image_id':build['image_id'],
            'datasets':[str(p) for p in sorted(execution_inputs.glob('*/request.json'))],
            'tools':read_json(root/'registry.json')['tools'],
            'reference_comparison':'independent source calls; same pinned image, not independently rebuilt environments',
            'files':{str(p):sha256(p) for p in files if p.is_file()},'origin':'developer-authored pilot',
            'tolerance':1e-5,'seeds':[17],'held_out':False}
    write_json(root/'analysis-protocol.json',result)
    return {'status':'passed','frozen_files':len(result['files'])}

def docker(root,attempt):
    p=protocol(root);out=root/f'docker-attempt-{attempt:02d}';require(not out.exists(),'E_OUTPUT_EXISTS','Keep prior runs');out.mkdir()
    rows=[]
    for request_path in p['datasets']:
        request=Path(request_path)
        for tool in p['tools']:
            protocol(root);dest=out/request.parent.name/tool['tool_id'];start=time.monotonic()
            row={'dataset':request.parent.name,'tool':tool['tool_id'],'runtime':'docker','request':str(request),
                 'request_sha256':sha256(request),'output':str(dest),'status':'not_run'}
            try:
                result=run(tool['tool_id'],request,dest,'docker',image=p['image_id'],tool_record=tool)
                require(result['status']=='passed','E_EXECUTION',str(result.get('errors')))
                _,loaded=validate_inputs(read_json(request),request.parent)
                validate_output(read_json(request),loaded,result['outputs']['core'],dest)
                row['status']='passed'
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row)
            write_json(out/'report.json',{'status':'running','runs':rows})
    result={'status':'passed' if all(r['status']=='passed' for r in rows) else 'failed','planned':len(p['datasets'])*len(p['tools']),
            'passed':sum(r['status']=='passed' for r in rows),'runs':rows,'protocol_sha256':sha256(root/'analysis-protocol.json')}
    write_json(out/'report.json',result);return result

def references(root,attempt):
    p=protocol(root);prior=read_json(root/f'docker-attempt-{attempt:02d}/report.json')
    out=root/f'reference-attempt-{attempt:02d}';require(not out.exists(),'E_OUTPUT_EXISTS','Keep prior references');out.mkdir()
    rows=[]
    reference_calls={'signac-lsi':('python','atac_reference_signac.py'),
                     'snapatac2-spectral':('/opt/snap-env/bin/python','atac_reference_snap.py')}
    for actual in prior['runs']:
        if actual['status']!='passed':continue
        protocol(root);request=Path(actual['request']);dest=out/actual['dataset']/actual['tool'];dest.mkdir(parents=True);work=dest/'work';work.mkdir()
        exe,script=reference_calls[actual['tool']]
        cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
             '--security-opt','no-new-privileges','--cpus','2','--memory','6144m','--tmpfs','/tmp:rw,size=128m',
             '--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OMP_NUM_THREADS=2','-e','OPENBLAS_NUM_THREADS=2']
        for source,target,ro in [(request.parent,'/inputs',True),(root/'reference-code','/reference',True),(dest,'/outputs',False),(work,'/work',False)]:
            cmd+=['--mount',f'type=bind,source={source},target={target}'+(',readonly' if ro else '')]
        cmd+=['--entrypoint',exe,p['image_id']]+(['-I'] if actual['tool']=='snapatac2-spectral' else [])+['/reference/'+script,'/inputs/request.json','/outputs']
        row={'dataset':actual['dataset'],'tool':actual['tool'],'command':cmd,'output':str(dest),'status':'not_run'};start=time.monotonic()
        try:
            with (dest/'runtime.log').open('w',encoding='utf8') as log:completed=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=300)
            row['returncode']=completed.returncode
            require(completed.returncode==0,'E_REFERENCE','Original reference failed; see log')
            row['comparison']=compare(actual['output'],dest);row['status']='passed'
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
        row['elapsed_seconds']=time.monotonic()-start;rows.append(row);write_json(out/'report.json',{'status':'running','runs':rows})
    planned=len(p['datasets'])*len(p['tools'])
    result={'status':'passed' if len(rows)==planned and all(r['status']=='passed' for r in rows) else 'failed',
            'planned':planned,'passed':sum(r['status']=='passed' for r in rows),'runs':rows}
    write_json(out/'report.json',result);return result

def sif(root,attempt):
    p=protocol(root);refs=read_json(root/f'reference-attempt-{attempt:02d}/report.json')
    require(refs['status']=='passed','E_REFERENCE','Original comparisons incomplete')
    delivery=root/'delivery';receipt=read_json(delivery/'image-artifacts.json');image=delivery/'image.sif'
    require(sha256(image)==receipt['sif']['sha256'],'E_CHECKSUM','SIF differs')
    _,ids=archive_source_ids(delivery/'image.docker.tar');require(p['image_id'] in ids,'E_IMAGE','Wrong OCI archive')
    helpers=read_json(ROOT/'artifacts/arena-annotation-recovery-20261125/sif-helpers.json')
    out=root/f'sif-attempt-{attempt:02d}';require(not out.exists(),'E_OUTPUT_EXISTS','Keep SIF attempts');out.mkdir()
    refhash={str(Path(r['output'])/'reference.tsv'):sha256(Path(r['output'])/'reference.tsv') for r in refs['runs']}
    write_json(out/'protocol.json',{'references':refhash,'helpers':helpers,'scope':'native SIF via non-root offline Docker Linux helpers; direct host/HPC not_run'})
    rows=[]
    for runtime,helper in helpers.items():
        for request in map(Path,p['datasets']):
            for tool in p['tools']:
                protocol(root);verify({'files':refhash});dest=out/runtime/request.parent.name/tool['tool_id'];start=time.monotonic()
                row={'runtime':runtime,'tool':tool['tool_id'],'dataset':request.parent.name,'status':'not_run','output':str(dest),'request_sha256':sha256(request)}
                try:
                    result=run(tool['tool_id'],request,dest,runtime,image=str(image),tool_record=tool,runtime_helper=helper)
                    require(result['status']=='passed','E_EXECUTION',str(result.get('errors')))
                    reference=next(r['output'] for r in refs['runs'] if r['tool']==tool['tool_id'] and r['dataset']==request.parent.name)
                    row['comparison']=compare(dest,reference);row['status']='passed'
                except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
                row['elapsed_seconds']=time.monotonic()-start;rows.append(row);write_json(out/'report.json',{'status':'running','runs':rows})
    result={'status':'passed' if all(r['status']=='passed' for r in rows) else 'failed','planned':len(rows),'passed':sum(r['status']=='passed' for r in rows),'runs':rows,'direct_host_hpc':'not_run'}
    write_json(out/'report.json',result);return result

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['prepare','docker','reference','sif']);parser.add_argument('--attempt',type=int,default=1)
    args=parser.parse_args()
    import os
    os.environ['BIOPACK_JOB_ROOT']=str(ROOT_RUN/'runtime-jobs')
    result=prepare(ROOT_RUN) if args.phase=='prepare' else globals()[{'reference':'references'}.get(args.phase,args.phase)](ROOT_RUN,args.attempt)
    print({k:v for k,v in result.items() if k!='runs'})
    raise SystemExit(0 if result['status']=='passed' else 1)
