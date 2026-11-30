"""Read-only, checksum-bound index; never promotes a diagnostic to acceptance.

This reporting utility does not execute scientific code or alter verdicts.
Use a new output directory for every snapshot. Human results are not inferred
from environment exports, and carried launcher rows are not new analyses.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, require, write_json

SSD = ROOT / 'artifacts/formal-recovery-20261126'
FAMILIES = {'scpred', 'limma_voom', 'pycistopic', 'macs3'}
ARMS = {'full', 'generic_agent', 'no_internal_semantic_checks'}
REPORTS = {
    'primary': ('primary_comparison', 'heldout-batch-plan-04/batch.json'),
    'posthoc': ('exposed_method_diagnostic', 'posthoc-prompt-parity-02/report.json'),
    'bulk_atac': ('developer_recovery', 'bulk-atac-complete-recovery-03/report.json'),
    'multivi': ('first_step_observation_not_analysis', 'multivi-first-step-diagnostics-01/report.json'),
    'launchers_previous': ('standalone_delivery', 'portable-launcher-checks-02/report.json'),
    'launchers_remaining': ('standalone_delivery_continuation', 'portable-launcher-checks-03/report.json'),
    'generated_delivery': ('full_arm_delivery', 'generated-portable-checks-02/report.json'),
    'arena_increment': ('planned_increment', 'generated-arena-increment-03/report.json'),
    'human_materials': ('preparation_not_human_measurement', 'human-environment-delivery-02/report.json'),
    'macs3_retained_outputs': ('readonly_audit_not_primary_reclassification', 'macs3-retained-output-audit-01/report.json'),
    'host_mount_repair_1': ('human_host_intervention', 'wsl-d-remount-01/report.json'),
    'host_mount_repair_2': ('human_host_intervention', 'wsl-d-remount-02/report.json'),
    'initial_components': ('byte_identical_request_audit_not_new_fits', 'interchangeability-audit-01/report.json'),
    'atac_seeds': ('within_method_seed_analysis', 'atac-seed-sensitivity-01/report.json'),
    'spatial': ('developer_prepared_analysis', 'D:/BioPack/formal-study-20261125/spatial-comparison-02/report.json'),
    'spatial_sif': ('developer_prepared_runtime', 'D:/BioPack/formal-study-20261125/spatial-extra-sif-analysis-01/report.json'),
    'application_papers': ('selected_steps_not_whole_paper', 'D:/BioPack/formal-study-20261125/application-full-summary-01/report.json'),
    'software_install': ('engineering_not_scientific_acceptance', 'bulk-atac-wheel-check-01/report.json'),
    'bulk_atac_delivery': ('shared_artifact_delivery_not_new_fits', 'D:/BioPack/formal-study-20261125/portable-bulk-atac-complete-01/delivery-index.json'),
    'bulk_atac_launchers': ('standalone_delivery', 'bulk-atac-portable-checks-01/report.json'),
}


def primary_summary(doc):
    rows = doc['attempts']
    identities = [(r['case'], r['arm']) for r in rows]
    require(len(identities) == len(set(identities)), 'E_EVIDENCE', 'Duplicate primary condition')
    require(set(identities) == {(f, a) for f in FAMILIES for a in ARMS},
            'E_EVIDENCE', 'Primary denominator must retain all 12 planned conditions')
    allowed = {'passed', 'failed', 'blocked_prerequisite', 'not_run', 'running'}
    require(all(r['status'] in allowed for r in rows), 'E_EVIDENCE', 'Unknown primary verdict')
    return {arm: dict(planned=4, outcomes=dict(Counter(r['status'] for r in rows if r['arm'] == arm)))
            for arm in sorted(ARMS)}


def launcher_summary(previous, continuation):
    passed = [r for r in previous['runs'] if r['status'] == 'passed']
    carried = continuation['carried_runs']
    require(carried == passed, 'E_EVIDENCE', 'Carried evidence must equal earlier passed rows verbatim')
    carried_ids = {r['method'] for r in carried}
    new_ids = [r['method'] for r in continuation['runs']]
    require(len(carried_ids) == len(carried) and len(new_ids) == len(set(new_ids))
            and not carried_ids.intersection(new_ids), 'E_EVIDENCE', 'Repeated launchers cannot count as new methods')
    return dict(carried_passes=len(carried), new_recorded_rows=len(new_ids),
                new_passes=sum(r['status'] == 'passed' for r in continuation['runs']),
                native_sif_standalone=continuation.get('singularity_standalone', 'not_recorded'),
                apptainer_standalone=continuation.get('apptainer_standalone', 'not_recorded'))


def collect(output, root=SSD):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    snapshots = output / 'snapshots'
    snapshots.mkdir()
    documents = {}
    sources = []

    def capture(key, source, group):
        source = Path(source)
        require(source.is_file(), 'E_EVIDENCE', 'Missing source report: ' + str(source))
        raw = source.read_bytes()
        doc = json.loads(raw)
        relative = 'snapshots/' + key + '.json'
        (output / relative).write_bytes(raw)
        sources.append(dict(key=key, group=group, source=str(source), snapshot=relative,
                            sha256=hashlib.sha256(raw).hexdigest(), status=doc.get('status', 'not_recorded')))
        return doc

    try:
        for key, (group, relative) in REPORTS.items():
            documents[key] = capture(key, root / relative, group)
        primary = primary_summary(documents['primary'])
        for row in documents['primary']['attempts']:
            if row['status'] not in ('passed', 'failed'):
                continue
            judge = capture('judge_' + row['case'] + '__' + row['arm'], row['external_judge'], 'primary_external_judge')
            require(judge['status'] == row['status'], 'E_EVIDENCE', 'Primary row disagrees with external verdict')
            if row.get('external_judge_sha256'):
                require(sources[-1]['sha256'] == row['external_judge_sha256'], 'E_EVIDENCE', 'External verdict changed')
            if row['status'] == 'passed':
                require(judge.get('budget_compliant') is True, 'E_EVIDENCE', 'Passed primary row lacks budget evidence')
        posthoc = documents['posthoc']
        require(posthoc['heldout'] is False and posthoc['primary_scores_changed'] is False,
                'E_EVIDENCE', 'Post-hoc observations must remain separate')
        require(documents['multivi']['analysis_acceptance'] is False
                and documents['multivi']['completed_scientific_fits'] == 0,
                'E_EVIDENCE', 'First-step observations are not complete fits')
        launchers = launcher_summary(documents['launchers_previous'], documents['launchers_remaining'])
        active = [s['key'] for s in sources
                  if s['status'] == 'running' or str(s['status']).startswith('waiting_')]
        record = dict(status='evidence_index_not_final_acceptance', captured_utc=datetime.now(timezone.utc).isoformat(),
            driver_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), sources=sources,
            primary_arm_denominators=primary, posthoc_outcomes=dict(Counter(r['status'] for r in posthoc['attempts'])),
            posthoc_pooled_with_primary=False, launcher_continuation=launchers, active_reports=active,
            new_scientific_runs=0, primary_verdicts_changed=False, publication_complete=False,
            human_control='not_run_waiting_real_operators', independent_review='pending_real_reviewer',
            monetary_cost=None, limitations=[
                'This index captures reports, not all data/images; their independent manifests remain necessary.',
                'Runtime repeats, model repairs, carried rows and diagnostic observations are not independent methods.',
                'Native SIF in Docker Linux helpers is distinct from direct bare-metal/HPC execution.',
                'No wall-time speedup or full-system superiority is inferred from these small exposed comparisons.'])
        write_json(output / 'report.json', record)
        return record
    except Exception as exc:
        write_json(output / 'report.json', dict(status='failed_evidence_index',
            code=getattr(exc, 'code', 'E_EVIDENCE'), error=str(exc), sources=sources,
            new_scientific_runs=0, primary_verdicts_changed=False, publication_complete=False))
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(collect(args.output)['status'])
