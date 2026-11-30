"""Check accepted generated deliveries with their unchanged standalone runner."""
import importlib
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from biopack.validation import validate_inputs, validate_output
from evaluation.experiment_judge import native_bulk
from evaluation.formal_generated_delivery_v2 import deliver
from evaluation.formal_portable_launcher_checks import stop_owned
from evaluation.formal_serial_recovery_v3 import idle

SSD = ROOT / 'artifacts/formal-recovery-20261126'
STUDY = Path('D:/BioPack/formal-study-20261125')


def main():
    out = SSD / 'generated-portable-checks-02'
    out.mkdir(exist_ok=False)
    names = ('formal_generated_delivery_v2.py', 'formal_portable_launcher_checks.py',
             'experiment_judge.py', 'macs3_compare.py', 'scpred_compare.py', 'pycistopic_compare.py')
    files = {str(ROOT / 'evaluation' / name): sha256(ROOT / 'evaluation' / name) for name in names}
    files[str(ROOT / 'biopack/standalone.py')] = sha256(ROOT / 'biopack/standalone.py')
    report = dict(status='waiting_for_existing_recoveries', runs=[], driver_sha256=sha256(__file__),
        frozen_files=files, new_model_calls=0, new_builds=0, new_independent_original_fits=0,
        selection='Only externally accepted, unmodified Full-arm components; first complete formal input per method',
        singularity_standalone='not_run_native_executable_unavailable', apptainer_standalone='not_run',
        claim='Additional delivery usability check, not another independent method or automatic packaging trial')

    def save():
        write_json(out / 'report.json', report)

    save()
    start = time.monotonic()
    try:
        gate = SSD / 'bulk-atac-complete-recovery-03/report.json'
        while not gate.is_file() or read_json(gate).get('status') not in ('passed', 'incomplete', 'blocked'):
            require(time.monotonic() - start < 5 * 86400, 'E_UPSTREAM_TIMEOUT', 'Bounded five-day wait expired')
            time.sleep(10)
        batch = read_json(SSD / 'heldout-batch-plan-04/batch.json')
        require(batch['status'] in ('completed_eligible_attempts_and_recorded_blocked_rows', 'interrupted_incomplete'),
                'E_PREREQUISITE', 'Formal batch must be terminal')
        lock = read_json(batch['lock'])
        accepted = [r for r in batch['attempts'] if r['arm'] == 'full' and r['status'] == 'passed']
        previous_path = SSD / 'generated-portable-checks-01/report.json'
        previous = read_json(previous_path)
        prior_rows = {r['case']: r for r in previous['runs'] if r['status'] == 'passed'}
        report['prior_report_sha256'] = sha256(previous_path)
        report['prior_passes_reused'] = []
        pending = []
        for trial in accepted:
            old = prior_rows.get(trial['case'])
            if old:
                case = next(c for c in lock['cases'] if c['id'] == trial['case'])
                require(sha256(case['requests'][0]) == old['request_sha256'], 'E_FROZEN', 'Previously checked request differs')
                require(sha256(old['bundle']) == old['bundle_sha256'], 'E_FROZEN', 'Previously checked bundle changed')
                require(sha256(Path(old['output'])/'result.json') == old['result_sha256'], 'E_FROZEN', 'Previous standalone result changed')
                require(read_json(old['bundle'])['image_id'] == read_json(Path(trial['output'])/'state.json')['image_id'], 'E_IMAGE', 'Prior bundle is not this accepted image')
                report['prior_passes_reused'].append(dict(case=trial['case'], report=str(previous_path), output=old['output'], new_fit=False))
            else:
                pending.append(trial)
        accepted = pending
        report.update(status='running', planned=len(accepted), gate_sha256=sha256(gate))
        save()
        with process.runtime_session():
            for trial in accepted:
                row = dict(case=trial['case'], status='running', runtime='docker')
                report['runs'].append(row)
                save()
                try:
                    idle()
                    verify_files(files)
                    directory = STUDY / ('portable-generated-' + trial['case'] + '-01')
                    if not directory.exists():
                        result = deliver(trial['case'], directory, SSD / 'heldout-batch-plan-04/batch.json')
                        write_json(directory / 'preparation.json', result)
                    bundle = directory / 'bundle.json'
                    info = read_json(bundle)
                    require(info['image_id'] == read_json(Path(trial['output']) / 'state.json')['image_id'], 'E_IMAGE', 'Delivery image mismatch')
                    require(sha256(directory / 'run.py') == files[str(ROOT / 'biopack/standalone.py')], 'E_FROZEN', 'Runner changed')
                    case = next(c for c in lock['cases'] if c['id'] == trial['case'])
                    request_path = Path(case['requests'][0])
                    request = read_json(request_path)
                    require(all(not Path(d['path']).is_absolute() and '\\' not in d['path'] for d in request['inputs'].values()),
                            'E_PATH', 'Original request must be portable')
                    target = out / trial['case']
                    temporary = ROOT / '.runtime/generated-portable-checks-02' / trial['case']
                    temporary.mkdir(parents=True, exist_ok=False)
                    command = ['wsl.exe', '--distribution', process.wsl_distribution(), '--user', 'biopack', '--exec', 'env',
                        'TMPDIR=' + process.linux_path(str(temporary)), 'python3', process.linux_path(str(directory / 'run.py')),
                        '--bundle', process.linux_path(str(bundle)), '--request', process.linux_path(str(request_path)),
                        '--output', process.linux_path(str(target)), '--runtime', 'docker']
                    row.update(bundle=str(bundle), bundle_sha256=sha256(bundle), runner_sha256=sha256(directory / 'run.py'),
                               request=str(request_path), request_sha256=sha256(request_path), output=str(target), command=command)
                    save()
                    tick = time.monotonic()
                    with (out / (trial['case'] + '.launcher.log')).open('wb') as log:
                        child = process.Popen(command, stdout=log, stderr=process.STDOUT)
                        try:
                            code = child.wait(timeout=request['execution']['timeout_seconds'] + 180)
                        except process.TimeoutExpired:
                            child.kill()
                            child.wait()
                            row['cleanup'] = stop_owned(temporary)
                            raise
                    row.update(returncode=code, elapsed_seconds=time.monotonic() - tick)
                    result = read_json(target / 'result.json')
                    require(code == 0 and result['status'] == 'passed', 'E_EXECUTION', 'Standalone analysis failed')
                    _, data = validate_inputs(request, request_path.parent)
                    validate_output(request, data, result['outputs']['core'], target)
                    del data
                    reference = case['references'][0]
                    verify_files(reference['files'])
                    comparator = case['comparator']
                    if comparator['kind'] == 'native_bulk':
                        comparison = native_bulk(target, reference['path'], comparator['columns'])
                    else:
                        module, name = comparator['entrypoint'].split(':')
                        comparison = getattr(importlib.import_module(module), name)(target, reference['path'])
                    row.update(status='passed', comparison=comparison, result_sha256=sha256(target / 'result.json'))
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc, 'code', 'E_LAUNCHER'), error=str(exc))
                save()
                print(trial['case'], row['status'], flush=True)
        report['status'] = ('passed_docker_standalone_only' if accepted and all(r['status'] == 'passed' for r in report['runs'])
                            else 'no_new_eligible_components' if not accepted else 'incomplete')
    except Exception as exc:
        report.update(status='blocked', code=getattr(exc, 'code', 'E_LAUNCHER'), error=str(exc))
    report['elapsed_seconds_including_wait'] = time.monotonic() - start
    save()
    print(report['status'], flush=True)


if __name__ == '__main__':
    main()
