"""Post-hoc generic-prompt clarification, separate from all primary outcomes.

Three already exposed eligible methods, one new attempt each. The only model
instruction change is the existing Full prompt's dependency-declaration rule.
No source, scientific input, budget, adapter or external judge is repaired here.
"""
import copy
import shutil
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from evaluation.experiment_supervisor_prompt_parity import supervise
from evaluation.experiment_judge import judge
from evaluation.formal_serial_recovery_v3 import idle

SSD = ROOT / 'artifacts/formal-recovery-20261126'
STUDY = Path('D:/BioPack/formal-study-20261125')


def main():
    out = SSD / 'posthoc-prompt-parity-02'
    out.mkdir(exist_ok=False)
    primary_path = STUDY / 'heldout-selection-01/lock.json'
    primary_hash = sha256(primary_path)
    primary = read_json(primary_path)
    lock = copy.deepcopy(primary)
    lock.update(stage='posthoc_prompt_parity_diagnostic_not_heldout',
        primary_lock=str(primary_path), primary_lock_sha256=primary_hash,
        arms=['generic_agent'], planned_families=[c['id'] for c in primary['cases']],
        planned_rows=len(primary['cases']), eligible_families=len(primary['cases']),
        execution_order=[dict(case=c['id'], arm='generic_agent', status='not_run') for c in primary['cases']],
        posthoc_disclosure='Methods and prior failures already observed. This diagnostic cannot be added to primary held-out success or treated as fresh unseen methods.',
        changed='One existing Full prompt sentence explicitly requires every capability.environment.pip pin in generated pip_requirements',
        scientific_inputs_changed=False, external_judge_changed=False, budgets_changed=False,
        manual_adapter_edits=False, requested_model=primary['model'],
        storage_amendment='Before any diagnostic generation, active logs/context/input copies/output/images moved to internal E drive; source data and unchanged request files remain on D. No timing comparison or pure prompt-effect claim.',
        predecessor_protocol_sha256=sha256(SSD / 'posthoc-prompt-parity-01/lock.json'))
    for p in (Path(__file__), ROOT / 'evaluation/experiment_onboarding_prompt_parity.py',
              ROOT / 'evaluation/experiment_supervisor_prompt_parity.py', SSD / 'prompt-parity-audit-01/audit.json'):
        lock['files'][str(p)] = sha256(p)
    lock_path = out / 'lock.json'
    write_json(lock_path, lock)
    record = dict(status='waiting_for_primary_and_existing_followups', started_utc=datetime.now(timezone.utc).isoformat(),
        lock=str(lock_path), lock_sha256=sha256(lock_path), primary_lock_sha256=primary_hash,
        planned_rows=3, attempts=copy.deepcopy(lock['execution_order']), actual_generation_attempts=0,
        heldout=False, primary_scores_changed=False, new_independent_methods=0, new_datasets=0,
        human_operator_results='not_run', monetary_cost=None,
        reporting='Separate post-hoc clarification diagnostic; do not pool with the original 12 planned conditions',
        developer_intervention='One explicit generation-format sentence selected after dependency failures; separately move active files to E after recurring WSL D-mount failures',
        active_storage=str(SSD), prior_unstarted_diagnostic=str(SSD / 'posthoc-prompt-parity-01/report.json'),
        prior_unstarted_diagnostic_sha256=sha256(SSD / 'posthoc-prompt-parity-01/report.json'))

    def save():
        write_json(out / 'report.json', record)

    save()
    started = time.monotonic()
    try:
        require(len(lock['cases']) == 3, 'E_PROTOCOL', 'Use exactly the original eligible family set')
        gate = SSD / 'generated-portable-checks-02/report.json'
        terminal = ('passed_docker_standalone_only', 'no_new_eligible_components', 'incomplete', 'blocked')
        while not gate.is_file() or read_json(gate).get('status') not in terminal:
            require(time.monotonic() - started < 5 * 86400, 'E_UPSTREAM_TIMEOUT', 'Bounded five-day prerequisite wait expired')
            time.sleep(10)
        record['gate_sha256'] = sha256(gate)
        destination = SSD / 'posthoc-prompt-parity-comparison-02'
        destination.mkdir(exist_ok=False)
        for row in record['attempts']:
            wait_started = time.monotonic()
            while True:
                try:
                    idle()
                    require(shutil.disk_usage(ROOT).free > 12 * 1024**3, 'E_HOST_STORAGE', 'Internal staging and delivery require 12 GiB headroom')
                    break
                except Exception as exc:
                    if getattr(exc, 'code', '') not in ('E_HOST_STORAGE', 'E_ACTIVE_JOB'):
                        raise
                    require(time.monotonic() - wait_started < 43200, 'E_HOST_TIMEOUT', 'Bounded pre-attempt host wait expired')
                    time.sleep(10)
            require(sha256(primary_path) == primary_hash, 'E_FROZEN', 'Primary lock changed')
            require(sha256(lock_path) == record['lock_sha256'], 'E_FROZEN', 'Diagnostic lock changed')
            verify_files(lock['files'])
            row['host_wait_seconds'] = time.monotonic() - wait_started
            attempt = destination / (row['case'] + '__generic_explicit_protocol')
            row.update(status='running', output=str(attempt), started_utc=datetime.now(timezone.utc).isoformat())
            record.update(status='running')
            record['actual_generation_attempts'] += 1
            save()
            tick = time.monotonic()
            with process.runtime_session():
                supervision = supervise(lock_path, row['case'], 'generic_agent', attempt)
                row['supervision'] = supervision['status']
                verdict = attempt.parent / (attempt.name + '.external-judge.json')
                result = judge(lock_path, row['case'], attempt, verdict)
                row.update(status=result['status'], external_judge=str(verdict), external_judge_sha256=sha256(verdict),
                    fidelity=result['fidelity'], budget_compliant=result['budget_compliant'])
            row['elapsed_seconds_including_external_judge'] = time.monotonic() - tick
            save()
            print(row['case'], row['status'], flush=True)
        record['status'] = 'completed_posthoc_attempts_inspect_outcomes'
    except Exception as exc:
        record.update(status='interrupted_incomplete', code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
    record.update(ended_utc=datetime.now(timezone.utc).isoformat(), elapsed_seconds_including_wait=time.monotonic() - started)
    save()
    print(record['status'], flush=True)


if __name__ == '__main__':
    main()
