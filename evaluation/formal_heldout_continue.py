"""Continue only unstarted rows of an interrupted frozen experiment.

Previously launched successes and failures are carried forward verbatim, with
their original receipts. This is a host-scheduling continuation, not a retry or
a new denominator. Scientific workers, budgets, requests and judges are frozen.
"""
import copy
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from evaluation.experiment_supervisor import supervise
from evaluation.experiment_judge import judge
from evaluation.formal_serial_recovery_v3 import idle

SSD = ROOT / 'artifacts/formal-recovery-20261126'
STUDY = Path('D:/BioPack/formal-study-20261125')


def continuation_rows(previous, lock):
    require(previous['status'] == 'interrupted_incomplete', 'E_CONTINUATION', 'Only an interrupted batch can be continued')
    planned = [(r['case'], r['arm']) for r in lock['execution_order']]
    rows = previous['attempts']
    require([(r['case'], r['arm']) for r in rows] == planned and len(set(planned)) == len(planned),
            'E_CONTINUATION', 'Original order and denominator must be preserved')
    for row in rows:
        require(row['status'] in ('passed', 'failed', 'not_run', 'blocked_prerequisite'),
                'E_CONTINUATION', 'Active or indeterminate attempts need investigation, not automatic retry')
        if row['status'] == 'not_run':
            require(not any(k in row for k in ('output', 'started_utc', 'external_judge')),
                    'E_CONTINUATION', 'An already launched row cannot be relabelled as unstarted')
        elif row['status'] in ('passed', 'failed'):
            require(bool(row.get('output')) and bool(row.get('external_judge_sha256')),
                    'E_CONTINUATION', 'Every completed row must retain external evidence')
    return copy.deepcopy(rows)


def utc():
    return datetime.now(timezone.utc).isoformat()


def main():
    out = SSD / 'heldout-batch-plan-04'
    out.mkdir(exist_ok=False)
    prior = SSD / 'heldout-batch-plan-03/batch.json'
    previous = read_json(prior)
    lock_path = Path(previous['lock'])
    require(sha256(lock_path) == previous['lock_sha256'], 'E_FROZEN', 'Original experiment lock changed')
    lock = read_json(lock_path)
    rows = continuation_rows(previous, lock)
    carried = [copy.deepcopy(r) for r in rows if r['status'] != 'not_run']
    files = {str(p): sha256(p) for p in (Path(__file__), prior, lock_path,
             ROOT / 'evaluation/formal_serial_recovery_v3.py')}
    for row in carried:
        if row.get('external_judge_sha256'):
            require(sha256(row['external_judge']) == row['external_judge_sha256'], 'E_FROZEN', 'Original judgment changed')
            files[row['external_judge']] = row['external_judge_sha256']
    record = dict(status='waiting_for_existing_recovery_queues', created_utc=utc(), files=files,
        lock=str(lock_path), lock_sha256=sha256(lock_path), attempts=rows,
        planned_families=previous['planned_families'], planned_rows=previous['planned_rows'],
        eligible_families=previous['eligible_families'], actual_generation_attempts=previous['actual_generation_attempts'],
        carried_generation_attempts=previous['actual_generation_attempts'], new_generation_attempts=0,
        continuation_of=str(prior), continuation_of_sha256=sha256(prior), carried_rows=carried,
        heldout_generation_started=False, human_baseline='not_run_waiting_real_operators',
        independent_labels='pending_real_reviewer', monetary_cost=None,
        manual_intervention='New scheduling driver after host-storage stop; no edits or retries of any previously launched trial',
        changed_scientific_code=False, changed_budgets=False, changed_judges=False,
        resource_waits=[], reporting='Four families, 12 planned rows; previous attempts are not counted twice')

    def save():
        write_json(out / 'batch.json', record)

    def wait_ready():
        # The same reserve thresholds apply. Waiting happens before the original
        # per-attempt clock; it never extends an already started trial's budget.
        start = time.monotonic()
        event = None
        while True:
            try:
                idle()
                require(shutil.disk_usage('D:/').free > 20 * 1024**3, 'E_HOST_STORAGE', 'Data volume reserve insufficient')
                if event is not None:
                    event.update(ended_utc=utc(), elapsed_seconds=time.monotonic() - start)
                    save()
                return
            except Exception as exc:
                if getattr(exc, 'code', '') not in ('E_HOST_STORAGE', 'E_ACTIVE_JOB'):
                    raise
                require(time.monotonic() - start < 43200, 'E_HOST_TIMEOUT', 'Bounded 12-hour host wait expired')
                if event is None:
                    event = dict(started_utc=utc(), code=exc.code, message=str(exc), before_any_trial_start=True)
                    record['resource_waits'].append(event)
                event.update(last_checked_utc=utc(), free_bytes={d: shutil.disk_usage(d + ':/').free for d in ('C', 'D', 'E')})
                save()
                time.sleep(10)

    save()
    start = time.monotonic()
    try:
        gate = SSD / 'generated-portable-checks-01/report.json'
        while not gate.is_file() or read_json(gate).get('status') not in ('passed_docker_standalone_only', 'incomplete', 'blocked'):
            require(time.monotonic() - start < 5 * 86400, 'E_UPSTREAM_TIMEOUT', 'Bounded five-day prerequisite wait expired')
            time.sleep(10)
        record['gate_sha256'] = sha256(gate)
        verify_files(files)
        verify_files(lock['files'])
        destination = STUDY / 'heldout-comparison-02'
        destination.mkdir(exist_ok=False)
        for row in record['attempts']:
            if row['status'] != 'not_run':
                continue
            record['status'] = 'waiting_for_host_before_next_unstarted_trial'
            save()
            wait_ready()
            verify_files(files)
            verify_files(lock['files'])
            name = row['case'] + '__' + row['arm']
            attempt = destination / name
            require(not attempt.exists(), 'E_CONTINUATION', 'Continuation output must be new')
            record.update(status='running', heldout_generation_started=True)
            record['actual_generation_attempts'] += 1
            record['new_generation_attempts'] += 1
            row.update(status='running', started_utc=utc(), output=str(attempt))
            save()
            tick = time.monotonic()
            with process.runtime_session():
                supervision = supervise(lock_path, row['case'], row['arm'], attempt)
                row['supervision'] = supervision['status']
                verdict = destination / (name + '.external-judge.json')
                try:
                    result = judge(lock_path, row['case'], attempt, verdict)
                    row.update(status=result['status'], external_judge=str(verdict), external_judge_sha256=sha256(verdict),
                               fidelity=result['fidelity'], budget_compliant=result['budget_compliant'])
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc, 'code', 'E_JUDGE'), error=str(exc), external_judge='not_completed')
                    if row['code'] == 'E_FROZEN':
                        raise
            row['elapsed_seconds_including_external_judging'] = time.monotonic() - tick
            save()
            print(name, row['status'], flush=True)
        require([r for r in record['attempts'] if (r['case'], r['arm']) in
                 {(x['case'], x['arm']) for x in carried}] == carried,
                'E_CONTINUATION', 'Carried evidence must remain verbatim')
        verify_files(files)
        verify_files(lock['files'])
        record.update(status='completed_eligible_attempts_and_recorded_blocked_rows',
            successful_attempts=sum(r['status'] == 'passed' for r in rows),
            blocked_denominator=sum(r['status'] == 'blocked_prerequisite' for r in rows))
    except Exception as exc:
        record.update(status='interrupted_incomplete', code=getattr(exc, 'code', 'E_BATCH'), error=str(exc))
    record.update(ended_utc=utc(), elapsed_seconds_including_wait=time.monotonic() - start)
    save()
    print(record['status'], flush=True)


if __name__ == '__main__':
    main()
