"""Prepare a candidate cohort and extract existing timing records; no new runs.

This is a design/readiness artifact. It does not convert existing development
successes into a prospective automatic packaging success rate.
"""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts/gpb-capability-design-20261129-v2'
SELECTION = [
    ('scrna', 'Scanpy', 'Scanpy', 'preprocess_cluster', 'extend_existing_qc_normalization'),
    ('scrna', 'SingleR', 'SingleR', 'reference_annotation', 'existing_runtime_evidence_reconcile'),
    ('scatac', 'Signac', 'Signac', 'atac_embedding', 'existing_runtime_evidence_reconcile'),
    ('scatac', 'SnapATAC2', 'SnapATAC2', 'atac_embedding', 'existing_runtime_evidence_reconcile'),
    ('rna_atac', 'Seurat', 'Seurat WNN', 'paired_rna_atac_integration', 'target_workflow_evidence_needed'),
    ('rna_atac', 'MultiVI', 'MultiVI', 'paired_rna_atac_integration', 'historical_fidelity_failure_retained'),
    ('spatial', 'Tangram', 'Tangram', 'rna_spatial_mapping', 'existing_runtime_evidence_reconcile'),
    ('spatial', 'Squidpy', 'Squidpy', 'spatial_neighbourhood', 'target_workflow_evidence_needed'),
    ('bulk_rna', 'PyDESeq2', 'PyDESeq2', 'differential_expression', 'existing_runtime_evidence_reconcile'),
    ('bulk_rna', 'edgeR', 'edgeR', 'differential_expression', 'existing_runtime_evidence_reconcile'),
    ('bulk_rna', 'limma / voom', 'limma–voom', 'differential_expression', 'existing_runtime_evidence_reconcile'),
    ('bulk_atac', 'MACS', 'MACS3', 'peak_calling', 'existing_chain_evidence_reconcile'),
    ('bulk_atac', 'Subread / Rsubread / featureCounts', 'featureCounts', 'region_counting', 'existing_chain_evidence_reconcile'),
    ('bulk_atac', 'deepTools2', 'deepTools', 'coverage_signal', 'target_workflow_evidence_needed'),
    ('single_cell_foundation', 'scGPT', 'scGPT', 'pretrained_cell_embedding', 'checkpoint_and_container_inference_needed'),
    ('single_cell_foundation', 'Geneformer', 'Geneformer', 'pretrained_cell_embedding', 'checkpoint_and_container_inference_needed'),
    ('single_cell_foundation', 'scFoundation', 'scFoundation', 'pretrained_cell_embedding', 'checkpoint_and_container_inference_needed'),
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(path, rows):
    assert rows
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter='\t')
        writer.writeheader()
        writer.writerows(rows)


def main():
    OUT.mkdir(exist_ok=False)
    catalog_path = ROOT / 'biopack/advisor/data/catalog.json'
    catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
    methods = {m['method_name']: m for m in catalog['methods']}
    selected = []
    for domain, name, display, workflow, readiness in SELECTION:
        m = methods[name]
        selected.append(dict(domain=domain, method=display, catalog_method_id=m['method_id'],
            workflow=workflow, status='candidate_not_run_in_new_cohort', readiness=readiness,
            source_paper=m['paper_url'], repository=m['code_url'],
            citation_count_snapshot=m.get('citation_count'),
            citation_retrieved_on=m.get('citation_retrieved_on'),
            fixed_version='', fixed_input='', packaging_seconds='', analysis_seconds='',
            automatic_success='', intervention='', evidence=''))
    assert len(selected) == 17 and len({r['catalog_method_id'] for r in selected}) == 17
    table(OUT/'candidate-methods.tsv', selected)
    report_path = ROOT/'artifacts/training-recovery-20261127/recovered-arena-analysis-01/report.json'
    report = json.loads(report_path.read_text(encoding='utf-8'))
    timings = []
    for i, r in enumerate(report['runs']):
        timings.append(dict(source=str(report_path), source_sha256=digest(report_path),
            source_row=i, method=r['method'], runtime=r['runtime'],
            request_sha256=r['request']['sha256'], status=r['status'],
            recorded_elapsed_seconds=r.get('elapsed_seconds'),
            timing_scope='historical_wrapper_elapsed_not_packaging_time',
            cohort='historical_development_only', output=r.get('output','')))
    table(OUT/'historical-timing-records.tsv', timings)
    app_path = Path('D:/BioPack/formal-study-20261125/application-full-summary-01/report.json')
    app = json.loads(app_path.read_text(encoding='utf-8'))
    current = next(c for c in app['cases'] if c['case'] == 'wet_dry')
    record = dict(status='design_and_readiness_only', as_of='2026-11-29',
        curated_records=len(catalog['methods']), selected_unique_families=17,
        evaluation_groups=7, biological_domain_count=6,
        foundation_models=dict(methods=['scGPT', 'Geneformer', 'scFoundation'],
            selected_workflow='pretrained cell embedding inference',
            runtime_status='not_run', weights_status='not_pinned',
            separate_timings=['weight_download', 'packaging', 'model_load', 'inference'],
            required_assets=['checkpoint_revision_and_sha256', 'gene_vocabulary',
                             'model_configuration', 'model_specific_preprocessing'],
            required_resources=['device', 'CPU_count', 'RAM', 'GPU_model', 'VRAM', 'batch_size'],
            excluded_claims=['new_pretraining', 'unmeasured_finetuning', 'biological_accuracy_superiority']),
        prospective_runs=0, current_cohort_success_rate=None,
        catalog_sha256=digest(catalog_path), historical_timing_rows=len(timings),
        historical_timings_not_new_cohort=True,
        papers=[dict(doi='10.1038/s41467-025-67725-1', issue_year=2026,
                     selected_historical_scope='Scanpy QC and normalization only',
                     historical_status=current['status'],
                     historical_passed_runtime_comparisons=current['passed_unique_runtime_comparisons'],
                     evidence=str(app_path), evidence_sha256=digest(app_path),
                     expanded_workflow_status='not_run'),
                dict(doi='10.1038/s41591-020-0868-6', year=2020,
                     repository='https://github.com/Teichlab/covid19_MS1',
                     documented_scanpy='1.4.3', historical_scripts_branch='nh3',
                     status='source_candidate_no_project_runtime_evidence')],
        figures='new_layout_specified_no_fabricated_result_figures',
        previous_figures_preserved=True, no_controller_or_runtime_changes=True)
    (OUT/'readiness.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(output=str(OUT), candidates=17, timing_rows=len(timings),
                         new_runs=0, success_rate=None),ensure_ascii=False))


if __name__ == '__main__':
    main()
