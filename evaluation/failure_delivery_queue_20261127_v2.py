"""Finish usable bundles and register only externally accepted recovery methods."""
import importlib
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from biopack.validation import validate_inputs, validate_output
from biopack.packaging.environments import probe
from biopack.registry import register_bundle
from evaluation.experiment_judge import native_bulk
from evaluation.formal_portable_launcher_checks import stop_owned
from evaluation.formal_serial_recovery_v3 import idle
from evaluation.failure_recovery_delivery import deliver

OUT = ROOT / 'artifacts/failure-completion-20261127'
TARGET = Path('D:/BioPack/failure-completion-20261127/portable-recovered-01')


def main():
    out = OUT / 'portable-delivery-02'; out.mkdir(exist_ok=False)
    source = OUT / 'full-replay-01/report.json'
    record = dict(status='waiting_for_diagnostics', runs=[], new_model_calls=0, new_builds=0,
                  primary_scores_changed=False, heldout=False, human_measurements=0)
    frozen = {str(p): sha256(p) for p in [Path(__file__), ROOT / 'evaluation/failure_recovery_delivery.py',
              ROOT / 'biopack/standalone.py', ROOT / 'evaluation/experiment_judge.py', ROOT / 'evaluation/scpred_compare.py']}
    write_json(out / 'protocol.json', dict(files=frozen, planned_methods=['limma_voom', 'scpred'],
        eligibility='External Full development acceptance with unchanged native comparison; failures not registered',
        added_execution='First complete original input per accepted method, independent Linux standalone Docker launcher',
        target=str(TARGET), direct_hpc='not_run', apptainer='not_run'))
    def save(): write_json(out / 'report.json', record)
    save(); tick = time.monotonic()
    try:
        gate = OUT / 'diagnostic-queue-01/report.json'
        while not gate.exists() or read_json(gate)['status'] in ('waiting_for_packaging', 'running'):
            require(time.monotonic() - tick < 43200, 'E_WAIT_TIMEOUT', 'Bounded wait expired')
            time.sleep(10)
        report = read_json(source)
        require(report['status'] == 'completed_development_replays', 'E_PREREQUISITE', 'Packaging report incomplete')
        lock = read_json(OUT / 'full-replay-01/lock.json')
        record.update(status='running', source_report_sha256=sha256(source), diagnostic_gate_sha256=sha256(gate))
        save()
        registry_path = Path.home() / '.biopack/bundles.json'
        old_registry = read_json(registry_path)
        write_json(out / 'registry-before.json', old_registry)
        prior_bundles = {row['bundle'] for row in old_registry.get('history', []) + old_registry['tools'] if row.get('bundle')}
        with process.runtime_session():
            for trial in report['attempts']:
                row = dict(case=trial['case'], status='not_run'); record['runs'].append(row); save()
                if trial['status'] != 'passed':
                    row.update(status='blocked', reason='External development acceptance failed'); save(); continue
                try:
                    idle(); verify_files(frozen)
                    directory = TARGET / trial['case']
                    bundle_path = deliver(trial['case'], directory, source)
                    info = read_json(bundle_path)
                    inventory = probe(info['image_id'])
                    write_json(directory / 'software-inventory.json', inventory)
                    info.update(software_inventory=inventory,
                        build_target=dict(os='linux', architecture='amd64', device='cpu',
                                          python_environment=inventory['python_environment']))
                    write_json(bundle_path, info)
                    case = next(c for c in lock['cases'] if c['id'] == trial['case'])
                    request_path = Path(case['requests'][0]); request = read_json(request_path)
                    require(all(not Path(d['path']).is_absolute() and '\\' not in d['path'] for d in request['inputs'].values()),
                            'E_PATH', 'Independent Linux launcher requires portable original paths')
                    target = out / trial['case']
                    temporary = ROOT / '.runtime/failure-portable-20261127' / trial['case']
                    temporary.mkdir(parents=True, exist_ok=False)
                    cmd = ['wsl.exe', '--distribution', process.wsl_distribution(), '--user', 'biopack', '--exec', 'env',
                        'TMPDIR=' + process.linux_path(str(temporary)), 'python3', process.linux_path(str(directory / 'run.py')),
                        '--bundle', process.linux_path(str(bundle_path)), '--request', process.linux_path(str(request_path)),
                        '--output', process.linux_path(str(target)), '--runtime', 'docker']
                    row.update(status='running', bundle=str(bundle_path), tested_bundle_sha256=sha256(bundle_path),
                        runner_sha256=sha256(directory / 'run.py'), request=str(request_path), request_sha256=sha256(request_path),
                        output=str(target), command=cmd)
                    save(); started = time.monotonic()
                    with (out / (trial['case'] + '.launcher.log')).open('wb') as log:
                        child = process.Popen(cmd, stdout=log, stderr=process.STDOUT)
                        try: rc = child.wait(timeout=request['execution']['timeout_seconds'] + 180)
                        except process.TimeoutExpired:
                            child.kill(); child.wait(); row['cleanup'] = stop_owned(temporary); raise
                    result = read_json(target / 'result.json')
                    require(rc == 0 and result['status'] == 'passed', 'E_EXECUTION', 'Standalone analysis failed')
                    _, loaded = validate_inputs(request, request_path.parent)
                    validate_output(request, loaded, result['outputs']['core'], target); del loaded
                    reference = case['references'][0]; verify_files(reference['files'])
                    comparator = case['comparator']
                    if comparator['kind'] == 'native_bulk': comparison = native_bulk(target, reference['path'], comparator['columns'])
                    else:
                        module, name = comparator['entrypoint'].split(':')
                        comparison = getattr(importlib.import_module(module), name)(target, reference['path'])
                    row.update(status='passed', returncode=rc, comparison=comparison, elapsed_seconds=time.monotonic() - started,
                               result_sha256=sha256(target / 'result.json'))
                    write_json(directory / 'evidence/standalone.json', row)
                    # Metadata update only, tested image/adapter/request bytes unchanged.
                    info['validation']['standalone_launcher'] = 'passed'
                    info['tool']['runtime_validation'] = {k: info['validation'][k] for k in ('docker', 'singularity', 'apptainer')}
                    info['tool']['status'] = 'adapted_with_recorded_validation'
                    info['standalone_receipt'] = dict(path='evidence/standalone.json', sha256=sha256(directory / 'evidence/standalone.json'),
                        tested_bundle_sha256=row['tested_bundle_sha256'], metadata_only_update=True)
                    write_json(bundle_path, info)
                    # Keep inventory consistent after adding measured inventory and launcher status.
                    delivery = read_json(directory / 'delivery.json')
                    delivery['bundle_sha256'] = sha256(bundle_path)
                    delivery['files'].append(dict(role='software_inventory', path='software-inventory.json',
                                                  sha256=sha256(directory / 'software-inventory.json')))
                    delivery['launcher_validation'] = 'evidence/standalone.json'
                    write_json(directory / 'delivery.json', delivery)
                    row['registration'] = register_bundle(bundle_path)
                    row['bundle_sha256'] = sha256(bundle_path)
                    write_json(directory / 'checksums.json', {p.relative_to(directory).as_posix(): sha256(p)
                        for p in directory.rglob('*') if p.is_file() and p.name != 'checksums.json'})
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc, 'code', 'E_DELIVERY'), error=str(exc))
                save(); print(trial['case'], row['status'], flush=True)
        current = read_json(registry_path)
        now_bundles = {row['bundle'] for row in current.get('history', []) + current['tools'] if row.get('bundle')}
        require(prior_bundles <= now_bundles, 'E_PRESERVATION', 'Previous bundle version disappeared')
        record.update(prior_bundle_versions_preserved=len(prior_bundles),
            status='passed' if len(record['runs']) == 2 and all(row['status'] == 'passed' for row in record['runs']) else 'incomplete')
    except Exception as exc:
        record.update(status='blocked', code=getattr(exc, 'code', 'E_DELIVERY'), error=str(exc))
    record['elapsed_seconds_including_wait'] = time.monotonic() - tick; save(); print(record['status'], flush=True)


if __name__ == '__main__': main()
