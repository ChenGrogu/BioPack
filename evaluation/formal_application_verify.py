"""Actual full-capture native SIF runs and direct historical Scanpy comparisons."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.packaging.controller import run_bundle
from biopack.study import verify_files
from evaluation import native_container

HELPER='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1'


def recovery_keys(report, protocol_hash, state_hash, expected_version):
    require(report['protocol_sha256']==protocol_hash and report['packaging_state_sha256']==state_hash,
            'E_RECOVERY','Cannot reuse a different frozen application or packaging state')
    require(report['expected_scanpy']==expected_version,'E_RECOVERY','Application version mismatch')
    require(report['status']!='running','E_RECOVERY','Previous verification is still running')
    keys=set()
    for row in report['runs']:
        require(sha256(row['request'])==row['request_sha256'],'E_CHECKSUM','Recovery request changed')
        if row['status']!='passed': keys.add((row['contract_id'],row['request_sha256'],row['runtime']))
    require(keys,'E_RECOVERY','No failed or unexecuted rows to recover')
    return keys


def main(case,attempt=1,retry_report=None):
    study=Path('D:/BioPack/formal-study-20261125');selection=study/'application-full-selection-01'
    protocol=read_json(selection/'protocol.json');verify_files(protocol['files'])
    job=study/f'application-full-{case}-01';state=read_json(job/'state.json')
    require(state['status']!='running','E_UPSTREAM','Application packaging is still running')
    out=study/f'application-full-{case}-verification-{attempt:02d}';out.mkdir(exist_ok=False)
    expected=next(c for c in protocol['cases'] if c['id']==case)['scanpy_version']
    retry_keys=None
    if retry_report:
        retry_keys=recovery_keys(read_json(retry_report),sha256(selection/'protocol.json'),sha256(job/'state.json'),expected)
    os.environ['BIOPACK_JOB_ROOT']=str(study/'runtime-jobs')
    rows=[];record=dict(status='running',planned_method_input_pairs=4,planned_runtime_comparisons=8,runs=rows,
        protocol_sha256=sha256(selection/'protocol.json'),packaging_state_sha256=sha256(job/'state.json'),
        driver_sha256=sha256(__file__),native_transport_sha256=sha256(native_container.__file__),
        reference_source_sha256=sha256(selection/'reference/scanpy_original.py'),expected_scanpy=expected,
        staging_root=os.environ['BIOPACK_JOB_ROOT'],
        formal_heldout=False,whole_paper_reproduction=False,
        limitations=['Selected paper methods on new complete PBMC captures, not original paper cohorts.',
            'Each runtime is compared by a direct original call; repeats on identical data are technical comparisons, not extra biological samples.',
            'Native SingularityCE4.6.0 uses an offline non-root Linux helper; direct host/HPC not run.'])
    if retry_keys is not None:
        record.update(planned_runtime_comparisons=len(retry_keys),retry_report=str(Path(retry_report).resolve()),
                      retry_report_sha256=sha256(retry_report),recovery_only=True,
                      recovery_reason='Host input staging exhausted C drive; new staging on D; no scientific or tolerance change')
    write_json(out/'report.json',record)
    import yaml
    manifest=yaml.safe_load((selection/(case+'-sources.yaml')).read_text(encoding='utf8'))
    images=set(); versions={};record['installed_versions']=versions
    with process.runtime_session():
        for cid,requests in manifest['validation_requests'].items():
            candidates=[]
            for cap in state['capabilities'].values():
                if cap.get('bundle'):
                    path=job/cap['bundle'];bundle=read_json(path)
                    if bundle['contract_id']==cid:candidates.append((path,bundle))
            for i,req in enumerate(requests):
                for runtime in ('docker','singularity'):
                    if retry_keys is not None and (cid,sha256(req),runtime) not in retry_keys: continue
                    row=dict(contract_id=cid,request=req,request_sha256=sha256(req),runtime=runtime,status='not_run')
                    rows.append(row);start=time.monotonic()
                    try:
                        require(len(candidates)==1,'E_DELIVERY','Exactly one delivered workflow expected for this interface')
                        path,bundle=candidates[0];images.add(bundle['image_id'])
                        if bundle['image_id'] not in versions:
                            code="import json,importlib.metadata as m; print(json.dumps({n:m.version(n) for n in ['scanpy','numpy','pandas','anndata','scipy']}))"
                            probe=process.run(['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
                                '--entrypoint','/opt/biopack-env/bin/python',bundle['image_id'],'-I','-c',code],capture_output=True,timeout=60)
                            require(probe.returncode==0,'E_VERSION_PROBE','Cannot query installed original versions')
                            versions[bundle['image_id']]=json.loads(probe.stdout)
                        version=versions[bundle['image_id']]
                        require(version['scanpy']==expected,'E_VERSION','Wrong paper method version')
                        if case=='wet_dry':
                            require(version['numpy']=='1.26.3' and version['pandas']=='2.2.0','E_VERSION','Explicit paper dependency versions differ')
                        dest=out/cid.split('/')[0]/f'{runtime}-{i}'
                        result=run_bundle(path,req,dest,runtime,runtime_helper=HELPER if runtime=='singularity' else None)
                        row.update(output=str(dest),image_id=bundle['image_id'],bundle_sha256=sha256(path))
                        require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                        native=out/cid.split('/')[0]/f'original-{runtime}-{i}';native.mkdir(parents=True)
                        cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
                            '--cpus','2','--memory','4096m','--tmpfs','/tmp:rw,size=256m','-e','HOME=/tmp','-e','NUMBA_CACHE_DIR=/tmp/numba',
                            '-e','OMP_NUM_THREADS=2','-e','OPENBLAS_NUM_THREADS=2']
                        for source,target,ro in [(selection/'data','/data',True),(selection/'reference','/reference',True),(dest,'/actual',True),(native,'/native',False)]:
                            cmd+=['--mount',f'type=bind,source={source},target={target}'+(',readonly' if ro else '')]
                        cmd+=['--entrypoint','/opt/biopack-env/bin/python',bundle['image_id'],'-I','/reference/scanpy_original.py',
                            '--request','/data/'+Path(req).name,'--result','/actual','--output','/native/comparison.json']
                        with (native/'runtime.log').open('w',encoding='utf8') as log:
                            run=native_container.run(cmd,log,1800,row)
                        require(run.returncode==0,'E_REFERENCE','Direct historical Scanpy call/comparison failed')
                        comp=read_json(native/'comparison.json');require(comp['status']=='passed' and comp['scanpy_version']==expected,'E_VERSION','Native method version/result differs')
                        row.update(status='passed',comparison=comp,comparison_sha256=sha256(native/'comparison.json'))
                    except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
                    row['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record);print(cid,i,runtime,row['status'],flush=True)
    record.update(status='passed' if len(rows)==record['planned_runtime_comparisons'] and all(r['status']=='passed' for r in rows) else 'incomplete',
        distinct_image_ids=sorted(images),same_method_workflows_share_one_image=len(images)==1)
    verify_files(protocol['files']);write_json(out/'report.json',record)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('case',choices=['analysis','wet_dry']);p.add_argument('--attempt',type=int,default=1)
    p.add_argument('--retry-report',type=Path);a=p.parse_args();main(a.case,a.attempt,a.retry_report)
