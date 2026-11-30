"""Separate development seed experiment bound to accepted recovery evidence.

Reuses the original prospective seed selection; never relabels the failed
formal Full arm or the two previously blocked seed attempts.
"""
import argparse
import copy
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require, plugin
from biopack.execution import run
from biopack.study import verify_files
from biopack.validation import validate_inputs, validate_output
from evaluation.bounded_native_container_v3 import run as native_run
from evaluation.experiment_storage import run_with_receipt
from evaluation.formal_serial_recovery_v3 import idle
from evaluation.recovered_arena_increment import accepted_trial, RECOVERY
from evaluation.recovered_arena_baseline_fidelity import path_independent_request
from evaluation.scpred_compare import compare

PRIOR = ROOT / 'artifacts/formal-recovery-20261126/generated-scpred-seeds-01'
BASE = ROOT / 'artifacts/training-recovery-20261127'


def selected_requests(protocol):
    require(protocol['formal_generation_attempts_at_selection'] == 0,
            'E_SELECTION', 'Seed selection must predate formal generation')
    rows = protocol['requests']
    expected = {(dataset, seed) for dataset in
        ('muraro_all_donors', 'segerstolpe_all_donors', 'baron_added_donor_4') for seed in (29, 43)}
    require(len(rows) == 6 and {(r['dataset'], r['seed']) for r in rows} == expected,
            'E_SELECTION', 'Original six seed/input combinations required')
    for row in rows:
        require(sha256(row['request']) == row['request_sha256'] and
                sha256(row['source_request']) == row['source_request_sha256'],
                'E_FROZEN', 'Selected request changed')
        request = read_json(row['request']); original = read_json(row['source_request'])
        expected_request = copy.deepcopy(original)
        expected_request['execution']['seed'] = row['seed']
        require(path_independent_request(request) == path_independent_request(expected_request),
                'E_SELECTION', 'A seed experiment may not change other scientific inputs or parameters')
    return rows


def freeze(output):
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    protocol_path = PRIOR / 'protocol.json'; original = read_json(protocol_path)
    verify_files(original['files']); requests = selected_requests(original)
    accepted = accepted_trial(RECOVERY, 'scpred')
    arena_path = BASE / 'recovered-arena-summary-01/acceptance.json'; arena = read_json(arena_path)
    require(arena['execution_status'] == 'passed_development_increment', 'E_UPSTREAM', 'Completed arena required')
    tool = accepted['tool']; eligible = [r for r in arena['rows'] if r['method'] == tool['tool_id'] and r['runtime'] == 'docker']
    require(len(eligible) == 3 and all(r['status'] == r['independent_fidelity'] == 'passed' for r in eligible),
            'E_UPSTREAM', 'All three unchanged inputs must have passed adapter and native checks')
    for row in requests:
        source = path_independent_request(read_json(row['source_request']))
        require(any(source == path_independent_request(read_json(r['request'])) for r in eligible),
                'E_REQUEST', 'Seed input lacks an accepted original-seed analysis')
    files = dict(original['files'])
    for tree in ('biopack', 'runtimes', 'task_specs', 'data_types', 'protocol', 'extensions'):
        for path in (ROOT / tree).rglob('*'):
            if path.is_file() and path.suffix in ('.py', '.R', '.json', '.yaml') and '__pycache__' not in path.parts:
                files[str(path)] = sha256(path)
    frozen = [Path(__file__), protocol_path, arena_path, RECOVERY / 'report.json', RECOVERY / 'lock.json',
        Path(accepted['trial']['external_judge']), Path(accepted['trial']['output']) / 'state.json',
        Path(accepted['state']['tool'])]
    for name in ('bounded_native_container.py', 'bounded_native_container_v3.py', 'native_container.py',
                 'experiment_storage.py', 'formal_serial_recovery_v3.py', 'formal_runtime_memory_recovery.py',
                 'recovered_arena_increment.py', 'recovered_arena_baseline_fidelity.py', 'scpred_compare.py'):
        frozen.append(ROOT / 'evaluation' / name)
    old_attempts = []
    for directory in ('generated-scpred-seeds-01', 'generated-scpred-seeds-02'):
        path = PRIOR.parent / directory / 'report.json'; old = read_json(path)
        require(old['status'] == 'blocked' and all(r['status'] == 'blocked' and not r.get('generated_output') for r in old['runs']),
                'E_HISTORY', 'Original seed attempts must remain unexecuted and blocked')
        frozen.append(path); old_attempts.append(dict(report=str(path), sha256=sha256(path), status='blocked'))
    for path in frozen: files[str(path)] = sha256(path)
    files.update(accepted['output_files'])
    for desc in tool.get('assets', []):
        require(not desc.get('required'), 'E_ASSET', 'Review required assets explicitly before seed freeze')
    verify_files(files)
    lock = dict(status='prepared_not_executed', frozen_utc=datetime.now(timezone.utc).isoformat(),
        heldout=False, source_selection_changed=False, source_seed_protocol=str(protocol_path),
        source_seed_protocol_sha256=sha256(protocol_path), original_attempts=old_attempts,
        requests=requests, files=files, tool=tool, image_id=accepted['state']['image_id'],
        native_image_id=accepted['case']['native_parent_image_id'], reference_code=str(PRIOR / 'reference'),
        asset_root=str(Path(accepted['trial']['output']) / 'assets'), metric=original['metric'],
        planned_adapter_analyses=6, planned_independent_reference_fits=6,
        new_model_calls=0, manual_adapter_edits=0, scientific_algorithm_edits=0,
        limits='Original per-request resource/deadline settings; serial, offline containers.',
        scope='Recovery-component development experiment, not resumption or promotion of the failed formal Full arm.')
    write_json(out / 'lock.json', lock)
    write_json(out / 'preparation.json', dict(status='prepared_not_executed', lock_sha256=sha256(out / 'lock.json'),
        new_adapter_analyses=0, new_reference_fits=0))
    print(out / 'lock.json', flush=True)


def execute(lock_path, output):
    lock_path = Path(lock_path).resolve(); lock = read_json(lock_path)
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    rows = [dict(item, status='not_run') for item in lock['requests']]
    record = dict(status='running', heldout=False, lock=str(lock_path), lock_sha256=sha256(lock_path),
        runs=rows, planned_adapter_analyses=6, planned_independent_reference_fits=6,
        new_model_calls=0, manual_adapter_edits=0, original_attempts_unchanged=True,
        started_utc=datetime.now(timezone.utc).isoformat())
    def save(): write_json(out / 'report.json', record)
    save(); jobroot = ROOT / '.runtime/recovered-scpred-seed-jobs-01'
    previous = os.environ.get('BIOPACK_JOB_ROOT'); os.environ['BIOPACK_JOB_ROOT'] = str(jobroot)
    try:
        verify_files(lock['files'])
        with process.runtime_session():
            for index, row in enumerate(rows):
                started = time.monotonic()
                try:
                    idle(); verify_files(lock['files'])
                    request_path = Path(row['request']); req = read_json(request_path)
                    root = out / f"{index:02d}_{row['dataset']}_seed_{row['seed']}"; root.mkdir()
                    actual = root / 'generated'; row.update(status='running', generated_output=str(actual)); save()
                    result = run_with_receipt(run, jobroot, lock['tool']['tool_id'], request_path, actual, 'docker',
                        image=lock['image_id'], tool_record=lock['tool'], asset_root=Path(lock['asset_root']))
                    row['generated_result_sha256'] = sha256(actual / 'result.json')
                    require(result['status'] == 'passed', 'E_EXECUTION', str(result.get('errors', [])))
                    row['adapter_analysis_status'] = 'passed'; save()
                    idle(); native = root / 'original'; native.mkdir(); work = root / 'work'; work.mkdir()
                    cmd = ['docker','run','--network','none','--read-only','--user','65532:65532',
                        '--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','256',
                        '--cpus',str(req['execution']['cpus']),'--memory',str(req['execution']['memory_mb'])+'m',
                        '--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work',
                        '-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1']
                    mounts = [(Path(lock['reference_code']),'/reference',True), (request_path,'/inputs/request.json',True),
                              (native,'/outputs',False),(work,'/work',False)]
                    targets = set()
                    for desc in req['inputs'].values():
                        source = (request_path.parent / desc['path']).resolve(); target = '/inputs/' + source.name
                        require(target not in targets, 'E_PATH', 'Ambiguous native input filenames'); targets.add(target)
                        mounts.append((source, target, True))
                    for path, target, ro in mounts:
                        cmd += ['--mount', f'type=bind,source={path},target={target}'+(',readonly' if ro else '')]
                    cmd += ['--entrypoint','python',lock['native_image_id'],'/reference/scpred_original.py','/inputs/request.json','/outputs']
                    row['native'] = dict(status='running', output=str(native)); save()
                    with (native / 'runtime.log').open('w', encoding='utf8') as log:
                        completed = native_run(cmd, log, req['execution']['timeout_seconds'], row['native'], checkpoint=save)
                    receipt = native / 'receipt.json'
                    require(completed.returncode == 0 and receipt.exists() and read_json(receipt)['status'] == 'passed',
                            'E_REFERENCE', 'Native fit incomplete; no fallback seed or tolerance')
                    row['native'].update(status='passed', receipt_sha256=sha256(receipt), reference_sha256=sha256(native/'reference.tsv'))
                    row['comparison'] = compare(actual, native)
                    _, loaded = validate_inputs(req, request_path.parent)
                    validate_output(req, loaded, result['outputs']['core'], actual)
                    metric = lock['metric']
                    row['metrics'] = plugin(metric['entrypoint'])(req,loaded,result,actual,metric['parameters'],assets=metric['assets'])
                    del loaded
                    row['status'] = 'passed'
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc,'code','E_SEED'), error=str(exc))
                    if row.get('native', {}).get('status') == 'running': row['native']['status']='failed'
                    if row['code'].startswith(('E_HOST','E_RUNTIME_HOST','E_ACTIVE','E_USER','E_FROZEN')): raise
                finally:
                    row['elapsed_seconds'] = time.monotonic()-started; save()
                print(row['dataset'], row['seed'], row['status'], flush=True)
        verify_files(lock['files'])
        record['status'] = 'passed_development_seed_checks' if all(r['status']=='passed' for r in rows) else 'incomplete'
    except Exception as exc:
        record.update(status='blocked_remaining_not_run',code=getattr(exc,'code','E_STUDY'),error=str(exc))
    finally:
        if previous is None: os.environ.pop('BIOPACK_JOB_ROOT', None)
        else: os.environ['BIOPACK_JOB_ROOT'] = previous
    record.update(ended_utc=datetime.now(timezone.utc).isoformat(),
        completed_adapter_analyses=sum(r.get('adapter_analysis_status')=='passed' for r in rows),
        completed_independent_reference_fits=sum(r.get('native',{}).get('status')=='passed' for r in rows),
        passed_comparisons=sum(r.get('comparison',{}).get('status')=='passed' for r in rows))
    save(); print(record['status'], flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(); sub=parser.add_subparsers(dest='action',required=True)
    f=sub.add_parser('freeze');f.add_argument('--output',required=True)
    r=sub.add_parser('run');r.add_argument('--lock',required=True);r.add_argument('--output',required=True)
    args=parser.parse_args()
    if args.action=='freeze':
        existed=Path(args.output).exists()
        try:freeze(args.output)
        except Exception as exc:
            if not existed and Path(args.output).is_dir():
                write_json(Path(args.output)/'preparation.json',dict(status='failed',code=getattr(exc,'code','E_PREPARATION'),error=str(exc),new_scientific_fits=0))
            raise
    else:execute(args.lock,args.output)
