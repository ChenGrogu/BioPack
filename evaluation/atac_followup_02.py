"""New reference-compatibility attempt; original frozen experiment is untouched."""
from pathlib import Path
import argparse
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.arena import verify,archive_source_ids
from biopack.execution import run
from atac_round import protocol,ROOT_RUN
from atac_compare import compare,TOLERANCE

def reference(root):
    p=protocol(root);prior=read_json(root/'reference-attempt-01/report.json')
    out=root/'reference-compat-02';require(not out.exists(),'E_OUTPUT_EXISTS','Keep compatibility attempts');out.mkdir()
    code=out/'code';code.mkdir();source=ROOT/'evaluation/atac_reference_snap_canonical.py';target=code/source.name;shutil.copyfile(source,target)
    frozen={str(target):sha256(target),str(source):sha256(source),str(Path(__file__)):sha256(__file__)}
    write_json(out/'protocol.json',{'status':'fixed_before_retry','files':frozen,
        'parent_protocol_sha256':sha256(root/'analysis-protocol.json'),'comparison_tolerance':TOLERANCE,
        'repair':'Explicit CSR index sorting with exact coordinate/value equality, followed by strict int32-to-float64 roundtrip; native API and parameters unchanged',
        'previous_attempt_status':prior['status'],'prior_compatibility_failure':'reference-compat-01/report.json; CSR astype reordered unsorted indices before method execution','no_reference_results_edited':True,'scope':'SnapATAC2 only; developer compatibility intervention'})
    rows=[]
    for previous in prior['runs']:
        if previous['tool']!='snapatac2-spectral':continue
        require(previous['status']=='failed','E_PROTOCOL','Unexpected original status')
        protocol(root);verify({'files':frozen});request=next(Path(q) for q in p['datasets'] if Path(q).parent.name==previous['dataset'])
        dest=out/previous['dataset'];dest.mkdir();work=dest/'work';work.mkdir()
        cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
             '--security-opt','no-new-privileges','--cpus','2','--memory','6144m','--tmpfs','/tmp:rw,size=128m',
             '--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OMP_NUM_THREADS=2','-e','OPENBLAS_NUM_THREADS=2']
        for host,mount,ro in [(request.parent,'/inputs',True),(code,'/reference',True),(dest,'/outputs',False),(work,'/work',False)]:
            cmd+=['--mount',f'type=bind,source={host},target={mount}'+(',readonly' if ro else '')]
        cmd+=['--entrypoint','/opt/snap-env/bin/python',p['image_id'],'-I','/reference/'+source.name,'/inputs/request.json','/outputs']
        row={'dataset':previous['dataset'],'tool':'snapatac2-spectral','status':'not_run','output':str(dest),'command':cmd};start=time.monotonic()
        try:
            with (dest/'runtime.log').open('w',encoding='utf8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=300)
            row['returncode']=r.returncode;require(r.returncode==0,'E_REFERENCE','See compatibility runtime.log')
            actual=root/'docker-attempt-01'/previous['dataset']/'snapatac2-spectral'
            row['comparison']=compare(actual,dest);row['status']='passed'
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
        row['elapsed_seconds']=time.monotonic()-start;rows.append(row)
        write_json(out/'report.json',{'status':'running','runs':rows})
    result={'status':'passed' if len(rows)==2 and all(r['status']=='passed' for r in rows) else 'failed','planned':2,'passed':sum(r['status']=='passed' for r in rows),'runs':rows}
    write_json(out/'report.json',result)
    accepted=[{**r,'attempt':'reference-attempt-01'} for r in prior['runs'] if r['status']=='passed']
    accepted += [{**r,'attempt':'reference-compat-02'} for r in rows if r['status']=='passed']
    summary={'status':'passed' if len(accepted)==4 else 'failed','planned_unique_cases':4,'passed_unique_cases':len(accepted),
             'original_attempt':{'passed':2,'failed':2,'report':'reference-attempt-01/report.json'},
             'compatibility_attempt':{'passed':result['passed'],'failed':len(rows)-result['passed'],'report':'reference-compat-02/report.json'},
             'prior_compatibility_attempt':{'passed':0,'failed':2,'report':'reference-compat-01/report.json'},'reference_process_attempts':8,'completed_original_fits':len(accepted),'tolerance':TOLERANCE,'runs':accepted}
    write_json(root/'reference-accepted-02.json',summary);return result

def sif(root):
    p=protocol(root);refs=read_json(root/'reference-accepted-02.json');require(refs['status']=='passed','E_REFERENCE','Reference comparisons incomplete')
    verify(read_json(root/'reference-compat-02/protocol.json'))
    delivery=root/'delivery';receipt=read_json(delivery/'image-artifacts.json');image=delivery/'image.sif'
    require(sha256(image)==receipt['sif']['sha256'],'E_CHECKSUM','SIF differs')
    _,ids=archive_source_ids(delivery/'image.docker.tar');require(p['image_id'] in ids,'E_IMAGE','Wrong OCI archive')
    helpers=read_json(ROOT/'artifacts/arena-annotation-recovery-20261125/sif-helpers.json')
    out=root/'sif-attempt-01';require(not out.exists(),'E_OUTPUT_EXISTS','Keep SIF attempts');out.mkdir()
    refhash={str(Path(r['output'])/'reference.tsv'):sha256(Path(r['output'])/'reference.tsv') for r in refs['runs']}
    refhash[str(root/'reference-accepted-02.json')]=sha256(root/'reference-accepted-02.json')
    write_json(out/'protocol.json',{'references':refhash,'helpers':helpers,'scope':'native SIF via non-root offline Docker Linux helpers; direct host/HPC not_run','runner_sha256':sha256(__file__)})
    rows=[]
    for runtime,helper in helpers.items():
        for request in map(Path,p['datasets']):
            for tool in p['tools']:
                protocol(root);verify({'files':refhash});dest=out/runtime/request.parent.name/tool['tool_id'];start=time.monotonic()
                row={'runtime':runtime,'tool':tool['tool_id'],'dataset':request.parent.name,'status':'not_run','output':str(dest),'request_sha256':sha256(request)}
                try:
                    result=run(tool['tool_id'],request,dest,runtime,image=str(image),tool_record=tool,runtime_helper=helper)
                    require(result['status']=='passed','E_EXECUTION',str(result.get('errors')))
                    reference_path=next(r['output'] for r in refs['runs'] if r['tool']==tool['tool_id'] and r['dataset']==request.parent.name)
                    row['comparison']=compare(dest,reference_path);row['status']='passed'
                except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
                row['elapsed_seconds']=time.monotonic()-start;rows.append(row);write_json(out/'report.json',{'status':'running','runs':rows})
    result={'status':'passed' if all(r['status']=='passed' for r in rows) else 'failed','planned':len(rows),'passed':sum(r['status']=='passed' for r in rows),'runs':rows,'direct_host_hpc':'not_run'}
    write_json(out/'report.json',result);return result

if __name__=='__main__':
    import os
    os.environ['BIOPACK_JOB_ROOT']=str(ROOT_RUN/'runtime-jobs')
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['reference','sif']);args=parser.parse_args()
    result=globals()[args.phase](ROOT_RUN);print({k:v for k,v in result.items() if k!='runs'})
    raise SystemExit(0 if result['status']=='passed' else 1)
