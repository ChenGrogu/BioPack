"""Make an append-only evidence snapshot; never turn missing measurements into zero."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,csv,hashlib,json

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'artifacts/gpb-capability-execution-20261129'


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def receipt(path):
    p=Path(path).resolve();return {'path':str(p),'sha256':digest(p)}


def main(out):
    out=Path(out).resolve();out.mkdir(exist_ok=False)
    cohort=read(BASE/'cohort-six-groups-v3.json');old=read(BASE/'progress-index-01.json'); cohort_methods={r['method'] for r in cohort['methods']}
    rows=[];timings=[];attempts=[]
    for oldrow in old['records']:
        if oldrow['method'] not in cohort_methods:continue
        row={k:oldrow[k] for k in ('group','method','workflow')}
        row.update(version=oldrow.get('version'),ability='not_run',docker='not_run',singularity='not_run',
            original_method_comparison='not_run',new_automatic_success=None,packaging_seconds=None,
            evidence=[],notes=[])
        if oldrow.get('prior_validation'):
            bundle=Path(oldrow['bundle']);b=read(bundle);v=b['validation']
            row.update(ability=v['interface_and_execution'],docker=v['docker'],singularity=v['singularity'],
                original_method_comparison=v['scientific_fidelity'],bundle=str(bundle),contract_id=b['contract_id'])
            row['evidence'].append(receipt(bundle))
            row['notes'].append('Historical complete-real-input evidence; not a new automatic packaging attempt')
        rows.append(row)
    indexed={r['method']:r for r in rows};assert set(indexed)==cohort_methods and len(rows)==cohort['selected_families']

    # Read independent execution and comparison receipts, not file-existence claims.
    limma=ROOT/'artifacts/training-recovery-20261127/recovered-arena-summary-01/acceptance.json'
    selected=[x for x in read(limma)['rows'] if x['method']=='limma_voom_bulk_design']
    assert len(selected)==6 and all(x['status']=='passed' and x['independent_fidelity']=='passed' for x in selected)
    bp=Path('D:/BioPack/failure-completion-20261127/portable-recovered-01/limma_voom/bundle.json')
    b=read(bp);row=indexed['limma–voom'];row.update(version='3.62.2',ability='passed',docker='passed',singularity='passed',original_method_comparison='passed',bundle=str(bp),contract_id=b['contract_id'])
    row['evidence']+=[receipt(limma),receipt(bp)]
    row['notes'].append('Developer recovery; three complete public inputs, both runtimes; not a new automatic success')
    for r in selected:
        p=Path(r['result_path'])/'provenance.json';pr=read(p)
        timings.append(dict(method=row['method'],runtime=r['runtime'],request_sha256=r['request_sha256'],
            seconds=pr.get('runtime_elapsed_seconds'),kind='historical_analysis_wall',evidence=receipt(p)))

    spatial=Path('D:/BioPack/formal-study-20261125')
    paths=[spatial/x for x in ['spatial-analysis-02/report.json','spatial-comparison-02/report.json','spatial-extra-sif-analysis-01/report.json','spatial-extra-sif-analysis-01/fidelity.json']]
    for p in paths:
        d=read(p);assert len(d['runs'])==2 and all(x['status']=='passed' for x in d['runs'])
    row=indexed['Tangram'];row.update(version='1.0.4',ability='passed',docker='passed',singularity='passed',original_method_comparison='passed',contract_id='spatial_mapping/reference_populations@1.0.0')
    row['evidence'] += [receipt(p) for p in paths]
    row['notes'].append('Developer-authored documented cluster-to-location workflow; compatibility patch recorded; complete official spatial inputs')
    for p in (paths[0],paths[2]):
        for r in read(p)['runs']:
            timings.append(dict(method='Tangram',runtime=r['runtime'],request_sha256=r['request_sha256'],seconds=r['elapsed_seconds'],kind='historical_analysis_wall',evidence=receipt(p)))

    bp=spatial/'portable-generated-macs3-01/bundle.json';b=read(bp);ep=bp.parent/b['evidence']['external_judge']
    assert digest(ep)==b['evidence']['sha256'];e=read(ep)
    assert e['status']=='passed' and len(e['runs'])==4
    row=indexed['MACS3'];row.update(version='3.0.3',ability='passed',docker='passed',singularity='passed',original_method_comparison='passed',bundle=str(bp),contract_id=b['contract_id'])
    row['evidence'] += [receipt(bp),receipt(ep)]
    row['notes'].append('Historical automatic packaging record, including prior failures; not a new prospective attempt')
    for r in e['runs']:
        assert r['status']=='passed' and r['comparison']['status']=='passed'
        p=Path(r['output'])/'provenance.json';pr=read(p)
        timings.append(dict(method='MACS3',runtime=r['runtime'],request_sha256=r['request_sha256'],seconds=pr.get('runtime_elapsed_seconds'),kind='historical_analysis_wall',evidence=receipt(p)))

    mp=BASE/'multivi-evidence-reconciliation-01/report.json';mr=read(mp)
    assert mr['status']=='evidence_reconciled_incomplete_delivery' and mr['new_scientific_fits']==0
    assert mr['historical_fidelity']=='failed' and mr['later_unobserved_repeat_fidelity']=='passed'
    row=indexed['MultiVI']
    row.update(version=mr['version'],ability='failed',docker=mr['docker_analysis'],
        singularity=mr['singularity_runtime'],original_method_comparison=mr['historical_fidelity'],
        later_development_comparison=mr['later_unobserved_repeat_fidelity'],contract_id=mr['contract_id'])
    row['evidence'].append(receipt(mp))
    row['notes'].append('Historical second-input fidelity failure retained; separately observed original repeat passed. Two complete Docker analyses exist, while OCI archive/SIF delivery remains not_run. Not counted as complete delivery or new automatic success.')
    for x in mr['rows']:
        timings.append(dict(method='MultiVI',runtime='docker',dataset=x['dataset'],seconds=x['analysis_seconds'],
            kind='historical_analysis_wall',status=x['docker_analysis'],evidence=x['provenance']))
    for prefix,family in [('scanpy','Scanpy'),('squidpy','Squidpy')]:
        found=[]
        for rp in sorted([*BASE.glob(prefix+'-attempt-*/report.json'),*Path('D:/BioPack/gpb-capability-study-20261129').glob(prefix+'-attempt-*/report.json')],key=lambda p:p.parent.name):
            d=read(rp);record=dict(family=family,status=d['status'],report=receipt(rp),started_utc=d.get('started_utc'),
                ended_utc=d.get('ended_utc'),total_elapsed_seconds=d.get('total_elapsed_seconds'),error=d.get('error'),phases=d.get('phases'),
                manual_adapter_edits=d.get('manual_adapter_edits'),cost=d.get('monetary_cost'))
            attempts.append(record);found.append(d)
            for n,r in enumerate(d.get('runs',[])):
                if 'elapsed_seconds' in r:
                    timings.append(dict(method=family,runtime=r['stage'],request=r.get('request'),dataset=r.get('dataset'),
                        seconds=r['elapsed_seconds'],kind='development_attempt_wall',status=r.get('status'),attempt=rp.parent.name,row=n,evidence=receipt(rp)))
            if d['status']=='passed_complete_workflow':
                row=indexed[family];row.update(ability='passed',docker='passed',singularity='passed',original_method_comparison='passed',version=d['version'],bundle=d['bundle'])
                row['evidence'].append(receipt(rp));row['notes'].append('Development-exposed attempt; source-to-delivery timing is not a held-out autonomous benchmark')
        if found and indexed[family]['ability']!='passed':
            indexed[family]['ability']='running' if found[-1]['status']=='running' else 'failed'
            indexed[family]['evidence'].append(attempts[-1]['report'])
    recovery=BASE/'scanpy-recovery-01/report.json'
    if recovery.exists():
        r=read(recovery);row=indexed['Scanpy'];row['evidence'].append(receipt(recovery))
        if r['status']=='passed_complete_workflow_development_recovery':
            row.update(ability='passed',docker='passed',singularity='passed',original_method_comparison='passed',version=r['version'],bundle=r['bundle'])
        row['notes'].append('Separate development evaluator recovery: empty sparse-difference bug corrected; original tolerance/reference/input/adapter unchanged. Prior attempt05 E_EXPERIMENT remains recorded. No automatic first-pass credit.')
        for x in r['runs']:
            if 'elapsed_seconds' in x:
                timings.append(dict(method='Scanpy',runtime=x['stage'],dataset=x['dataset'],seconds=x['elapsed_seconds'],kind='development_recovery_wall',status=x.get('status'),evidence=receipt(recovery)))
    assert len(cohort_methods)==len(rows)==cohort['selected_families']==14
    passed=sum(r['ability']=='passed' and r['docker']=='passed' and r['singularity']=='passed' and r['original_method_comparison']=='passed' for r in rows)
    report=dict(status='in_progress_not_final_publication_statistics',created_utc=datetime.now(timezone.utc).isoformat(),
        cohort=receipt(BASE/'cohort-six-groups-v3.json'),denominator=len(cohort_methods),groups=6,scope_amendment=receipt(BASE/'scope-amendment-01/amendment.json'),confirmed_existing_complete_workflows=passed,
        interpretation='Ability tally combines historical and new evidence. It is not an automatic packaging success rate. Missing times remain null. Historical failed attempts remain in their original records.',
        methods=rows,attempts=attempts,timings=timings,
        paper_cases=[dict(doi='10.1038/s41467-025-67725-1',status='source_and_full_public_counts_prepared_analysis_not_run'),dict(doi='10.1038/s41591-020-0868-6',status='source_and_full_Baron_counts_qualified_environment_not_built')])
    (out/'progress.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    with (out/'method-status.tsv').open('w',encoding='utf-8-sig',newline='') as f:
        cols=['group','method','workflow','version','ability','docker','singularity','original_method_comparison','later_development_comparison','packaging_seconds']
        w=csv.DictWriter(f,cols,delimiter='\t',extrasaction='ignore');w.writeheader();w.writerows(rows)
    (out/'checksums.json').write_text(json.dumps({p.name:digest(p) for p in out.iterdir() if p.is_file()},indent=2),encoding='utf8')
    print(json.dumps(dict(confirmed=passed,denominator=len(cohort_methods),attempts=len(attempts),timing_records=len(timings))))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);main(p.parse_args().output)
