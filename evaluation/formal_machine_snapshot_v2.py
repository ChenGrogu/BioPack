"""Evidence snapshot after the current finite machine queues, never final acceptance."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files

SSD = ROOT / 'artifacts/formal-recovery-20261126'


def main():
    out = SSD / 'machine-terminal-snapshot-02'
    out.mkdir(exist_ok=False)
    files = {str(p): sha256(p) for p in [Path(__file__),
        ROOT / 'evaluation/formal_heldout_summary.py', ROOT / 'evaluation/formal_failure_ledger.py',
        ROOT / 'evaluation/formal_publication_evidence_v2.py']}
    record = dict(status='waiting_for_current_machine_queues', started_utc=datetime.now(timezone.utc).isoformat(),
        files=files, new_scientific_fits=0, primary_verdicts_changed=False, publication_complete=False,
        human_controls='not_run_waiting_real_operators', independent_review='pending_real_reviewer',
        note='Terminal may mean failed or blocked. This is a read-only snapshot, not a claim that all requested work passed.')
    write_json(out / 'report.json', record)
    start = time.monotonic()
    try:
        gate = SSD / 'generated-portable-checks-02/report.json'
        while not gate.is_file() or read_json(gate).get('status') not in (
                'passed_docker_standalone_only', 'no_new_eligible_components', 'incomplete', 'blocked'):
            require(time.monotonic() - start < 5 * 86400, 'E_UPSTREAM_TIMEOUT', 'Bounded five-day wait expired')
            time.sleep(10)
        verify_files(files)
        from evaluation.formal_heldout_summary import collect as summarize
        from evaluation.formal_failure_ledger import collect as failures
        from evaluation.formal_publication_evidence_v2 import collect
        # Plotting and visual review are deliberately separate from evidence
        # capture. A terminal report alone cannot produce a submission-ready figure.
        batch = SSD / 'heldout-batch-plan-04/batch.json'
        groups = summarize(batch, SSD / 'heldout-feasibility-policy-01/policy.json', SSD / 'heldout-summary-machine-terminal-02')
        failure = failures(batch, SSD / 'formal-failure-ledger-02')
        evidence = collect(SSD / 'publication-evidence-machine-terminal-02')
        record.update(status='captured_current_machine_reports_not_final_acceptance',
            gate_sha256=sha256(gate), formal_batch_sha256=sha256(batch), arm_denominators=groups,
            failure_ledger_sha256=sha256(SSD / 'formal-failure-ledger-02/report.json'),
            evidence_sha256=sha256(SSD / 'publication-evidence-machine-terminal-02/evidence.json'),
            formal_rows=len(failure['rows']), figure_generation='not_run_waiting_visual_review',
            outstanding_development_failures='Inspect individual reports, including MultiVI and full BAM recovery; none automatically reclassified')
    except Exception as exc:
        record.update(status='blocked_reporting', code=getattr(exc, 'code', 'E_REPORT'), error=str(exc))
    record.update(ended_utc=datetime.now(timezone.utc).isoformat(), elapsed_seconds_including_wait=time.monotonic() - start)
    write_json(out / 'report.json', record)
    print(record['status'], flush=True)


if __name__ == '__main__':
    main()
