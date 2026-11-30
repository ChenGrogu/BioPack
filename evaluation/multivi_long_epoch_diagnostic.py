"""Prospective finite full-input MultiVI trace; two serial native-container runs after short-trace repeats."""
import argparse
from datetime import datetime, timezone
import itertools
import json
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from evaluation.failure_diagnostics_20261127 import command, MULTIVI, SSD
from evaluation.bounded_native_container_v2 import run
from evaluation.formal_serial_recovery_v3 import idle


def compare(left, right):
    a = [json.loads(line) for line in left.read_text(encoding='utf8').splitlines()]
    b = [json.loads(line) for line in right.read_text(encoding='utf8').splitlines()]
    # Elapsed time is observational. Python RNG is compared separately because
    # the original entrypoints already differ there before the identical updates.
    first = None
    differences = []
    python_rng_differences = 0
    def normalized(value):
        nonlocal python_rng_differences
        if isinstance(value, dict):
            return {k: normalized(v) for k, v in value.items() if k not in ('elapsed_seconds', 'python')}
        if isinstance(value, list): return [normalized(v) for v in value]
        return value
    for i, (x, y) in enumerate(zip(a, b)):
        if x.get('rng', {}).get('python') != y.get('rng', {}).get('python'):
            python_rng_differences += 1
        if normalized(x) != normalized(y):
            item = dict(index=i, event=x['event'], epoch=x['epoch'], step=x['step'],
                        differing_keys=[k for k in x.keys() | y.keys()
                                        if normalized(x.get(k)) != normalized(y.get(k)) and k != 'elapsed_seconds'])
            differences.append(item)
            if first is None: first = dict(**item, left=x, right=y)
    return dict(left=str(left), right=str(right), left_events=len(a), right_events=len(b),
                equal_ignoring_time_and_python_rng=len(a) == len(b) and not differences,
                python_rng_differing_events=python_rng_differences,
                differing_events=len(differences), first_difference=first,
                difference_locations=differences[:20])


def main(output, epochs, seconds, deadline_proof):
    short_trace = ROOT / 'artifacts/training-recovery-20261127/multivi-epochs-02/report.json'
    prior = read_json(short_trace)
    require(prior['status'] == 'diagnostics_complete' and len(prior['comparisons']) == 6
            and all(c['equal_ignoring_time_and_python_rng'] for c in prior['comparisons']),
            'E_PREREQUISITE', 'Inspect incomplete/divergent short traces before extending')
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    require(1 <= epochs <= 20, 'E_PROTOCOL', 'Diagnostic epochs must be in 1..20')
    guard = read_json(deadline_proof)
    require(guard['status'] == 'passed' and guard['image_id'] == MULTIVI,
            'E_PREREQUISITE', 'Timer must be tested on this immutable image')
    code = out / 'code'; code.mkdir()
    for source in [ROOT / 'evaluation/multivi_epoch_trace.py',
                   SSD / 'multiome-original-references-03/code/multivi_original_full.py']:
        shutil.copyfile(source, code / source.name)
    source = read_json(SSD / 'multiome-original-references-03/report.json')['runs'][1]
    require(source['dataset'] == 'pbmc_granulocyte_sorted_10k', 'E_PROTOCOL', 'Unexpected dataset')
    inputs = ROOT / '.runtime/formal-native-staging-20261126/multivi03' / source['dataset']
    files = {str(p): sha256(p) for p in [Path(__file__), short_trace, *code.iterdir(),
        ROOT / 'evaluation/bounded_native_container.py', ROOT / 'evaluation/bounded_native_container_v2.py', ROOT / 'evaluation/native_container.py',
        ROOT / 'evaluation/failure_diagnostics_20261127.py', Path(deadline_proof)]}
    write_json(out / 'protocol.json', dict(files=files, image_id=MULTIVI,
        original_request_sha256=source['request_sha256'], dataset=source['dataset'],
        planned_runs=2, within_mode_repeats=1, epochs=epochs, inner_deadline_seconds=seconds,
        complete_input=True, algorithm_changed=False, acceptance_changed=False,
        class_name='development_diagnostic_only', completed_scientific_fits=0))
    record = dict(status='running', runs=[], analysis_acceptance=False, completed_scientific_fits=0,
                  started_utc=datetime.now(timezone.utc).isoformat(), protocol_sha256=sha256(out / 'protocol.json'))
    def save(): write_json(out / 'report.json', record)
    save()
    for mode, repeat in itertools.product(('biotool', 'reference'), (1,)):
        row = dict(mode=mode, repeat=repeat, status='preparing')
        record['runs'].append(row); save(); tick = time.monotonic()
        try:
            idle(); verify_files(files)
            dest = out / f'{mode}_{repeat}'; dest.mkdir()
            target = dest / 'output'; target.mkdir()
            work = dest / 'work'; work.mkdir()
            run_dir = dest / 'run'; run_dir.mkdir()
            req = read_json(source['request'])
            require(sha256(source['request']) == source['request_sha256'], 'E_CHECKSUM', 'Request changed')
            for desc in req['inputs'].values():
                path = inputs / Path(desc['path'].replace('\\', '/')).name
                require(sha256(path) == desc['sha256'], 'E_CHECKSUM', 'Full input changed')
                desc['path'] = '/inputs/' + path.name
            write_json(run_dir / 'request.json', req)
            env = dict(OMP_NUM_THREADS=4, OPENBLAS_NUM_THREADS=4)
            if mode == 'reference': env['PYTHONHASHSEED'] = 17
            else: env.update(BIOPACK_TOOL='multivi-paired-presence', BIOPACK_IMAGE_ID=MULTIVI,
                             BIOPACK_ORIGINAL_REQUEST_SHA256=source['request_sha256'])
            cmd = command(MULTIVI, inputs, code, run_dir, target, work, 12288, 4, 'python',
                          'multivi_epoch_trace.py', [mode, '/run/request.json', '/outputs', str(epochs)], env)
            row.update(status='running', output=str(target), mapped_request_sha256=sha256(run_dir / 'request.json')); save()
            with process.runtime_session(), (dest / 'runtime.log').open('w', encoding='utf8') as log:
                result = run(cmd, log, seconds, row)
            trace = target / 'trace.json'
            require(result.returncode == 0 and trace.is_file(), 'E_DIAGNOSTIC', 'Trace failed')
            doc = read_json(trace)
            require(doc['status'] == 'captured_epochs_not_analysis' and not doc['analysis_acceptance'],
                    'E_DIAGNOSTIC', 'Unexpected completion')
            row.update(status='captured_not_analysis', trace_sha256=sha256(trace),
                       events_sha256=sha256(target / 'events.jsonl'))
        except Exception as exc:
            row.update(status='failed', code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
        row['elapsed_seconds'] = time.monotonic() - tick; save()
        if row['status'] == 'failed':
            # Do not spend three further runs on a broken observer or environment.
            break
    done = [row for row in record['runs'] if row['status'] == 'captured_not_analysis']
    record['comparisons'] = [compare(Path(a['output']) / 'events.jsonl', Path(b['output']) / 'events.jsonl')
                             for a, b in itertools.combinations(done, 2)]
    record.update(status='diagnostics_complete' if len(done) == 2 else 'incomplete_diagnostics',
                  ended_utc=datetime.now(timezone.utc).isoformat()); save()
    print(record['status'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    parser.add_argument('--epochs', type=int, default=20)
    parser.add_argument('--seconds', type=int, default=1200)
    parser.add_argument('--deadline-proof', required=True)
    args = parser.parse_args(); main(args.output, args.epochs, args.seconds, args.deadline_proof)
