"""New development evaluation after a comparator exception; original receipts stay frozen."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,json,os,sys,time,uuid
ROOT=Path(__file__).resolve().parents[1]
CONTROLLER=ROOT/'.development/gpb-0.8.4rc6'
sys.path.insert(0,str(CONTROLLER));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CONTROLLER)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from evaluation.gpb_capability_scanpy_compare_v2 import compare


def main(out):
    out=Path(out).resolve();out.mkdir(exist_ok=False)
    prior=ROOT/'artifacts/gpb-capability-execution-20261129/scanpy-attempt-05'
    selected=ROOT/'artifacts/gpb-capability-execution-20261129/scanpy-selection-05'
    lock=read_json(selected/'lock.json');verify_files(lock['files'])
    before=read_json(prior/'report.json');require(before['code']=='E_EXPERIMENT' and 'sparse array' in before['error'],'E_RECOVERY','Unexpected predecessor')
    bp=next((prior/'package/methods').glob('*/bundle.json'));bundle=read_json(bp);method=bp.parent
    state=read_json(prior/'package/state.json');attempt=next(x for x in reversed(state['capabilities'][bundle['tool']['tool_id']]['attempts']) if x.get('status')=='passed')
    paths=[Path(__file__),ROOT/'evaluation/gpb_capability_scanpy_compare_v2.py',ROOT/'evaluation/tests/test_scanpy_sparse_compare_v2.py',ROOT/'evaluation/gpb_capability_scanpy_reference.py',prior/'report.json',bp,selected/'lock.json']
    for i in (0,1):paths += list((prior/'package'/attempt['tests'][i]['output']).rglob('*'))
    paths += list((prior/'original-0').rglob('*'))
    frozen={str(p):sha256(p) for p in paths if p.is_file()}
    write_json(out/'lock.json',dict(status='frozen_before_corrected_comparison',files=frozen,
        parent_attempt=str(prior),parent_lock_sha256=sha256(selected/'lock.json'),
        intervention='Evaluator bug fix: zero sparse difference returns before constructing tolerance. Existing rtol=1e-5 and atol=1e-6 unchanged; no original reference, input, adapter or scientific calculation changes.',
        first_original_call='Reused completed original-0 from attempt05; second reference and both SIF analyses are new',
        automatic_packaging_claim=False))
    require(not process.check_output(['docker','ps','-q'],text=True,timeout=30).strip(),'E_ACTIVE_JOB','Analysis runtime busy')
    os.environ['BIOPACK_JOB_ROOT']=str(out/'runtime-jobs');tag='scanpy-evaluator-recovery-'+uuid.uuid4().hex;os.environ['BIOPACK_CONSOLE_JOB_ID']=tag
    report=dict(status='running',family='Scanpy',version='1.11.2',parent_attempt=str(prior),bundle=str(bp),
        started_utc=datetime.now(timezone.utc).isoformat(),runs=[],manual_interventions=[read_json(out/'lock.json')['intervention']],
        source_to_delivery_seconds=None,timing_note='Development evaluator recovery; do not report this as a new source submission or automatic packaging success')
    start=time.monotonic();save=lambda:write_json(out/'report.json',report);save()
    try:
        from biopack.execution import run
        from biopack.interfaces.registry import interface_scope
        helper=read_json(ROOT/'artifacts/gpb-prospective-20261129/selection-01/manifest.json')['singularity_helper']
        with interface_scope(read_json(selected/'interfaces.json')):
            for i,request in enumerate(lock['requests']):
                ref=prior/'original-0' if i==0 else out/'original-1'
                if i==0:report['runs'].append(dict(stage='original_method',dataset=i,status='reused_previous_completed_call',evidence=str(prior/'original-0.log')))
                else:
                    ref.mkdir();argv=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','4','--memory','16g','--memory-swap','16g','--tmpfs','/tmp:rw,size=4096m','--label','biopack.console.job='+tag,
                        '--mount',f'type=bind,source={Path(request).parent},target=/inputs,readonly',
                        '--mount',f'type=bind,source={ROOT / "evaluation/gpb_capability_scanpy_reference.py"},target=/reference.py,readonly',
                        '--mount',f'type=bind,source={ref},target=/outputs','-e','HOME=/tmp','-e','NUMBA_CACHE_DIR=/tmp/numba','-e','MPLCONFIGDIR=/tmp/matplotlib','--entrypoint','python',bundle['image_id'],'/reference.py','--request','/inputs/request.json','--output','/outputs']
                    tick=time.monotonic()
                    with (out/'original-1.log').open('wb') as f:r=process.run(argv,stdout=f,stderr=process.STDOUT,timeout=1800)
                    report['runs'].append(dict(stage='original_method',dataset=i,returncode=r.returncode,elapsed_seconds=time.monotonic()-tick));save()
                    require(r.returncode==0,'E_REFERENCE','Independent original call failed')
                docker=prior/'package'/attempt['tests'][i]['output']
                comparison=compare(docker,ref,request);write_json(out/f'docker-{i}.comparison.json',comparison)
                report['runs'].append(dict(stage='docker_fidelity',dataset=i,**comparison));save()
                target=out/f'singularity-{i}';tick=time.monotonic()
                result=run(bundle['tool']['tool_id'],request,target,'singularity',image=str(method/'image.sif'),tool_record=bundle['tool'],asset_root=method/'assets',runtime_helper=helper)
                report['runs'].append(dict(stage='singularity_helper',dataset=i,status=result['status'],elapsed_seconds=time.monotonic()-tick,output=str(target)));save()
                require(result['status']=='passed','E_ANALYSIS','Native SIF analysis failed')
                comparison=compare(target,ref,request);write_json(out/f'singularity-{i}.comparison.json',comparison)
                report['runs'].append(dict(stage='singularity_fidelity',dataset=i,**comparison));save()
        verify_files(frozen);verify_files(lock['files']);report['status']='passed_complete_workflow_development_recovery'
    except Exception as exc:
        report.update(status='failed',code=getattr(exc,'code','E_EXPERIMENT'),error=str(exc))
        import traceback;(out/'exception.txt').write_text(traceback.format_exc())
    finally:
        ids=process.check_output(['docker','ps','-q','--filter','label=biopack.console.job='+tag],text=True,timeout=30).split()
        for item in ids:process.run(['docker','rm','--force',item],capture_output=True,timeout=30)
        report.update(ended_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds=time.monotonic()-start,owned_containers_cleaned=ids);save()
    print(report['status'],report.get('error',''))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);main(p.parse_args().output)
