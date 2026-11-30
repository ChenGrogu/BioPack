"""Run only the standalone check never launched because of host disk reserve."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from biopack.validation import validate_inputs, validate_output
from evaluation.atac_compare import compare
from evaluation.formal_portable_launcher_checks_v2 import stop_owned
from evaluation.formal_serial_recovery_v3 import idle

SSD = ROOT / 'artifacts/formal-recovery-20261126'
STUDY = Path('D:/BioPack/formal-study-20261125')


def main():
    out = SSD / 'portable-launcher-checks-03'
    out.mkdir(exist_ok=False)
    previous_path = SSD / 'portable-launcher-checks-02/report.json'
    previous = read_json(previous_path)
    passed = [r for r in previous['runs'] if r['status'] == 'passed']
    remaining = [r for r in previous['runs'] if r['status'] != 'passed']
    require(len(passed) == 5 and len(remaining) == 1, 'E_PROTOCOL', 'Unexpected prior coverage')
    old = remaining[0]
    require(old['method'] == 'snapatac2-spectral-binary' and old['code'] == 'E_HOST_STORAGE'
            and not any(k in old for k in ('output', 'returncode', 'bundle_sha256')),
            'E_PROTOCOL', 'Only the host-blocked, never-launched row can be continued here')
    files = dict(previous['files'])
    for p in [previous_path, Path(__file__), ROOT / 'evaluation/formal_portable_launcher_checks_v2.py']:
        files[str(p)] = sha256(p)
    report = dict(status='waiting_for_current_machine_studies', files=files,
        started_utc=datetime.now(timezone.utc).isoformat(), carried_runs=passed, runs=[],
        planned_new_analyses=1, completed_original_checks_carried=5,
        original_failed_row=old, previous_report_sha256=sha256(previous_path),
        original_references='Unchanged references and tolerances; no new native fit',
        new_datasets=0, scientific_adapter_modified=False,
        singularity_standalone='not_run_native_executable_unavailable', apptainer_standalone='not_run')
    def save():
        write_json(out / 'report.json', report)
    save()
    started = time.monotonic()
    try:
        gate = SSD / 'multivi-first-step-diagnostics-01/report.json'
        while not gate.is_file() or read_json(gate).get('status') not in (
                'first_step_diagnostics_complete', 'incomplete_diagnostics', 'blocked_diagnostics'):
            require(time.monotonic() - started < 5 * 86400, 'E_UPSTREAM_TIMEOUT', 'Bounded prerequisite wait expired')
            time.sleep(10)
        report['gate_sha256'] = sha256(gate)
        waited = time.monotonic()
        while True:
            try:
                idle()
                break
            except Exception as exc:
                if getattr(exc, 'code', '') not in ('E_HOST_STORAGE', 'E_ACTIVE_JOB'):
                    raise
                require(time.monotonic() - waited < 43200, 'E_HOST_TIMEOUT', 'Bounded host wait expired')
                time.sleep(10)
        verify_files(files)
        lock = read_json(STUDY / 'atac-binary-selection-01/lock.json')
        dataset = lock['datasets'][0]
        method = next(m for m in lock['methods'] if m['id'] == old['method'])
        verify_files(dataset['files'])
        request_path = Path(dataset['request'])
        require(sha256(request_path) == old['request_sha256'], 'E_FROZEN', 'Original standalone request changed')
        request = read_json(request_path)
        delivery = STUDY / 'portable-initial-methods-01'
        index = read_json(delivery / 'delivery-index.json')
        candidates = [(delivery / g['folder'] / m['bundle'], m['sha256'])
                      for g in index['groups'] for m in g['methods'] if m['tool_id'] == method['id']]
        require(len(candidates) == 1, 'E_BUNDLE', 'Exactly one unchanged delivered bundle required')
        bundle, expected = candidates[0]
        require(sha256(bundle) == expected
                and sha256(bundle.parent / 'run.py') == files[str(ROOT / 'biopack/standalone.py')],
                'E_FROZEN', 'Bundle or standalone program changed')
        target = out / method['id']
        temporary = ROOT / '.runtime/portable-launcher-temp-03' / method['id']
        temporary.mkdir(parents=True, exist_ok=False)
        row = dict(method=method['id'], dataset=dataset['id'], runtime='docker', status='running',
            request_sha256=sha256(request_path), bundle_sha256=expected, output=str(target))
        report['runs'].append(row)
        report['status'] = 'running'
        save()
        with process.runtime_session():
            distribution = process.wsl_distribution()
            require(distribution, 'E_RUNTIME', 'Dedicated WSL transport is required')
            command = ['wsl.exe', '--distribution', distribution, '--user', 'biopack', '--exec', 'env',
                'TMPDIR=' + process.linux_path(str(temporary)), 'python3',
                process.linux_path(str(bundle.parent / 'run.py')), '--bundle', process.linux_path(str(bundle)),
                '--request', process.linux_path(str(request_path)), '--output', process.linux_path(str(target)),
                '--runtime', 'docker']
            tick = time.monotonic()
            with (out / 'launcher.log').open('wb') as log:
                child = process.Popen(command, stdout=log, stderr=process.STDOUT)
                try:
                    rc = child.wait(timeout=request['execution']['timeout_seconds'] + 120)
                except process.TimeoutExpired:
                    child.kill()
                    child.wait()
                    row['cleanup'] = stop_owned(temporary)
                    raise
            row.update(returncode=rc, elapsed_seconds=time.monotonic() - tick)
            result = read_json(target / 'result.json')
            require(rc == 0 and result['status'] == 'passed', 'E_EXECUTION', 'Standalone analysis failed')
            _, data = validate_inputs(request, request_path.parent)
            validate_output(request, data, result['outputs']['core'], target)
            reference = STUDY / 'atac-binary-references-01' / dataset['id'] / method['id']
            row.update(status='passed', comparison=compare(target, reference), result_sha256=sha256(target / 'result.json'))
        verify_files(files)
        report.update(status='passed_remaining_docker_standalone_only', combined_methods_passed=6,
            new_analysis_count=1, carried_analysis_count=5)
    except Exception as exc:
        report.update(status='incomplete', code=getattr(exc, 'code', 'E_LAUNCHER'), error=str(exc))
        if report['runs'] and report['runs'][-1]['status'] == 'running':
            report['runs'][-1].update(status='failed', code=report['code'], error=report['error'])
    report['ended_utc'] = datetime.now(timezone.utc).isoformat()
    save()
    print(report['status'], flush=True)


if __name__ == '__main__':
    main()
