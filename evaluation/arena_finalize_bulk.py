"""Collect only observed pilot evidence; does not promote a profile or formal study."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256
from biopack.arena import verify


def main():
    out=ROOT/'artifacts/arena-continuation-20261125'
    report_paths=[out/'attempt-02/report.json',out/'increment/attempt-01/report.json']
    reference_paths=[out/'reference-01/report.json',out/'reference-increment-01/report.json']
    reports=[read_json(p) for p in report_paths]; references=[read_json(p) for p in reference_paths]
    for path in [out/'arena-v2.lock.json',out/'increment/arena.lock.json']:
        verify(read_json(path))
    rows=[r for report in reports for r in report['runs']]
    checks=[r for report in references for r in report['runs']]
    assert len(rows)==len(checks)==6 and all(r['status']=='passed' for r in rows+checks)
    grouped={}
    for row in rows:
        grouped.setdefault(row['dataset'],[]).append(row['request_sha256'])
    assert all(len(v)==2 and len(set(v))==1 for v in grouped.values())
    identities=read_json(out/'oci-identities.json')
    old=ROOT/'artifacts/arena-pilot-20261125/bulk-rna/arena.lock.json'
    old_id=read_json(old)['runtimes'][0]['image']
    assert old_id in identities['archive_linked_identities']
    write_json(out/'source-identity-review.json',{
        'status':'passed','old_lock_sha256':sha256(old),'old_docker_identifier':old_id,
        'verified_archive_identities':identities['archive_linked_identities'],
        'correction':'Previous source mismatch diagnosis confused config and OCI index digests. They resolve to the same archived image. This correction does not change historical execution failures.',
        'previous_records_modified':False})
    delta=read_json(out/'increment/increment-receipt.json')
    for d in read_json(out/'arena-v2.lock.json')['datasets']:
        assert d['request_sha256']==delta['prior_request_hashes_unchanged'][d['id']]
    summary={
        'date':'2026-11-25','stage':'development_pilot','status':'partial',
        'formal_experiments_started':False,'heldout_used':False,'methods':['PyDESeq2 0.5.2','edgeR 4.4.2'],
        'data':{'real_input_subsets':3,'independent_studies':1,'biological_samples':4,'genes_per_subset':300,
                'different_feature_subsets_not_independent_cohorts':True},
        'docker':{'status':'passed','accepted_analysis_runs':6,'planned_current_analysis_runs':6,
                  'same_request_substitution':{'status':'passed','datasets':3,'request_sha256':grouped},
                  'version':'29.6.2','backend':'Docker Desktop native client','image_id':identities['actual_docker_id'],
                  'offline':True,'uid':65532,'cpus':1,'memory_mb':4096},
        'original_method_comparison':{'status':'passed','passed':6,'planned':6,'rtol':1e-6,'atol':1e-8,
             'max_absolute_difference':max(v['max_absolute_difference'] or 0 for r in checks for v in r['comparison']['columns'].values()),
             'scope':'Direct upstream calls in same frozen software image, no adapter imports; not independent environment reconstruction'},
        'incremental_input':{'status':'passed','new_analyses':2,'adapter_or_dispatcher_changed':False,'new_independent_cohort':False},
        'native_singularity':{'status':'blocked','analysis_runs':0,'reason':'Project WSL configuration read I/O error','probe':str(out/'native-sif-probe.json')},
        'images':{'new_build':'not_run','existing_archive_load':'passed','oci_source_link':'passed'},
        'engineering':{'pytest':{'passed':322,'skipped':1,'warnings':3,'elapsed_seconds':66.48},
                       'catalog':read_json(out/'catalog-check.json'),'wheel_install':read_json(out/'wheel-check.json')},
        'preserved_failures':{'current_attempt_01_blocked_rows':4,'historical_pilot':str(ROOT/'artifacts/arena-pilot-20261125/progress.json'),
                             'test_edit_placement_error':'1 failed then corrected; 11 targeted checks passed',
                             'wheel_probe':'first new venv process launch denied; unchanged retry passed; diagnostic probe also had an incorrect import'},
        'definition_lifecycle':'draft','full_dual_runtime_acceptance':'not_passed',
        'algorithm_ranking':None,'biological_accuracy':None,'model_calls':0,'model_cost':None,'manual_time_minutes':None,
        'manual_interventions':['Developer corrected OCI identity resolution and added test',
            'Developer authored independent reference and incremental-input scripts',
            'Selected already-running native Docker per process without changing user runtime settings'],
        'evidence':{str(p):sha256(p) for p in report_paths+reference_paths+[out/'reference-protocol.json',out/'oci-identities.json']},
        'next_steps':['Add a separately sourced biological dataset with reviewed design',
                      'Recover or replace project native SIF host without altering historical failed disks',
                      'Develop scRNA and ATAC arena interfaces before freezing heldout evaluation']}
    write_json(out/'progress.json',summary)
    lines=['# Bulk RNA development pilot results','','Development evidence only: 2 methods, 3 inputs from ONE study.',
           'Docker: 6/6 analysis runs; independent original-method comparisons: 6/6. Native SIF remains blocked.',
           'Earlier failed attempts remain in their original folders. No algorithm ranking.',
           '', '| Input | Method | Tested genes | Significant (q < 0.05) | Independent comparison |', '|---|---|---:|---:|---|']
    lines += [f"| {r['dataset']} | {r['method']} | {r['metrics']['tested']} | {r['metrics']['significant']} | passed |" for r in rows]
    lines += ['', 'Discovery counts are descriptive, not evidence of one method being better.',
              'Maximum absolute difference from the corresponding original implementation: '+str(summary['original_method_comparison']['max_absolute_difference'])+'.',
              'Tolerances were fixed before comparison: rtol=1e-6, atol=1e-8; identities/order/statuses exact.']
    (out/'results.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    files={str(p.relative_to(out)):sha256(p) for p in out.rglob('*') if p.is_file() and p.name!='SHA256SUMS.json'}
    write_json(out/'SHA256SUMS.json',files)
    print({'status':summary['status'],'docker_passed':6,'references_passed':6,'native_sif':'blocked','indexed_files':len(files)})


if __name__=='__main__':main()
