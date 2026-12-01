"""Add a retrospective receipt without altering a failed worker's original files."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('D:/BioPack/gpb-capability-study-20261130/wnn-attempt-01')

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    supervisor = json.loads((BASE/'supervisor.json').read_text(encoding='utf8'))
    stderr = (BASE/'stderr.log').read_text(encoding='utf8')
    worker = ROOT/'evaluation/run_remaining_capability_20261130.py'
    assert sha(worker) == supervisor['worker_sha256']
    assert supervisor['returncode'] == 1 and not (BASE/'report.json').exists()
    assert 'verify_files(lock' in stderr and 'Changed or missing frozen file:' in stderr
    assert not (BASE/'package').exists()
    record = dict(status='failed', family='wnn', code='E_FROZEN',
        attempt_type='development_pre_report_failure_audit',
        audited_utc=datetime.now(timezone.utc).isoformat(),
        original_report_exists=False, source_submission='not_run',
        phase='initial_frozen_file_verification_before_source_submission',
        error='Frozen worker verification rejected its recorded file before the initial report or source packaging was created.',
        worker_returncode=1, source_to_validated_delivery_seconds=None,
        started_utc=None, ended_utc=None, elapsed_seconds=None, monetary_cost=None,
        automatic_unseen_method_claim=False,
        evidence={str(p):sha(p) for p in (BASE/'supervisor.json',BASE/'stderr.log',BASE/'stdout.log',worker)},
        evidence_limit='Retrospective audit of immutable logs and matching worker bytes; original timestamps and duration were not recorded and are not inferred from file modification times.',
        audit_script_sha256=sha(__file__))
    with (BASE/'report-derived-20261130.json').open('x',encoding='utf8') as stream:
        json.dump(record,stream,indent=2);stream.write('\n')
    print(record['status'],record['code'],record['phase'])

if __name__ == '__main__': main()
