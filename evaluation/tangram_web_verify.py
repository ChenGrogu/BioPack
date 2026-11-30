"""Additional independent checks after a real browser packaging job finishes."""
import argparse
import json
import subprocess
from pathlib import Path
import numpy as np
import anndata as ad
from biopack.common import read_json,write_json,sha256
from biopack.packaging.controller import run_bundle

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--job',required=True)
    parser.add_argument('--output',required=True);parser.add_argument('--skip-sif',action='store_true')
    args=parser.parse_args();root=Path(__file__).resolve().parents[1]
    job=root/'artifacts/web-console/jobs'/args.job/'output'
    state=read_json(job/'state.json');assert state['status']=='passed',state
    out=Path(args.output).resolve();out.mkdir(exist_ok=False)
    sources=read_json(job/'sources/sources.json')['sources']
    report={'job_id':args.job,'data_kind':'synthetic','original_fidelity':[],'runtimes':[],
            'bare_metal_hpc':'not_run','biological_accuracy':'not_run','cost':None}
    for cap_id,item in state['capabilities'].items():
        bundle_path=job/item['bundle'];bundle=read_json(bundle_path)
        assert bundle['contract_id']=='spatial_mapping/cell_to_location@1.0.0'
        successful=[a for a in item['attempts'] if a.get('status')=='passed'][-1]
        source=next(s for s in sources if s['kind']=='repository' and s['source_id'] in bundle['tool']['source']['source_ids'])
        script=root/'evaluation/tangram_original_reference.py'
        expected=read_json(root/'artifacts/tangram-web-e2e/reference-freeze.json')
        assert sha256(script)==expected['sha256'],'Reference script changed after freeze'
        arrays=[]
        for i,test in enumerate(successful['tests']):
            request=Path(test['request']);result=read_json(job/test['output']/'result.json')
            core=job/test['output']/result['outputs']['core']['path']
            arrays.append(ad.read_h5ad(core).X)
            ref=out/f'reference-{i}';ref.mkdir();ref.chmod(0o777)
            cmd=['docker','run','--rm','--read-only','--network','none','--user','65532:65532','--cap-drop','ALL',
                 '--security-opt','no-new-privileges','--cpus','1','--memory','2048m',
                 '--tmpfs','/work:rw,exec,size=256m,mode=1777','--workdir','/work',
                 '-e','HOME=/work','-e','TMPDIR=/work','-e','NUMBA_CACHE_DIR=/work/numba',
                 '-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1','--entrypoint','python']
            for host,target in [(script.parent,'/evaluation'),(source['source_dir'],'/source'),(request.parent,'/inputs'),(core.parent,'/candidate')]:
                cmd+=['--mount',f'type=bind,source={Path(host).resolve()},target={target},readonly']
            cmd+=['--mount',f'type=bind,source={ref},target=/reference',bundle['image_id'],
                  '/evaluation/tangram_original_reference.py','--request','/inputs/'+request.name,
                  '--source','/source','--output','/reference','--candidate','/candidate/'+core.name]
            with (out/f'reference-{i}.log').open('w',encoding='utf-8') as log:
                result=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=240)
            rec=read_json(ref/'comparison.json') if (ref/'comparison.json').exists() else {'status':'failed','reason':'Reference did not complete; see log'}
            rec.update(returncode=result.returncode,log=f'reference-{i}.log');report['original_fidelity'].append(rec)
            write_json(out/'acceptance.json',report)
            if not args.skip_sif:
                for runtime,helper in [('apptainer','biopack/sif-builder:1.5.5'),('singularity','biopack/singularity-helper:4.6.0')]:
                    target=out/f'{runtime}-{i}'
                    try:
                        actual=run_bundle(bundle_path,request,target,runtime,helper)
                        rec={'runtime':runtime,'status':actual['status'],'request_sha256':sha256(request),'errors':actual.get('errors',[])}
                        if actual['status']=='passed':
                            matrix=ad.read_h5ad(target/actual['outputs']['core']['path']).X
                            rec['numeric_comparison']=bool(np.allclose(arrays[-1],matrix,atol=1e-5,rtol=1e-4))
                    except Exception as exc:rec={'runtime':runtime,'status':'failed','error':str(exc),'code':getattr(exc,'code','E_VERIFICATION')}
                    report['runtimes'].append(rec);write_json(out/'acceptance.json',report)
        report['different_inputs_produce_distinct_results']=len(arrays)==2 and (arrays[0].shape!=arrays[1].shape or not np.array_equal(arrays[0],arrays[1]))
    references=report['original_fidelity'];runtime_checks=report['runtimes']
    valid_references=len(references)==2 and all(x['status']=='passed' and x['returncode']==0 for x in references)
    valid_runtimes=args.skip_sif or (len(runtime_checks)==4 and all(x['status']=='passed' and x.get('numeric_comparison') is True for x in runtime_checks))
    report['status']='passed' if valid_references and valid_runtimes and report.get('different_inputs_produce_distinct_results') else 'failed'
    write_json(out/'acceptance.json',report);print(json.dumps(report,indent=2))

if __name__=='__main__':main()
