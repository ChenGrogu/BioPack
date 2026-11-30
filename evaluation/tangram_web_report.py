"""Consolidate measured records without overwriting historical job states."""
import copy
import json
import shutil
import zipfile
from pathlib import Path
from biopack.common import read_json, write_json, sha256


def main():
    root=Path(__file__).resolve().parents[1]
    out=root/'artifacts/tangram-web-e2e'
    job_id='f9a9d24bb979460082f1915277f82e1b'
    old_id='039896d457fb427d945ee5966e089658'
    job=root/'artifacts/web-console/jobs'/job_id/'output'
    state=read_json(job/'state.json')
    method=job/'methods/tangram_cell_to_location'
    bundle=read_json(method/'bundle.json')
    independent=read_json(out/'independent-verification/acceptance.json')
    original=read_json(out/'installed-original.json')
    refs=independent['original_fidelity'];native=independent['runtimes']
    assert state['status']=='passed'
    assert len(refs)==2 and all(r['status']=='passed' and r['returncode']==0 for r in refs)
    assert len(native)==4 and all(r['status']=='passed' and r['numeric_comparison'] is True for r in native)
    assert independent['different_inputs_produce_distinct_results'] is True
    assert original['status']=='passed' and original['source_bytes_match'] is True
    assert sha256(root/'evaluation/tangram_original_reference.py')==read_json(out/'reference-freeze.json')['sha256']
    artifacts=copy.deepcopy(bundle['artifacts'])
    for item in artifacts.values():
        assert sha256(method/item['path'])==item['sha256']
        item['size_bytes']=(method/item['path']).stat().st_size
    requests=bundle['validation']['request_hashes']
    assert len(requests)==2 and len(set(requests))==2
    assert [r['request_sha256'] for r in refs]==requests
    for runtime in ('apptainer','singularity'):
        assert [r['request_sha256'] for r in native if r['runtime']==runtime]==requests
    assert read_json(out/'standalone-docker/result.json')['status']=='passed'
    rejected=json.loads((out/'standalone-invalid.log').read_text(encoding='utf-8-sig').strip())
    assert rejected['status']=='failed' and 'Input checksum mismatch' in rejected['error']
    calls=[]
    for identifier in (old_id,job_id):
        calls.extend(dict(c,job_id=identifier) for c in read_json(root/'artifacts/web-console/jobs'/identifier/'output/model/usage.json')['calls'])
    runtime_provenance={}
    for runtime in ('apptainer','singularity'):
        p=read_json(out/f'independent-verification/{runtime}-0/provenance.json')
        runtime_provenance[runtime]={k:p[k] for k in ('runtime_version','runtime_scope','runtime_helper_image_id','isolation_note')}
    report={
        'date':'2026-11-23','status':'passed','scope':'Web PDF-only packaging and synthetic core Tangram cell mapping after developer CPU dependency-policy repair',
        'source':bundle['tool']['source'],'contract_id':bundle['contract_id'],'contract_lifecycle':'draft',
        'job_id':job_id,'preserved_cancelled_job':old_id,'bundle':str(method/'bundle.json'),
        'image_id':bundle['image_id'],'image_tag':bundle['image_tag'],'artifacts_at_generation':artifacts,
        'installed_original':original,'request_hashes':requests,
        'docker':{'status':'passed','cases':2,'standalone_launcher':'passed','checksum_tamper':'rejected'},
        'independent_verification':independent,'runtime_environment':runtime_provenance,
        'model_calls':calls,'model_call_count':len(calls),'monetary_cost':None,
        'interventions':read_json(out/'interventions.json'),
        'regression':{'passed':171,'skipped':1,'elapsed_seconds':30.86,'log':'regression-cpu-sources.log'},
        'wheel':read_json(out/'wheel-validation.json'),
        'web_screenshot':{'path':'result.jpg','sha256':sha256(out/'result.jpg')},
        'not_run':['Real spatial data','Biological accuracy','Full paper reproduction','Bare-metal HPC','Independent publication holdout','Alternative-method substitution on this spatial contract'],
        'known_ui_gap':'Dynamic validation-inputs are not yet indexed by the mirror-library small-data button or generic bundle file list; local fixture ZIP and CLI provided.',
        'historical_state_policy':'Original generated bundle/state retained; later runtime/fidelity evidence stored separately.'
    }
    archive=out/'tangram-validation-inputs.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as target:
        for path in sorted((method/'validation-inputs').iterdir()):
            if path.is_file():target.write(path,'validation-inputs/'+path.name)
    report['fixture_archive']={'path':archive.name,'sha256':sha256(archive),'size_bytes':archive.stat().st_size,'data_kind':'synthetic'}
    write_json(out/'acceptance.json',report)
    evidence=method/'evidence';evidence.mkdir(exist_ok=True)
    for src,name in [(out/'acceptance.json','web-e2e-acceptance.json'),(out/'independent-verification/acceptance.json','independent-acceptance.json'),(out/'interventions.json','development-interventions.json')]:
        shutil.copyfile(src,evidence/name)
    acceptance=read_json(root/'acceptance.json')
    acceptance['tangram_pdf_web_test']={
        'status':'passed','scope':report['scope'],'contract_id':bundle['contract_id'],
        'job_id':job_id,'evidence':'artifacts/tangram-web-e2e/acceptance.json',
        'manual_intervention':True,'publication_holdout':False,'real_data':'not_run',
        'docker':'passed','apptainer_helper':'passed','singularity_helper':'passed','original_fidelity_synthetic':'passed'
    }
    acceptance['latest_regression']={**report['regression'],'log':'artifacts/tangram-web-e2e/regression-cpu-sources.log'}
    write_json(root/'acceptance.json',acceptance)
    print(json.dumps({'status':report['status'],'model_calls':len(calls),'evidence':str(out/'acceptance.json'),'fixture_archive_bytes':archive.stat().st_size}))


if __name__=='__main__':
    main()
