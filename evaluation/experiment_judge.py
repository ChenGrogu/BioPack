"""Independent, frozen post-delivery judge. Never supplies reference feedback."""
import argparse
import importlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from biopack.validation import validate_inputs,validate_output


def native_bulk(output,reference,columns):
    output=Path(output);r=read_json(output/'result.json')
    a=pd.read_csv(output/r['outputs']['core']['path'],sep='\t',dtype={'feature_id':str}).set_index('feature_id')
    b=pd.read_csv(Path(reference)/'reference.tsv',sep='\t',index_col=0);b.index=b.index.astype(str)
    np.testing.assert_array_equal(a.index,b.index)
    for public,native in columns.items():np.testing.assert_allclose(a[public],b[native],rtol=1e-6,atol=1e-8,equal_nan=True)
    np.testing.assert_array_equal(a.test_status,np.where(b[columns['padj']].notna(),'tested','filtered_or_unestimable'))
    return dict(status='passed',rtol=1e-6,atol=1e-8,ordered_features='exact')


def judge(lock_path,case_id,attempt,output):
    lock_path=Path(lock_path);attempt=Path(attempt);output=Path(output);require(not output.exists(),'E_OUTPUT_EXISTS','Do not replace prior judging')
    lock=read_json(lock_path);verify_files(lock['files']);case=next(c for c in lock['cases'] if c['id']==case_id)
    state=read_json(attempt/'state.json');require(state['lock_sha256']==sha256(lock_path),'E_FROZEN','Attempt belongs to another lock')
    report=dict(case=case_id,arm=state['arm'],attempt=str(attempt),attempt_state_sha256=sha256(attempt/'state.json'),lock_sha256=sha256(lock_path),
        status='failed',planned=4,runs=[dict(runtime=runtime,request=request,request_sha256=sha256(request),status='not_run',output=None)
            for runtime in ('docker','singularity-helper') for request in case['requests']],software_versions=[],fidelity='not_run',budget_compliant=None,human_interventions=state['human_interventions'])
    try:
        supervisor=read_json(attempt.parent/(attempt.name+'.supervisor.json'))
        require(supervisor['status']!='timed_out','E_EXPERIMENT_BUDGET','Whole attempt wall budget exhausted')
        require(supervisor['status']=='worker_finished','E_EXPERIMENT_CANCELLED','Supervisor did not finish the worker')
        require(supervisor['returncode']==0,'E_EXPERIMENT_WORKER',f"Worker exited {supervisor['returncode']}; this is not evidence of exceeding a budget")
        obs=state['model_observed'];limits=lock['budgets']
        require(not obs['usage_missing_calls'],'E_MODEL_USAGE_UNKNOWN','Some model-call usage is uncollected')
        report['budget_compliant']=bool(obs['calls']<=limits['max_calls'] and obs['input_tokens']<=limits['max_total_input_tokens'] and obs['output_tokens']<=limits['max_total_output_tokens'] and state['elapsed_seconds']<=limits['max_wall_seconds'])
        require(report['budget_compliant'],'E_EXPERIMENT_BUDGET','Observed budget limit exceeded')
        require(state['status']=='delivered_pending_external_judge','E_DELIVERY','No completed Docker/SIF delivery')
        for check in case['version_checks']:
            cmd=['docker','run','--rm','--network','none','--read-only','--tmpfs','/tmp:rw,size=64m','-e','HOME=/tmp','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint',check['argv'][0],state['image_id'],*check['argv'][1:]]
            p=process.run(cmd,capture_output=True,text=True,timeout=60);actual=p.stdout.strip()
            item=dict(expected=check['expected'],actual=actual,argv=check['argv'],returncode=p.returncode,stderr=p.stderr,status='passed' if p.returncode==0 and actual==check['expected'] else 'failed');report['software_versions'].append(item)
        require(all(x['returncode']==0 for x in report['software_versions']),'E_VERSION_PROBE','Original version query failed to execute; inspect stderr')
        require(all(x['status']=='passed' for x in report['software_versions']),'E_VERSION','Original software version mismatch')
        winner=state['attempts'][state['winning_attempt']]
        for runtime,tests in [('docker',winner['tests']),('singularity-helper',state['sif_tests'])]:
            require(len(tests)==2,'E_PROTOCOL','Two full real inputs required per runtime')
            for i,t in enumerate(tests):
                row=next(r for r in report['runs'] if r['runtime']==runtime and r['request']==case['requests'][i]);row.update(output=t['output'],status='failed')
                try:
                    require(t['request_sha256']==row['request_sha256'],'E_FROZEN','Request changed')
                    req=read_json(row['request']);_,loaded=validate_inputs(req,Path(row['request']).parent);res=read_json(Path(t['output'])/'result.json')
                    require(res['status']=='passed','E_EXECUTION','Container did not complete')
                    validate_output(req,loaded,res['outputs']['core'],Path(t['output']));del loaded
                    ref=case['references'][i]
                    if case['comparator']['kind']=='native_bulk':row['comparison']=native_bulk(t['output'],ref['path'],case['comparator']['columns'])
                    else:
                        module,name=case['comparator']['entrypoint'].split(':');row['comparison']=getattr(importlib.import_module(module),name)(t['output'],ref['path'])
                    row.update(status='passed',reference_files=ref['files'])
                except Exception as exc:row.update(code=getattr(exc,'code','E_JUDGE'),error=str(exc))
        report['fidelity']='passed' if len(report['runs'])==4 and all(x['status']=='passed' for x in report['runs']) else 'failed'
        report['status']='passed' if report['fidelity']=='passed' and not state['human_interventions'] else 'failed'
    except Exception as exc:report.update(code=getattr(exc,'code','E_JUDGE'),error=str(exc))
    verify_files(lock['files']);write_json(output,report);return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--lock',required=True);p.add_argument('--case',required=True);p.add_argument('--attempt',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    r=judge(a.lock,a.case,a.attempt,a.output);print(json.dumps({k:v for k,v in r.items() if k!='runs'},indent=2),flush=True)
