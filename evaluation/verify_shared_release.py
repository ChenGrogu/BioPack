"""Actual runtime and independent-reference checks for the shared Scanpy case.

The packaging job must already have passed. This is a development case, not a
publication holdout. Every original attempt remains in the job directory.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.packaging.controller import run_bundle


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--job',required=True);parser.add_argument('--data',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();job=Path(args.job).resolve();data=Path(args.data).resolve();output=Path(args.output).resolve();output.mkdir(parents=True,exist_ok=False)
    state=read_json(job/'state.json');require(state['status']=='passed','E_TEST','Packaging must pass first')
    ids={read_json(job/v['bundle'])['image_id'] for v in state['capabilities'].values() if v.get('bundle')}
    require(len(ids)==1,'E_TEST','Expected exactly one shared image for the selected uses')
    rows=[];image=next(iter(ids));reference_script=Path(__file__).with_name('reference_scanpy_release.py').resolve()
    with process.runtime_session():
        for key,cap in state['capabilities'].items():
            if not cap.get('bundle'):continue
            bundle_path=job/cap['bundle'];bundle=read_json(bundle_path);accepted=cap['attempts'][-1]['tests'];group=[]
            require(len(accepted)>=2,'E_TEST','Two distinct accepted requests required')
            require(len({r['request_sha256'] for r in accepted})>=2,'E_TEST','Requests must differ')
            for i,test in enumerate(accepted):
                req=Path(test['request']);where=output/key/f'singularity-{i}'
                try:result=run_bundle(bundle_path,req,where,'singularity')
                except Exception as exc:result={'status':'failed','errors':[{'code':getattr(exc,'code','E_TEST'),'message':str(exc)}]}
                group.append({'kind':'singularity','status':result['status'],'request_sha256':sha256(req),'output':str(where),'errors':result.get('errors',[])})
                refout=output/key/f'reference-{i}';refout.mkdir(parents=True);refout.chmod(0o777)
                cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
                     '--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','1','--memory','2048m',
                     '--tmpfs','/tmp:rw,size=1g','-e','HOME=/tmp','-e','NUMBA_CACHE_DIR=/tmp/numba',
                     '--mount',f'type=bind,source={reference_script},target=/verify.py,readonly',
                     '--mount',f'type=bind,source={data},target=/data,readonly',
                     '--mount',f'type=bind,source={Path(test["output"])},target=/accepted,readonly',
                     '--mount',f'type=bind,source={refout},target=/reference',
                     '--entrypoint','python',image,'/verify.py','--request','/data/'+req.name]
                with (refout/'reference.log').open('w') as log:
                    r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=180)
                group.append({'kind':'scientific_fidelity','status':'passed' if r.returncode==0 and (refout/'comparison.json').is_file() else 'failed',
                              'request_sha256':sha256(req),'reference_script_sha256':sha256(reference_script),'output':str(refout)})
            # Keep the original immutable bundle, attaching separately bound evidence.
            evidence=bundle_path.parent/'evidence';evidence.mkdir(exist_ok=True)
            write_json(evidence/'release-checks.json',{'image_id':image,'contract_id':bundle['contract_id'],'checks':group})
            supplement={'version':'1.0.0','bundle_sha256':sha256(bundle_path),'image_id':image,'contract_id':bundle['contract_id'],'checks':[]}
            for kind in ('singularity','scientific_fidelity'):
                chosen=[r for r in group if r['kind']==kind]
                supplement['checks'].append({'kind':kind,'status':'passed' if all(r['status']=='passed' for r in chosen) else 'failed',
                    'evidence':'evidence/release-checks.json','sha256':sha256(evidence/'release-checks.json'),
                    'scope':'Two real PBMC subsets; native SingularityCE in WSL' if kind=='singularity' else 'Independent direct Scanpy calls in the same fixed environment; any compatibility changes are documented in build logs. Not reconstruction of the paper environment.'})
            write_json(evidence/'library-validation.json',supplement)
            rows.extend({'capability_id':key,**r} for r in group)
            write_json(output/'verification.json',{'status':'running','image_id':image,'checks':rows})
        # Test the delivered standard-library launcher without controller imports.
        first=next(v for v in state['capabilities'].values() if v.get('bundle'));bundle_path=job/first['bundle'];req=Path(first['attempts'][-1]['tests'][0]['request'])
        for runtime in ('docker','singularity'):
            target=output/('standalone-'+runtime)
            command=['python3',str(bundle_path.parent/'run.py'),'--request',str(req),'--output',str(target),'--runtime',runtime]
            if process.wsl_distribution():command=['wsl.exe','--distribution',process.wsl_distribution(),'--user','biopack','--exec',*[process.linux_path(v) for v in command]]
            else:command[0]=sys.executable
            with (output/('standalone-'+runtime+'.log')).open('w') as log:r=process.run(command,stdout=log,stderr=process.STDOUT,timeout=240)
            rows.append({'kind':'standalone_launcher','runtime':runtime,'status':'passed' if r.returncode==0 and (target/'result.json').is_file() and read_json(target/'result.json')['status']=='passed' else 'failed','output':str(target)})
    record={'status':'passed' if all(r['status']=='passed' for r in rows) else 'failed','image_id':image,'checks':rows,
            'scope':'Engineering development case; human host fixes and explicit source-evidence restart recorded in packaging history'}
    write_json(output/'verification.json',record);print(json.dumps(record,indent=2));return int(record['status']!='passed')


if __name__=='__main__':raise SystemExit(main())
