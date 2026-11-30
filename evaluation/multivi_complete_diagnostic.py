"""Full-input two-entrypoint MultiVI observation through original stopping and embedding extraction."""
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
from evaluation.bounded_native_container_v3 import run
from evaluation.pycistopic_bounded_diagnostic_v3 import runtime_identity
from biopack.validation import validate_inputs, validate_output
from evaluation.multivi_compare import compare as fidelity_compare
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


def main(output, seconds, deadline_proof, transport_proof):
    short_trace = ROOT / 'artifacts/training-recovery-20261127/multivi-epochs-03/report.json'
    prior = read_json(short_trace)
    require(prior['status'] == 'diagnostics_complete' and len(prior['comparisons']) == 1
            and all(c['equal_ignoring_time_and_python_rng'] for c in prior['comparisons']),
            'E_PREREQUISITE', 'Inspect incomplete/divergent 20-epoch traces before extending')
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    require(7200 <= seconds <= 18000, 'E_PROTOCOL', 'Predeclare a finite full-call observation deadline')
    transport = read_json(transport_proof)
    require(transport['status'] == 'passed' and transport['wrapper_sha256'] == sha256(ROOT / 'evaluation/bounded_native_container_v3.py'), 'E_PREREQUISITE', 'Retained transport check missing')
    guard = read_json(deadline_proof)
    require(guard['status'] == 'passed' and guard['image_id'] == MULTIVI,
            'E_PREREQUISITE', 'Timer must be tested on this immutable image')
    code = out / 'code'; code.mkdir()
    for source in [ROOT / 'evaluation/multivi_complete_trace.py',
                   SSD / 'multiome-original-references-03/code/multivi_original_full.py']:
        shutil.copyfile(source, code / source.name)
    source = read_json(SSD / 'multiome-original-references-03/report.json')['runs'][1]
    require(source['dataset'] == 'pbmc_granulocyte_sorted_10k', 'E_PROTOCOL', 'Unexpected dataset')
    inputs = ROOT / '.runtime/formal-native-staging-20261126/multivi03' / source['dataset']
    files = {str(p): sha256(p) for p in [Path(__file__), short_trace, *code.iterdir(),
        ROOT / 'evaluation/bounded_native_container.py', ROOT / 'evaluation/bounded_native_container_v3.py', ROOT / 'evaluation/pycistopic_bounded_diagnostic_v3.py', ROOT / 'evaluation/multivi_compare.py', Path(transport_proof), ROOT / 'evaluation/native_container.py',
        ROOT / 'evaluation/failure_diagnostics_20261127.py', Path(deadline_proof)]}
    historical_reference=Path(source['output'])
    for name in ('reference.tsv','rna_features.txt','atac_features.txt','record.json'):
        path=historical_reference/name
        require(path.is_file(), 'E_REFERENCE', 'Historical frozen native output must remain available')
        files[str(path)]=sha256(path)
    for tree in ('biopack', 'task_specs', 'data_types', 'extensions'):
        for path in (ROOT / tree).rglob('*'):
            if path.is_file() and path.suffix in ('.py', '.json', '.R', '.yaml') and '__pycache__' not in path.parts:
                files[str(path)] = sha256(path)
    write_json(out / 'protocol.json', dict(files=files, image_id=MULTIVI,
        original_request_sha256=source['request_sha256'], dataset=source['dataset'],
        planned_runs=2, within_mode_repeats=1, original_max_epochs=500, inner_deadline_seconds=seconds,
        original_request_deadline_seconds=7200, request_changed=False, observed_runtime_is_not_uninstrumented_performance=True,
        complete_input=True, algorithm_changed=False, acceptance_changed=False,
        class_name='development_full_call_observation',
        historical_reference=str(historical_reference),
        comparison_policy='Compare new entrypoints to each other AND to the unchanged historical reference; never select a convenient reference.',
        delivery_acceptance=False))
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
                          'multivi_complete_trace.py', [mode, '/run/request.json', '/outputs'], env)
            row.update(status='running', output=str(target), mapped_request_sha256=sha256(run_dir / 'request.json')); save()
            with process.runtime_session(), (dest / 'runtime.log').open('w', encoding='utf8') as log:
                row['runtime_identity_before'] = runtime_identity(); save()
                result = run(cmd, log, seconds, row, checkpoint=save)
                row['runtime_identity_after'] = runtime_identity()
            trace = target / 'trace.json'
            require(result.returncode == 0 and trace.is_file(), 'E_DIAGNOSTIC', 'Trace failed')
            doc = read_json(trace)
            require(doc['status'] == 'completed_original_call' and doc['train_completed'] and doc['latent_completed'],
                    'E_DIAGNOSTIC', 'Original call incomplete')
            if mode == 'biotool':
                original_req = read_json(source['request'])
                _, loaded = validate_inputs(original_req, Path(source['request']).parent)
                result_doc = read_json(target / 'result.json')
                require(result_doc['status'] == 'passed', 'E_OUTPUT', 'Adapter result did not pass')
                validate_output(original_req, loaded, result_doc['outputs']['core'], target); del loaded
            else:
                require(read_json(target / 'record.json')['cells'] == 11898 and (target / 'reference.tsv').is_file(),
                        'E_REFERENCE', 'Full original representation missing')
            row.update(status='completed_observed_original_call', trace_sha256=sha256(trace),
                       events_sha256=sha256(target / 'events.jsonl'),
                       output_files={str(path):sha256(path) for path in target.iterdir() if path.is_file()})
        except Exception as exc:
            row.update(status='failed', code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
        row['elapsed_seconds'] = time.monotonic() - tick; save()
        if row['status'] == 'failed':
            # Do not spend three further runs on a broken observer or environment.
            break
    done = [row for row in record['runs'] if row['status'] == 'completed_observed_original_call']
    record['comparisons'] = [compare(Path(a['output']) / 'events.jsonl', Path(b['output']) / 'events.jsonl')
                             for a, b in itertools.combinations(done, 2)]
    record['completed_scientific_fits'] = len(done)
    record['fidelity'] = {'status':'not_run'}
    record['historical_reference_comparison']={'status':'not_run'}
    record['native_repeat_comparison']={'status':'not_run'}
    if len(done) == 2:
        try:
            record['fidelity'] = fidelity_compare(done[0]['output'], done[1]['output'])
        except Exception as exc: record['fidelity'] = dict(status='failed', error=str(exc))
        try:
            record['historical_reference_comparison']=fidelity_compare(done[0]['output'],historical_reference)
        except Exception as exc: record['historical_reference_comparison']=dict(status='failed',error=str(exc))
        try:
            import numpy as np
            import pandas as pd
            observed=pd.read_csv(Path(done[1]['output'])/'reference.tsv',sep='\t',index_col=0)
            previous=pd.read_csv(historical_reference/'reference.tsv',sep='\t',index_col=0)
            np.testing.assert_array_equal(observed.index,previous.index)
            for role in ('rna','atac'):
                require((Path(done[1]['output'])/(role+'_features.txt')).read_bytes()==(historical_reference/(role+'_features.txt')).read_bytes(),
                        'E_FEATURES', 'Native repeat selected different features')
            np.testing.assert_allclose(observed.to_numpy(),previous.to_numpy(),rtol=1e-4,atol=1e-5)
            record['native_repeat_comparison']=dict(status='passed',rtol=1e-4,atol=1e-5,
                max_absolute_error=float(np.max(np.abs(observed.to_numpy()-previous.to_numpy()))))
        except Exception as exc: record['native_repeat_comparison']=dict(status='failed',error=str(exc))
    verify_files(files)
    record.update(status='completed_observation' if len(done) == 2 else 'incomplete_diagnostics',
                  analysis_acceptance=False, delivery_acceptance=False,
                  observed_fidelity_passed=record['fidelity']['status']=='passed' and record['historical_reference_comparison']['status']=='passed',
                  ended_utc=datetime.now(timezone.utc).isoformat()); save()
    print(record['status'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    parser.add_argument('--seconds', type=int, required=True)
    parser.add_argument('--transport-proof', required=True)
    parser.add_argument('--deadline-proof', required=True)
    args = parser.parse_args(); main(args.output, args.seconds, args.deadline_proof, args.transport_proof)
