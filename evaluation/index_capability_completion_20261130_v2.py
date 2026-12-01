"""Join terminal method, paper, image and engineering receipts without pooling trials."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json
ROOT=Path(__file__).resolve().parents[1]

def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def receipt(p):return dict(path=str(Path(p).resolve()),sha256=sha(p))

def paper(report_path,delivery_path):
    r=read(report_path);d=read(delivery_path) if Path(delivery_path).is_file() else {'status':'not_run'}
    assert r['status'] not in ('running','queued'),'Paper still running'
    accepted=r['status']=='passed_selected_paper_route'
    if accepted:
        assert r['complete_real_inputs']==2
        for stage in ('docker_fidelity','singularity_fidelity'):
            rows=[x for x in r['runs'] if x.get('stage')==stage]
            assert len(rows)==2 and {x['dataset'] for x in rows}=={0,1} and all(x['status']=='passed' for x in rows)
    delivered=accepted and d['status']=='passed'
    if delivered:
        assert d['parent_report_sha256']==sha(report_path)
        assert sha(d['bundle'])==d['bundle_sha256']
    return dict(analysis_status=r['status'],delivery_status=d['status'],complete=delivered,
        analysis=receipt(report_path),delivery=receipt(delivery_path) if Path(delivery_path).is_file() else None,source_to_delivery_seconds=r.get('source_to_delivery_seconds'),
        bundle=d.get('bundle'),standalone=d.get('standalone','not_run'),whole_paper_reproduction=False,
        attempt_type=r.get('attempt_type','development_source_packaging'),recovery_elapsed_seconds=r.get('recovery_elapsed_seconds'),parent_failed_attempt=r.get('parent_failed_attempt'))

def main():
    p=argparse.ArgumentParser();p.add_argument('--summary',required=True);p.add_argument('--delivery-index',required=True)
    for kind in ('recent','historical'):
        p.add_argument('--'+kind+'-report',required=True);p.add_argument('--'+kind+'-delivery',required=True)
    p.add_argument('--output',required=True);a=p.parse_args()
    summary=read(a.summary);index=read(a.delivery_index)
    assert summary['denominator']==index['selected_methods']==14
    assert index['summary_sha256']==sha(a.summary)
    assert all(x.get('latest_attempt_status') not in ('running','queued') for x in summary['methods']),'Methods still running'
    assert all(x['status'] not in ('running','queued') for x in summary['attempts']),'A retained attempt is still active'
    assert all(x['status'] not in ('running','queued') for x in summary.get('artifact_deliveries',[])),'Artifact assembly is still active'
    native_qualifications=summary.get('additional_native_qualifications',[])
    assert all(x['status'] not in ('running','queued') for x in native_qualifications),'Additional native qualification is still active'
    for item in native_qualifications:
        assert sha(item['path'])==item['sha256'],'Native qualification receipt changed'
    assert index['analysis_complete']==summary['complete']
    assert {x['method'] for x in index['methods']}=={x['method'] for x in summary['methods']}
    cases={kind:paper(getattr(a,kind+'_report'),getattr(a,kind+'_delivery')) for kind in ('recent','historical')}
    engineering=ROOT/'artifacts/gpb-capability-execution-20261130/rc16-release-check-01/acceptance.json'
    checks=read(engineering);assert checks['status']=='passed_engineering_checks'
    hardware=ROOT/'artifacts/gpb-capability-execution-20261130/hardware-snapshot-02/report.json'
    assert read(hardware)['status']=='recorded_host_snapshot'
    reuse=ROOT/'artifacts/gpb-capability-execution-20261130/reuse-supplement-01/report.json'
    assert read(reuse)['status']=='passed_retained_reuse_evidence_audit'
    archive=Path('D:/BioPack/gpb-capability-study-20261130/candidate-source-04/delivery.json');arch=read(archive)
    assert arch['status']=='passed_archive_integrity' and arch['version']==checks['version']
    for key in ('source_archive','wheel'):
        item=arch[key];assert sha(archive.parent/item['path'])==item['sha256']
    complete=summary['complete']==14 and index['verified_method_deliveries']==14 and all(x['complete'] for x in cases.values())
    out=Path(a.output);out.mkdir(exist_ok=False)
    result=dict(status='passed_local_capability_delivery' if complete else 'partial_local_capability_delivery',
        created_utc=datetime.now(timezone.utc).isoformat(),candidate_version=checks['version'],production_version='0.8.3',
        methods=dict(selected=14,analysis_complete=summary['complete'],verified_deliveries=index['verified_method_deliveries'],unique_oci_images=index['unique_oci_images'],groups=summary['groups'],summary=receipt(a.summary),image_index=receipt(a.delivery_index)),
        paper_cases=cases,engineering=dict(evidence=receipt(engineering),regression=checks['regression'],catalog=checks['catalog'],archive=receipt(archive)),
        hardware_snapshot=receipt(hardware),
        same_request_reuse=receipt(reuse),
        attempts=dict(rows=summary['attempt_rows'],evidence=receipt(Path(a.summary).with_name('attempts.csv')),automatic_success_rate=None,
            reason='Fixed capability selection mixes inherited implementations and development-assisted attempts; original failures are retained.'),
        additional_native_qualifications=dict(records=native_qualifications,new_fit_attempts=sum(x.get('new_native_fits',0) for x in native_qualifications),
            scope='Separate resource qualification attempts, including failures; not additional methods or source-packaging successes'),
        artifact_assemblies=dict(evidence=receipt(Path(a.summary).with_name('artifact-deliveries.csv')),records=summary.get('artifact_deliveries',[]),
            scope='All retained assembly outcomes, including failed package metadata and registration; separate from scientific workflow success'),
        remaining_methods=[x['method'] for x in index['methods'] if x['analysis_status']!='passed' or x['delivery_status']!='verified_image_files'],
        limits=dict(direct_target_hpc='not_run',all_profiles_validated=False,whole_paper_reproduction=False,monetary_cost='not_collected',
            historical_multivi_comparison='failed; later development reference acceptance recorded separately',
            recent_original_scrna_pseudobulk_routes='blocked_missing_author_details; not completed by the selected bulk route',
            controller_version_scope='Scientific attempts retain frozen rc10/rc13/rc14 controllers; rc15 adds host-path diagnosis, and rc16 checks environment indexing before changing the method list. Their engineering checks remain separate.'),
        cancelled_by_user=['single_cell_foundation_model_experiments','human_packaging_control'],collector_sha256=sha(__file__))
    (out/'acceptance.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (out/'checksums.json').write_text(json.dumps({x.name:sha(x) for x in out.iterdir() if x.is_file()},indent=2)+'\n')
    print(result['status'],summary['complete'],'/14 methods,',sum(x['complete'] for x in cases.values()),'/2 paper routes')

if __name__=='__main__':main()
