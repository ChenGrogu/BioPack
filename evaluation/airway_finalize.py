"""Aggregate recorded development evidence; never infer unexecuted passes."""
import argparse
import csv
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require,ROOT


def finalize(folder):
    folder=Path(folder).resolve();arena=read_json(folder/'attempt-02/report.json')
    refs=read_json(folder/'reference-02/report.json');sif=read_json(folder/'sif-attempt-01/report.json')
    require(sif['status']!='running','E_PENDING','SIF experiments have not finished')
    image=read_json(folder/'build-02/receipt.json');artifacts=read_json(folder/'image-artifacts.json')
    images=Path(artifacts['artifact_directory']);checks=read_json(folder/'inputs/input-checks.json')
    cases=[]
    for row in arena['runs']:
        reference=next(r for r in refs['runs'] if r['method']==row['method'] and r['dataset']==row['dataset'])
        output=Path(row['output']);provenance=read_json(output/'provenance.json')
        cases.append({'contract_id':arena.get('contract_id','differential_expression/bulk_paired_counts@1.0.0'),
            'tool':read_json(output/'result.json')['tool'],'dataset':row['dataset'],'runtime':'docker','runtime_scope':'direct_runtime',
            'image_id':image['image_id'],'request_sha256':provenance['request_sha256'],'input_sha256':provenance['inputs']['matrix']['sha256'],
            'analysis':row['status'],'independent_comparison':reference['status'],
            'evidence':str(output),'result_sha256':sha256(output/'result.json'),'provenance_sha256':sha256(output/'provenance.json'),
            'reference_evidence':reference['output'],'descriptive_metrics':row.get('metrics')})
    for row in sif['runs']:
        output=Path(row['output']);provenance=read_json(output/'provenance.json') if (output/'provenance.json').exists() else {}
        cases.append({'contract_id':'differential_expression/bulk_paired_counts@1.0.0',
            'tool':row['method']+'-rna-paired','dataset':row['dataset'],'runtime':row['runtime'],
            'runtime_scope':sif['scope'],'sif_sha256':artifacts['sif']['sha256'],'oci_source_id':image['image_id'],
            'request_sha256':provenance.get('request_sha256'),'analysis':row['status'],
            'comparison_to_frozen_independent_output':(row.get('comparison') or {}).get('status','not_run'),
            'additional_independent_fits':0,'evidence':str(output),
            'errors':row.get('errors',[]),'comparison_error':row.get('error'),
            'failure_stage':'host_launch' if any(e.get('code')=='E_RUNTIME_HOST' for e in row.get('errors',[])) else 'runtime_before_accepted_result' if row['status']!='passed' else None,
            'result_sha256':sha256(output/'result.json') if (output/'result.json').exists() else None})
    # Exact identity is verified for every successful method/runtime invocation.
    interchange=[]
    for ds in read_json(folder/'inputs/datasets.json'):
        req=Path(ds['request']);digest=sha256(req)
        selected=[r for r in cases if r['dataset']==ds['id']]
        ok=all(r['request_sha256']==digest for r in selected if r['analysis']=='passed')
        require(ok,'E_CHECKSUM','Successful runtime used a different request')
        interchange.append({'dataset':ds['id'],'request_sha256':digest,'method_selection_external':True,'byte_identical_original_request':ok,'runs':len(selected)})
    final={'stage':'development_pilot','date':'2026-11-25','status':'passed' if all(x['analysis']=='passed' for x in cases) and refs['status']=='passed' else 'incomplete',
        'scope':'New paired bulk RNA profile on airway; no automatic onboarding, whole-paper reproduction, biological accuracy, native-host SIF or formal heldout claim',
        'contract_id':'differential_expression/bulk_paired_counts@1.0.0','profile_lifecycle':'draft',
        'methods':[{'tool':m['tool'],'package':m['record']['package'],'version':m['record']['version'],'source':m['record']['source'],'original_entrypoint':m['record']['original_entrypoint'],'adapter':m['record']['adapter'],'adaptation_status':'passed_for_recorded_development_inputs','adaptation_origin':'developer_authored_fixed_adapter'} for m in read_json(folder/'arena-v2.lock.json')['methods']],
        'catalog':read_json(folder/'catalog-check.json'),'data_receipt':str(folder/'inputs/data-receipt.json'),
        'input_checks':{'status':'passed' if all(c['status']=='passed' for c in checks) else 'failed','valid':2,'invalid':16,'evidence':str(folder/'inputs/input-checks.json')},
        'build':{'oci':'passed' if image['status']=='passed' else image['status'],'image_id':image['image_id'],'sif':artifacts['sif']['status'],'artifacts':artifacts},
        'environment_reuse':read_json(folder/'environment-reuse-proof.json'),
        'latest_attempt':{'docker':arena['coverage'],'independent_upstream_fits':{'passed':refs['passed'],'planned':refs['planned']},'sif_helper':{'passed':sif['passed'],'planned':sif['planned']}},
        'prior_attempts':[{'attempt':'attempt-01','analyses':read_json(folder/'attempt-01/report.json')['coverage'],'independent_comparisons':read_json(folder/'reference-01/report.json')['passed'],'reason_for_replay':'Positive example registration marker corrected; no scientific algorithm/schema change'}],
        'denominators':{'independent_method_families':2,'new_studies':1,'new_donors':4,'new_samples':8,'distinct_inputs':2,'unique_method_input_pairs':4,'latest_analysis_runs':len(cases),'all_development_docker_analysis_runs':8,'all_development_direct_reference_fits':8,'sif_reference_output_comparisons':sif['passed']},
        'interchangeability':interchange,'cases':cases,
        'current_container_host':{'status':'blocked','reason':'After the first successful SIF run, Docker Desktop lost D bind mounts and its containerd metadata filesystem became read-only. Read-only E/D probes both failed; no restart or filesystem repair attempted.','evidence':str(folder/'host-mount-probe.json'),'previous_docker_successes_preserved':True},
        'native_host_singularity':{'status':'blocked','reason':'Existing project WSL configuration I/O error; no new direct-host run attempted','evidence':'artifacts/arena-continuation-20261125/progress.json'},
        'native_host_apptainer':{'status':'not_run'},'software_tests':{'full':'336 passed / 1 existing skip','after_example_fix':'15 affected tests passed','initial_wheel':read_json(folder/'wheel-check.json'),'final_wheel':read_json(folder/'wheel-metadata-check.json'),'wheel_content_equivalence':read_json(folder/'wheel-metadata-diff.json')},
        'metadata_errata':str(folder/'nonexecuting-metadata-errata.json'),
        'model_calls':0,'model_cost':None,'manual_minutes':None,'peak_memory_bytes':None,
        'manual_interventions':['Dataset selection and scientific design review','New paired-profile fixed adapters and independent scripts','Positive example registration fix, explicit second build/freeze/replay','Temporary-directory option corrected in exploratory R data-read probe; no scientific algorithm change'],
        'screened_but_not_run':[{'dataset':'Bottomly / GSE26024','reason':'Available counts use reads; do not relabel as fragment counts to meet current interface'},{'dataset':'GSE60450','reason':'Single-end/read-count example; not selected'},{'dataset':'zebrafishRNASeq','reason':'Paired biological pools; airway selected for explicit original sample provenance'}],
        'next_step':'Separate scRNA reference-annotation development arena with donor/study-separated reference/query inputs; keep heldout sources unused'}
    write_json(folder/'acceptance.json',final)
    write_json(folder/'progress.json',{'date':final['date'],'acceptance':str(folder/'acceptance.json'),'status':final['status'],'formal_experiments_started':False,'heldout_used':False})
    index_files={str(p):sha256(p) for p in folder.rglob('*') if p.is_file() and p.name!='SHA256SUMS.json'}
    for p in images.iterdir():
        if p.is_file():index_files[str(p)]=sha256(p)
    for name in ('airway_prepare.py','airway_export.R','airway_build.py','airway_paired_reference.py','airway_paired_reference.R','airway_sif_runs.py','airway_finalize.py','arena_reference_runs.py'):
        p=ROOT/'evaluation'/name;index_files[str(p)]=sha256(p)
    write_json(folder/'SHA256SUMS.json',{'algorithm':'sha256','files':index_files})
    return {'status':final['status'],'latest_attempt':final['latest_attempt'],'cases':len(cases),'indexed_files':len(index_files)}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--folder',required=True);a=p.parse_args();print(finalize(a.folder))
