"""Record a host-launcher repair separately from immutable image validation."""
import argparse
from pathlib import Path
from biopack import process
from biopack.common import read_json,write_json,sha256
from biopack.packaging.delivery import prepare_delivery


def main():
    p=argparse.ArgumentParser();p.add_argument('--job',required=True);p.add_argument('--output',required=True)
    p.add_argument('--runtime',action='append',choices=['docker','singularity'])
    args=p.parse_args();job=Path(args.job).resolve();out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    state=read_json(job/'state.json');bundles=[];changes=[]
    for cap in state['capabilities'].values():
        if not cap.get('bundle'):continue
        bundle=job/cap['bundle'];runner=bundle.parent/'run.py';before=sha256(runner)
        prepare_delivery(bundle)
        changes.append({'bundle_sha256':sha256(bundle),'old_launcher_sha256':before,'launcher_sha256':sha256(runner),
                        'reason':'Keep sufficient DrvFS permissions; use the non-root Linux caller UID for Docker temporary-file ownership'})
        bundles.append((bundle,Path(cap['attempts'][-1]['tests'][0]['request'])))
    bundle,request=bundles[0];checks=[]
    with process.runtime_session():
        for runtime in args.runtime or ('docker','singularity'):
            target=out/runtime
            cmd=['python3',str(bundle.parent/'run.py'),'--request',str(request),'--output',str(target),'--runtime',runtime]
            if process.wsl_distribution():cmd=['wsl.exe','--distribution',process.wsl_distribution(),'--user','biopack','--exec',*[process.linux_path(a) for a in cmd]]
            with (out/(runtime+'.log')).open('wb') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=300)
            passed=r.returncode==0 and (target/'result.json').is_file() and read_json(target/'result.json')['status']=='passed'
            checks.append({'runtime':runtime,'status':'passed' if passed else 'failed','request_sha256':sha256(request),'output':str(target)})
    result={'status':'passed' if all(r['status']=='passed' for r in checks) else 'failed','checks':checks,'host_launcher_changes':changes,
            'scope':'Real standalone Python-standard-library runner; image/adapters/requests unchanged; previous failed tests preserved'}
    write_json(out/'verification.json',result);print(result['status']);return int(result['status']!='passed')


if __name__=='__main__':raise SystemExit(main())
