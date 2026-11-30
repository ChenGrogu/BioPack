"""Read actual recovery evidence without rewriting formal experiment outcomes."""
from datetime import datetime, timezone
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files

BASE = ROOT / 'artifacts/failure-completion-20261127'


def main():
    paths = {name: BASE / path for name, path in {
        'replay': 'full-replay-01/report.json', 'diagnostics': 'diagnostic-queue-01/report.json',
        'delivery': 'portable-delivery-02/report.json'}.items()}
    docs = {key: read_json(path) for key, path in paths.items()}
    require(all(d['status'] not in ('running', 'waiting_for_diagnostics', 'waiting_for_packaging') for d in docs.values()),
            'E_ACTIVE', 'Wait for terminal evidence; do not summarize running jobs as complete')
    out = BASE / 'summary-01'; out.mkdir(exist_ok=False)
    primary = ROOT / 'artifacts/formal-recovery-20261126/heldout-batch-plan-04/batch.json'
    expected = 'b0013a5919f72100ccbd503a3326104f6ab74b1032b6b7cf8626088565bcff1e'
    require(sha256(primary) == expected, 'E_FROZEN', 'Original primary experiment changed')
    lock_path = BASE / 'full-replay-01/lock.json'; lock = read_json(lock_path)
    verify_files(lock['files'])
    report = dict(created_utc=datetime.now(timezone.utc).isoformat(), status='completed_attempts_with_remaining_gaps',
        original_primary=dict(path=str(primary), sha256=expected, planned=12, passed=4, failed=5, blocked=3, changed=False),
        scope='Exposed-method development recovery, not new heldout trials or causal evidence of improvement',
        reports={key: dict(path=str(path), sha256=sha256(path), status=docs[key]['status']) for key, path in paths.items()},
        methods=[], diagnostics=[], human_control_measurements=0, independent_source_reviews=0,
        full_project_acceptance=False, monetary_cost=None, actual_provider_model=None,
        software_tests=dict(path=str(BASE / 'recovery-delivery-tests.xml'), sha256=sha256(BASE / 'recovery-delivery-tests.xml'),
                            passed=4, scope='New delivery evidence rejection guards; not scientific analyses'))
    interruption = BASE / 'controller-interruption-01/receipt.json'
    report['controller_interruption'] = dict(path=str(interruption), sha256=sha256(interruption),
        status=read_json(interruption)['status'], original_pycistopic_deadline_confirmed=False,
        cause='Not established; original waiting controllers absent, one owned diagnostic container was stopped explicitly')
    guard = BASE / 'container-deadline-runtime-01/report.json'
    report['new_deadline_guard'] = dict(path=str(guard), sha256=sha256(guard), status=read_json(guard)['status'],
        unit_tests_passed=6, unit_tests_sha256=sha256(BASE / 'container-deadline-tests.xml'),
        scope='New evaluator helper, verified on the pinned pycisTopic image; no claim of rollout to every runtime or image')
    for trial in docs['replay']['attempts']:
        state = read_json(Path(trial['output']) / 'state.json')
        verdict = read_json(trial['external_judge'])
        require(sha256(trial['external_judge']) == trial['external_judge_sha256'], 'E_CHECKSUM', 'Judgment changed')
        case = next(c for c in lock['cases'] if c['id'] == trial['case'])
        row = dict(case=trial['case'], contract_id=case['contract_id'], status=trial['status'],
            fidelity=trial['fidelity'], budget_compliant=trial['budget_compliant'],
            elapsed_seconds=trial['elapsed_seconds'], external_judge=str(trial['external_judge']),
            requests=[dict(path=p, sha256=sha256(p)) for p in case['requests']],
            image_id=state.get('image_id'), software_versions=[{k: v for k, v in r.items() if k != 'stderr'}
                for r in verdict.get('software_versions', [])],
            attempts=[dict(index=a['index'], status=a['status'], stage=a['stage'], code=a.get('code'),
                           error=a.get('error')) for a in state['attempts']],
            model_usage=state.get('model_observed'), manual_adapter_edits=bool(state['human_interventions']),
            runtime_comparisons=[{k: v for k, v in r.items() if k not in ('reference_files', 'reference')}
                                 for r in verdict.get('runs', [])],
            new_independent_original_fits=0, reference_reuse='Frozen independent original-method outputs')
        artifacts_path = Path(trial['output']) / 'images/image-artifacts.json'
        if artifacts_path.exists(): row['image_artifacts'] = read_json(artifacts_path)
        row['delivery'] = next((r for r in docs['delivery']['runs'] if r['case'] == trial['case']), None)
        report['methods'].append(row)
    multi = BASE / 'multivi-update-trace-01/report.json'
    if multi.exists():
        d = read_json(multi)
        pairs = []
        for pair in d.get('comparisons', []):
            first = next((r for r in pair['observations'] if not all(r[k] for k in ('batch_equal', 'plan_state_equal', 'loss_equal'))), None)
            pairs.append(dict(left=pair['left'], right=pair['right'], first_difference=first,
                same_all_observed_batches_states_losses=first is None))
        report['diagnostics'].append(dict(method='MultiVI', status=d['status'], report=str(multi), sha256=sha256(multi),
            pairs=pairs, completed_scientific_fits=0, fidelity='failed_previous_complete_second_input',
            reason='Three-step traces cannot change complete-fit acceptance'))
    pyci = BASE / 'pycistopic-progress-trace-01/report.json'
    if pyci.exists():
        d = read_json(pyci); traces = []
        for path in (pyci.parent / 'output').glob('worker-*.jsonl'):
            import json
            entries = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
            traces.append(dict(path=str(path), sha256=sha256(path), events=len(entries),
                initialization_returns=sum(r.get('function') == '_initialize' and r['event'] == 'return' for r in entries),
                sampling_returns=sum(r.get('function') == '_sample_topics' and r['event'] == 'return' for r in entries),
                last_event=entries[-1] if entries else None))
        report['diagnostics'].append(dict(method='pycisTopic', status=d['status'], report=str(pyci), sha256=sha256(pyci),
            traces=traces, completed_scientific_fits=0, acceptance='blocked_native_feasibility',
            reason='Bounded profiled progress observation does not substitute for complete CGS analysis'))
    report['remaining'] = [
        'MultiVI complete second-input fidelity and native SIF', 'pycisTopic complete native feasibility before packaging',
        'Two recovered methods in new development arena increments; third ATAC candidate still gated',
        'Complete profile lifecycle evidence for actually demonstrated interfaces',
        'Independent source-label review and real human packaging controls',
        'Real target-host/HPC migration; complete-input Apptainer validation',
        'New independently frozen methods if claiming better unseen-method onboarding']
    write_json(out / 'acceptance.json', report)
    lines = ['# 2026-11-27 failure recovery evidence', '',
        'Development replays; original 12-row primary experiment unchanged. See docs/failure-completion-20261127.md.', '',
        '| Method | Recovery | Native comparison | Calls | Delivery |', '|---|---|---|---|---|']
    for row in report['methods']:
        usage = row['model_usage'] or {}
        lines.append(f"| {row['case']} | {row['status']} | {row['fidelity']} | {usage.get('calls', 'not_collected')} | {(row['delivery'] or {}).get('status', 'not_run')} |")
    lines += ['', 'Training diagnostics are intentionally incomplete fits and are not acceptance passes.',
              'Human controls: 0; independent source reviews: 0; publication package is not fully accepted.']
    (out / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf8')
    write_json(out / 'checksums.json', {p.name: sha256(p) for p in out.iterdir() if p.is_file()})
    print(str(out / 'acceptance.json'))


if __name__ == '__main__': main()
