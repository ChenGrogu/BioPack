"""Inspect retained outputs after a failed worker finalization; never rejudge its pass."""
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from biopack.validation import validate_inputs, validate_output
from evaluation.macs3_compare import compare


def main():
    study = Path('D:/BioPack/formal-study-20261125')
    trial = study / 'heldout-comparison-02/macs3__no_internal_semantic_checks'
    lock_path = study / 'heldout-selection-01/lock.json'
    out = ROOT / 'artifacts/formal-recovery-20261126/macs3-retained-output-audit-01'
    out.mkdir(exist_ok=False)
    lock = read_json(lock_path)
    state = read_json(trial / 'state.json')
    verdict = trial.with_suffix('.external-judge.json')
    supervisor = trial.with_suffix('.supervisor.json')
    files = {str(p): sha256(p) for p in [lock_path, trial / 'state.json', verdict,
        supervisor, ROOT / 'evaluation/macs3_compare.py', Path(__file__)]}
    require(read_json(verdict)['status'] == 'failed'
            and read_json(supervisor)['returncode'] == 120,
            'E_PREREQUISITE', 'This diagnostic is bound to the preserved worker-exit failure')
    case = next(c for c in lock['cases'] if c['id'] == 'macs3')
    require(case['comparator']['entrypoint'] == 'macs3_compare:compare',
            'E_PROTOCOL', 'Use the original frozen comparator')
    protocol = dict(files=files, primary_verdict='failed', primary_verdict_changed=False,
        new_scientific_fits=0, additional_model_calls=0, version_probe='not_run',
        interpretation='Read-only output/content/native-reference audit after failed controller exit. '
                       'No supervisor bypass, edited receipt, complete-delivery pass or new execution.')
    write_json(out / 'protocol.json', protocol)
    report = dict(status='running_readonly_audit', started_utc=datetime.now(timezone.utc).isoformat(),
        protocol_sha256=sha256(out / 'protocol.json'), runs=[], **protocol)
    write_json(out / 'report.json', report)
    try:
        verify_files(lock['files'])
        winner = state['attempts'][state['winning_attempt']]
        for runtime, tests in [('docker', winner['tests']), ('singularity-helper', state['sif_tests'])]:
            require(len(tests) == 2, 'E_PROTOCOL', 'Two retained full-input outputs required')
            for i, test in enumerate(tests):
                request = Path(case['requests'][i])
                destination = Path(test['output'])
                row = dict(runtime=runtime, request=str(request), request_sha256=sha256(request),
                    output=str(destination), status='failed')
                report['runs'].append(row)
                try:
                    require(test['request_sha256'] == row['request_sha256'], 'E_FROZEN', 'Request changed')
                    req = read_json(request)
                    _, loaded = validate_inputs(req, request.parent)
                    result = read_json(destination / 'result.json')
                    require(test['status'] == result['status'] == 'passed', 'E_EXECUTION', 'Missing completed output')
                    validate_output(req, loaded, result['outputs']['core'], destination)
                    del loaded
                    row.update(comparison=compare(destination, case['references'][i]['path']),
                        result_sha256=sha256(destination / 'result.json'),
                        core_sha256=sha256(destination / result['outputs']['core']['path']),
                        reference_files=case['references'][i]['files'], status='passed_output_audit')
                except Exception as exc:
                    row.update(code=getattr(exc, 'code', 'E_AUDIT'), error=str(exc))
                write_json(out / 'report.json', report)
        verify_files(files)
        report['status'] = ('passed_retained_output_audit_only' if len(report['runs']) == 4
            and all(r['status'] == 'passed_output_audit' for r in report['runs']) else 'failed_output_audit')
    except Exception as exc:
        report.update(status='failed_audit', code=getattr(exc, 'code', 'E_AUDIT'), error=str(exc))
    report['ended_utc'] = datetime.now(timezone.utc).isoformat()
    write_json(out / 'report.json', report)
    print(report['status'])


if __name__ == '__main__':
    main()
