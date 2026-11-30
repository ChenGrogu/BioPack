"""Verify real completed bundles with independent APIs and native SIF runtimes."""
import argparse,json,subprocess,time,shutil
from pathlib import Path
from biopack.common import ROOT,write_json,read_json,sha256
from biopack.packaging.controller import run_bundle

def verify(trial,staging=None,attempt='verification'):
    folder=Path(trial).resolve();rows=[]
    if attempt not in ('verification','verification-resumed','verification-after-host-repair'):raise ValueError('Unknown verification attempt')
    receipt_path=folder/(attempt+'.json')
    if receipt_path.exists():raise ValueError('Preserve existing verification; use a separate attempt')
    for bundle_path in sorted(folder.glob('methods/*/bundle.json')):
        bundle=read_json(bundle_path);key=bundle['tool']['tool_id'];method=folder/attempt/key;method.mkdir(parents=True,exist_ok=True)
        native_bundle=bundle_path
        if staging:
            stage=Path(staging).resolve()/folder.name/attempt/key;stage.mkdir(parents=True,exist_ok=False)
            sif=bundle['artifacts']['sif'];source=bundle_path.parent/sif['path'];target=stage/sif['path']
            shutil.copyfile(source,target)
            assert sha256(target)==sif['sha256'],'Staged SIF checksum differs'
            shutil.copyfile(bundle_path,stage/'bundle.json');shutil.copytree(bundle_path.parent/'assets',stage/'assets')
            native_bundle=stage/'bundle.json'
            write_json(method/'sif-staging.json',{'source':str(source),'copy':str(target),'sha256':sif['sha256'],'status':'passed','purpose':'Host storage staging only; identical SIF and byte-identical requests, no adapter/algorithm changes'})
        state=read_json(folder/'state.json')['capabilities'][key]
        tests=next(a for a in state['attempts'] if a.get('status')=='passed')['tests']
        versions=bundle['installed_versions']['installed_versions']
        for n,test in enumerate(tests):
            request=Path(test['request']).resolve();actual=folder/test['output'];refout=method/f'reference-{n}.json';log=method/f'reference-{n}.log'
            command=['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--user','65532:65532','--tmpfs','/tmp:rw,exec,size=512m','-e','NUMBA_CACHE_DIR=/tmp/numba','-e','MPLCONFIGDIR=/tmp/matplotlib','--mount',f'type=bind,source={request.parent},target=/data,readonly','--mount',f'type=bind,source={actual},target=/actual,readonly','--mount',f'type=bind,source={method},target=/verification','--mount',f'type=bind,source={ROOT / "evaluation/paper_knowledge_reference.py"},target=/reference.py,readonly','--entrypoint','python',bundle['image_id'],'/reference.py','--request','/data/'+request.name,'--result','/actual','--output','/verification/'+refout.name]
            started=time.monotonic()
            with log.open('w',encoding='utf8') as stream:r=subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT,timeout=300)
            rows.append({'tool':key,'contract_id':bundle['contract_id'],'check':'independent_reference','status':'passed' if r.returncode==0 else 'failed','request_sha256':sha256(request),'receipt':str(refout) if refout.exists() else None,'log':str(log),'elapsed_seconds':time.monotonic()-started,'installed_versions':versions})
            write_json(receipt_path,rows)
            for runtime,helper in [('apptainer','biopack/sif-builder:1.5.5'),('singularity','biopack/singularity-helper:4.6.0')]:
                output=method/f'{runtime}-{n}';started=time.monotonic()
                try:
                    result=run_bundle(native_bundle,request,output,runtime,helper)
                    row={'status':result['status'],'errors':result.get('errors',[]),'output':str(output)}
                except Exception as exc:row={'status':'failed','error':{'code':getattr(exc,'code','E_VERIFICATION'),'message':str(exc)}}
                rows.append({'tool':key,'contract_id':bundle['contract_id'],'check':runtime,'request_sha256':sha256(request),'runtime_helper':helper,'elapsed_seconds':time.monotonic()-started,**row})
                write_json(receipt_path,rows)
        for runtime in ('apptainer','singularity'):
            checks=[r for r in rows if r['tool']==key and r['check']==runtime];bundle['validation'][runtime]='passed' if checks and all(r['status']=='passed' for r in checks) else 'failed'
        checks=[r for r in rows if r['tool']==key and r['check']=='independent_reference'];bundle['validation']['scientific_fidelity']='passed' if checks and all(r['status']=='passed' for r in checks) else 'failed'
        bundle['validation']['fidelity_scope']='Direct original Scanpy QC/normalization on two real PBMC subsets; not biological paper reproduction'
        bundle['validation']['additional_evidence']=str(receipt_path);write_json(bundle_path,bundle)
    print(json.dumps({'trial':str(folder),'checks':len(rows),'passed':sum(r['status']=='passed' for r in rows),'failed':sum(r['status']=='failed' for r in rows)}))
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('trial');p.add_argument('--staging',help='Optional local fast storage for a checksum-verified identical SIF copy');p.add_argument('--attempt',default='verification');args=p.parse_args();verify(args.trial,args.staging,args.attempt)
