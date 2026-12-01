"""Real offline image inventory and version matching, without scientific fits.

Uses an experiment-local registry. Does not measure build savings or claim
that a newly selected capability is scientifically validated.
"""
import copy
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.packaging import environments as env

def main():
    out=ROOT/'artifacts/gpb-implementation-20261129/reuse-gate-01';out.mkdir(exist_ok=False)
    os.environ['BIOPACK_ENVIRONMENT_REGISTRY']=str(out/'private-environments.sqlite3')
    os.environ['BIOPACK_BUNDLE_REGISTRY']=str(out/'empty-bundles.json')
    source_path=Path('D:/BioPack/formal-study-20261125/source-build-refresh-03/limma/resolved/sources.json')
    source=read_json(source_path)
    measured_path=Path('D:/BioPack/formal-study-20261125/heldout-environment-inventory-01/report.json')
    previous=next(x for x in read_json(measured_path)['runs'] if x['family']=='limma_voom')
    require(previous['status']=='passed','E_EVIDENCE','Previous measured base missing')
    target=dict(os='linux',architecture='amd64',device='cpu',python_environment='inherited')
    cap=dict(capability_id='existing_limma_workflow_environment_check',source_ids=[s['source_id'] for s in source['sources'] if s.get('source_dir')],
        entrypoint='limma::voom',contract_id='differential_expression/bulk_design_counts@1.0.0',
        environment=dict(python='3.11',pip=[],r_packages=['limma==3.62.2'],apt=[],requires_gpu=False),required_assets=[])
    generated=dict(pip_requirements=[],apt_packages=[],install_commands=[])
    cases=[('same_version',['limma==3.62.2'],'reuse_environment'),
           ('different_version',['limma==3.62.1'],'not_reused'),
           ('missing_package',['scClassify==1.5.1'],'not_reused')]
    plan=dict(created_utc=datetime.now(timezone.utc).isoformat(),image_id=previous['image_id'],cases=cases,
        source_receipt=str(source_path),source_receipt_sha256=sha256(source_path),
        original_inventory_receipt=str(measured_path),original_inventory_sha256=sha256(measured_path),
        target=target,expected_versions_defined_before_live_probe=True,scientific_fits=0,
        scope='Real installed metadata, live re-probe, and dependency selection; not analysis or a build-time benchmark')
    write_json(out/'plan.json',plan)
    record=dict(status='running',plan_sha256=sha256(out/'plan.json'),cases=[],operator_registry_modified=False,
        software_version_invented=False,scientific_fits=0,conflict_environment_build='not_run',build_time_savings='not_measured')
    save=lambda:write_json(out/'report.json',record)
    save()
    try:
        inv=env.probe(previous['image_id']);write_json(out/'live-inventory.json',inv)
        require(inv['r_packages'].get('limma')=='3.62.2','E_VERSION','Actual limma differs from frozen expectation')
        env.register_inventory(dict(image_id=previous['image_id'],target=target,inventory=inv,bindings=[]))
        record['inventory_sha256']=sha256(out/'live-inventory.json')
        for name,pins,expected in cases:
            c=copy.deepcopy(cap);c['environment']['r_packages']=pins
            result=env.select_base(c,generated,target,source,out/(name+'.json'))
            record['cases'].append(dict(case=name,expected=expected,observed=result['status'],
                passed=result['status']==expected,receipt_sha256=sha256(out/(name+'.json'))));save()
        record['status']='passed_measured_reuse_gate' if all(c['passed'] for c in record['cases']) else 'failed_gate'
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code',None),error=str(exc))
    record['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(record['status'],flush=True)

if __name__=='__main__':main()
