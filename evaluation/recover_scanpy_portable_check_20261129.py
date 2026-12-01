"""Recheck the completed launcher output with its delivered custom interface active."""
from pathlib import Path
from datetime import datetime, timezone
import os, sys, shutil

ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc9'
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack.common import read_json,write_json,sha256,require
from biopack.interfaces.registry import interface_scope,compile_definition
from biopack.validation import validate_inputs,validate_output
from evaluation.gpb_capability_scanpy_compare_v2 import compare


def main():
    base=ROOT/'artifacts/gpb-capability-execution-20261129'
    old=base/'scanpy-portable-launcher-01'
    out=base/'scanpy-portable-check-recovery-01';out.mkdir(exist_ok=False)
    prior=read_json(old/'report.json')
    require(prior['status']=='failed' and prior['returncode']==0 and prior['error'].startswith('Unknown contract:'),'E_EVIDENCE','Unexpected prior outcome')
    bundle=Path(prior['bundle']);request=bundle.parent/'examples/0/request.json'
    target=old/'result';result=read_json(target/'result.json')
    require(result['status']=='passed','E_EXECUTION','Original analysis did not pass')
    require(sha256(bundle)==prior['bundle_sha256'] and sha256(request)==prior['request_sha256'],'E_FROZEN','Delivery or request changed')
    spec=read_json(bundle.parent/'interface.json')
    require(compile_definition(spec['interface_definition'])==spec,'E_FROZEN','Interface compiler or definition changed')
    record=dict(status='running',new_analyses=0,new_original_calls=0,
        prior_failed_report_sha256=sha256(old/'report.json'),
        result_sha256=sha256(target/'result.json'),interface_sha256=sha256(bundle.parent/'interface.json'),
        comparator_sha256=sha256(ROOT/'evaluation/gpb_capability_scanpy_compare_v2.py'),
        intervention='Evaluator omitted activation of the custom interface delivered in the bundle. New read-only check loads that exact definition; no change to launcher, output, original reference or numerical tolerances.',
        started_utc=datetime.now(timezone.utc).isoformat())
    write_json(out/'report.json',record)
    try:
        with interface_scope({'version':'1.0.0','mode':'custom','contracts':[spec['interface_definition']]}):
            req=read_json(request);_,data=validate_inputs(req,request.parent)
            validate_output(req,data,result['outputs']['core'],target)
            comparison=compare(target,base/'scanpy-attempt-05/original-0',request)
        require(comparison['status']=='passed','E_FIDELITY','Independent original comparison failed')
        write_json(out/'comparison.json',comparison)
        require(sha256(target/'result.json')==record['result_sha256'],'E_FROZEN','Retained result changed')
        record.update(status='passed_development_evaluator_recovery',comparison=comparison,
            actual_launcher_seconds=prior['elapsed_seconds'],original_failed_report_preserved=True)
        shutil.copyfile(bundle,bundle.parent/'evidence/pre-standalone-bundle.json')
        shutil.copyfile(old/'report.json',bundle.parent/'evidence/standalone-original-failed-check.json')
        # Keep the detailed user instructions before regenerating the generic README.
        shutil.copyfile(bundle.parent/'README.md',bundle.parent/'WORKFLOW.md')
        b=read_json(bundle);b['validation']['standalone_launcher']='passed'
        b['standalone_evidence']=dict(report=str(out/'report.json'),comparison=str(out/'comparison.json'),
            comparison_sha256=sha256(out/'comparison.json'),prior_failed_report=str(old/'report.json'),
            evaluator_recovery=True,new_analyses=0)
        write_json(bundle,b)
        from biopack.packaging.delivery import prepare_delivery
        prepare_delivery(bundle)
        record['final_bundle_sha256']=sha256(bundle)
    except Exception as exc:
        record.update(status='failed',code=getattr(exc,'code','E_POSTCHECK'),error=str(exc))
        raise
    finally:
        record['ended_utc']=datetime.now(timezone.utc).isoformat();write_json(out/'report.json',record)
    shutil.copyfile(out/'report.json',bundle.parent/'evidence/standalone-recovery-report.json')
    shutil.copyfile(out/'comparison.json',bundle.parent/'evidence/standalone-comparison.json')
    write_json(bundle.parent/'checksums.json',{p.relative_to(bundle.parent).as_posix():sha256(p)
        for p in bundle.parent.rglob('*') if p.is_file() and p.name!='checksums.json'})
    print(record['status'])


if __name__=='__main__':main()
