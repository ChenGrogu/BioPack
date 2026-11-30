"""Freeze and execute a new development arena from externally accepted replays.

The primary held-out attempts are never relabelled. Reused analyses and new
analyses have separate rows. No model is called and no adapter is regenerated.
"""
import argparse
from datetime import datetime, timezone
import importlib
import os
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require, plugin
from biopack.execution import run
from biopack.study import verify_files
from biopack.validation import validate_inputs, validate_output
from evaluation.bounded_native_container_v3 import run as native_run
from evaluation.experiment_storage import run_with_receipt
from evaluation.formal_serial_recovery_v3 import idle

RECOVERY = ROOT / 'artifacts/failure-completion-20261127/full-replay-01'
ADDED = Path('D:/BioPack/formal-study-20261125/arena-added-selection-01/lock.json')
FAMILIES = {'limma_voom': 'mammary_basal_6', 'scpred': 'baron_added_donor_4'}
NATIVE_FILES = {'limma_voom': ['limma_voom_original.py', 'limma_voom_original.R'],
                'scpred': ['scpred_original.py', 'scpred_original.R', 'scpred_compare.py']}


def accepted_trial(recovery, family):
    """Reject a changed/failed verdict or changed outputs before any new run."""
    root = Path(recovery); report = read_json(root / 'report.json')
    require(report['status'] == 'completed_development_replays' and report['heldout'] is False,
            'E_PREREQUISITE', 'Requires completed, explicitly exposed development replays')
    require(sha256(root / 'lock.json') == report['lock_sha256'], 'E_FROZEN', 'Recovery lock changed')
    lock = read_json(root / 'lock.json')
    trials = [t for t in report['attempts'] if t['case'] == family]
    require(len(trials) == 1 and trials[0]['status'] == 'passed', 'E_PREREQUISITE', 'No unique accepted replay')
    trial = trials[0]; verdict_path = Path(trial['external_judge'])
    require(sha256(verdict_path) == trial['external_judge_sha256'], 'E_FROZEN', 'External verdict changed')
    verdict = read_json(verdict_path); folder = Path(trial['output'])
    require(verdict['status'] == verdict['fidelity'] == 'passed' and verdict['budget_compliant'],
            'E_PREREQUISITE', 'External fidelity and budget checks must have passed')
    require(sha256(folder / 'state.json') == verdict['attempt_state_sha256'], 'E_FROZEN', 'Accepted adapter state changed')
    state = read_json(folder / 'state.json'); tool = read_json(state['tool'])
    require(not state['human_interventions'] and state['image_id'] == tool['image'],
            'E_PREREQUISITE', 'Image identity or intervention record differs')
    case = next(c for c in lock['cases'] if c['id'] == family)
    require(tool['contract_id'] == case['contract_id'], 'E_CONTRACT', 'Interface differs')
    expected = {(runtime, sha256(request)) for runtime in ('docker', 'singularity-helper') for request in case['requests']}
    require(len(verdict['runs']) == 4 and {(r['runtime'], r['request_sha256']) for r in verdict['runs']} == expected
            and all(r['status'] == 'passed' for r in verdict['runs']),
            'E_REQUEST', 'Two exact requests must have passed in both runtimes')
    output_files = {}
    for row in verdict['runs']:
        result_path = Path(row['output']) / 'result.json'; result = read_json(result_path)
        require(result['status'] == 'passed', 'E_EXECUTION', 'Reused output no longer passed')
        output_files[str(result_path)] = sha256(result_path)
        for desc in result['outputs'].values():
            target = (result_path.parent / desc['path']).resolve()
            require(target.is_relative_to(result_path.parent.resolve()), 'E_PATH', 'Output escapes analysis directory')
            require(sha256(target) == desc['sha256'], 'E_CHECKSUM', 'Reused output changed')
            output_files[str(target)] = desc['sha256']
    return dict(case=case, trial=trial, state=state, tool=tool, verdict=verdict,
                output_files=output_files, singularity_helper=lock['singularity_helper'])


def freeze(output):
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    added = read_json(ADDED); families = []; files = {}
    def pin(path):
        path = Path(path); files[str(path)] = sha256(path)
    for path in [__file__, ADDED, RECOVERY / 'report.json', RECOVERY / 'lock.json']:
        pin(path)
    # Freeze the current controller as a separate development attempt, retaining
    # original scientific schemas/readers and never editing the old selection.
    for tree in ('biopack', 'runtimes', 'task_specs', 'data_types', 'protocol', 'extensions'):
        for path in (ROOT / tree).rglob('*'):
            if path.is_file() and path.suffix in ('.py', '.R', '.json', '.yaml') and '__pycache__' not in path.parts:
                pin(path)
    for name in ('bounded_native_container_v3.py', 'bounded_native_container.py', 'experiment_storage.py',
                 'formal_serial_recovery_v3.py', 'formal_runtime_memory_recovery.py', 'experiment_judge.py', 'scpred_compare.py'):
        pin(ROOT / 'evaluation' / name)
    for family, third in FAMILIES.items():
        accepted = accepted_trial(RECOVERY, family); case = accepted['case']; state = accepted['state']
        for path in [accepted['trial']['external_judge'], Path(accepted['trial']['output']) / 'state.json', state['tool']]: pin(path)
        files.update(accepted['output_files'])
        methods = [m for m in added['methods'] if m['contract_id'] == case['contract_id']]
        require(len(methods) == 2, 'E_PROTOCOL', 'Exactly two fixed baseline methods required')
        for method in methods: files.update(method['files'])
        dataset = next(d for d in added['datasets'] if d['id'] == third); files.update(dataset['files'])
        requests = []
        for raw in [*case['requests'], dataset['request']]:
            request = Path(raw); doc = read_json(request); pin(request)
            require(doc['contract_id'] == case['contract_id'], 'E_CONTRACT', 'Request interface differs')
            for desc in doc['inputs'].values(): files[str((request.parent / desc['path']).resolve())] = desc['sha256']
            requests.append(dict(path=str(request), sha256=sha256(request)))
        sif = Path(accepted['trial']['output']) / 'images' / state['artifacts']['sif']['path']
        files[str(sif)] = state['artifacts']['sif']['sha256']
        code = out / 'reference' / family; code.mkdir(parents=True)
        for name in NATIVE_FILES[family]:
            frozen = [(Path(path), digest) for path, digest in case['references'][0]['files'].items()
                      if Path(path).name == name and Path(path).parent.name == 'code']
            require(len(frozen) == 1 and sha256(frozen[0][0]) == frozen[0][1], 'E_FROZEN', 'Native script unavailable/changed')
            dest = code / name; shutil.copyfile(frozen[0][0], dest); files[str(dest)] = frozen[0][1]
        families.append(dict(id=family, contract_id=case['contract_id'], requests=requests,
            third_dataset=third, baselines=methods, tool=accepted['tool'], image_id=state['image_id'], sif=str(sif),
            asset_root=str(Path(accepted['trial']['output']) / 'assets'),
            native_image=case['native_parent_image_id'], native_code=str(code), comparator=case['comparator'],
            reused_generated_results=accepted['verdict']['runs'], metric=added['metrics'][case['contract_id']],
            singularity_helper=accepted['singularity_helper']))
    for metric in added['metrics'].values():
        for asset in metric['assets'].values(): files[asset['path']] = asset['sha256']
    verify_files(files)
    lock = dict(schema_version='1.0.0', frozen_utc=datetime.now(timezone.utc).isoformat(), files=files, families=families,
        heldout=False, new_model_calls=0, adapter_edits=False, scientific_algorithm_edits=False,
        planned=dict(new_baseline_analyses=16, new_generated_third_data_analyses=4,
                     new_independent_native_fits=2, reused_generated_analyses=8),
        limits='Exact request limits for each new run; one scientific container at a time',
        limitations=['Exposed recovered methods, not new held-out onboarding.',
            'Additional donor/compartment from the same studies, not independent cohorts.',
            'SIF runs use native SingularityCE in an offline helper, not direct HPC.',
            'Common-request baseline runs establish interface/reader compatibility; no new baseline native fits.'])
    write_json(out / 'lock.json', lock)
    write_json(out / 'preparation.json', dict(status='prepared_not_executed', lock_sha256=sha256(out / 'lock.json'),
        new_analysis_runs=0, scope='Exact sources/requests/results/SIF bytes verified; not a runtime result'))
    print(out / 'lock.json', flush=True)


def execute(lock_path, output):
    lock_path = Path(lock_path).resolve(); lock = read_json(lock_path); verify_files(lock['files'])
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    jobs = out / 'jobs'; os.environ['BIOPACK_JOB_ROOT'] = str(jobs)
    rows = []; references = []
    for family in lock['families']:
        for request in family['requests'][:2]:
            for method in family['baselines']:
                for runtime in ('docker', 'singularity'):
                    rows.append(dict(family=family['id'], kind='baseline_common_request', method=method['id'],
                                     runtime=runtime, request=request, status='not_run'))
        for runtime in ('docker', 'singularity'):
            rows.append(dict(family=family['id'], kind='generated_third_data', method=family['tool']['tool_id'],
                             runtime=runtime, request=family['requests'][2], status='not_run'))
        references.append(dict(family=family['id'], status='not_run'))
    record = dict(status='running', lock_sha256=sha256(lock_path), heldout=False, runs=rows, references=references,
        started_utc=datetime.now(timezone.utc).isoformat(), new_model_calls=0, manual_adapter_edits=False,
        reused_generated_analyses=8, reused_results=[], human_control_measurements=0)
    def save(): write_json(out / 'report.json', record)
    def metric(family, request, result, dest):
        req = read_json(request); _, loaded = validate_inputs(req, request.parent)
        validate_output(req, loaded, result['outputs']['core'], dest)
        spec = family['metric']; kwargs = {'assets': spec['assets']} if spec['assets'] else {}
        return plugin(spec['entrypoint'])(req, loaded, result, dest, spec['parameters'], **kwargs)
    save()
    try:
        # Reading old validated results adds no fits. The same task reader is
        # used for old/new methods; evaluator labels never enter a container.
        for family in lock['families']:
            for old in family['reused_generated_results']:
                result = read_json(Path(old['output']) / 'result.json')
                record['reused_results'].append(dict(family=family['id'], method=family['tool']['tool_id'],
                    runtime=old['runtime'], request_sha256=old['request_sha256'], output=old['output'],
                    result_sha256=sha256(Path(old['output']) / 'result.json'), reused=True, new_fit=False,
                    original_fidelity=old['comparison'],
                    metrics=metric(family, Path(old['request']), result, Path(old['output']))))
                save()
        with process.runtime_session():
            for index, row in enumerate(rows):
                family = next(f for f in lock['families'] if f['id'] == row['family'])
                tick = time.monotonic(); request = Path(row['request']['path'])
                dest = out / 'analyses' / f'{index:02d}_{row["family"]}_{row["method"]}_{row["runtime"]}'
                try:
                    idle(); require(sha256(request) == row['request']['sha256'], 'E_REQUEST', 'Frozen request changed')
                    row.update(status='running', output=str(dest)); save()
                    if row['kind'] == 'baseline_common_request':
                        method = next(m for m in family['baselines'] if m['id'] == row['method'])
                        tool, image, sif, assets = method['tool_record'], method['image_id'], method['sif'], None
                    else: tool, image, sif, assets = family['tool'], family['image_id'], family['sif'], family['asset_root']
                    result = run_with_receipt(run, jobs, row['method'], request, dest, row['runtime'],
                        image=image if row['runtime'] == 'docker' else sif, tool_record=tool, asset_root=assets,
                        runtime_helper=family['singularity_helper'] if row['runtime'] == 'singularity' else None)
                    require(result['status'] == 'passed', result.get('errors', [{}])[0].get('code', 'E_EXECUTION')
                            if result.get('errors') else 'E_EXECUTION', str(result.get('errors', [])))
                    row.update(metrics=metric(family, request, result, dest), result_sha256=sha256(dest / 'result.json'), status='passed')
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc, 'code', 'E_INCREMENT'), error=str(exc))
                    if row['code'].startswith(('E_HOST', 'E_RUNTIME_HOST', 'E_ACTIVE', 'E_USER', 'E_FROZEN')): raise
                finally: row['elapsed_seconds'] = time.monotonic() - tick; save()
                print(index, row['method'], row['runtime'], row['status'], flush=True)
            for row in references:
                family = next(f for f in lock['families'] if f['id'] == row['family']); tick = time.monotonic()
                try:
                    idle(); request = Path(family['requests'][2]['path']); req = read_json(request)
                    dest = out / 'native' / row['family']; dest.mkdir(parents=True); work = dest / 'work'; work.mkdir()
                    cmd = ['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
                        '--cap-drop','ALL','--security-opt','no-new-privileges','--cpus',str(req['execution']['cpus']),
                        '--memory',str(req['execution']['memory_mb'])+'m','--tmpfs','/tmp:rw,size=1536m','--shm-size','1536m',
                        '--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OPENBLAS_NUM_THREADS=1','-e','OMP_NUM_THREADS=1']
                    mounts = [(Path(family['native_code']), '/reference', True), (request, '/inputs/request.json', True),
                              (dest, '/outputs', False), (work, '/work', False)]
                    for desc in req['inputs'].values():
                        require('\\' not in desc['path'], 'E_PATH', 'Frozen native script requires explicit Linux paths')
                        mounts.append(((request.parent / desc['path']).resolve(), '/inputs/' + Path(desc['path']).name, True))
                    for path, target, ro in mounts: cmd += ['--mount', f'type=bind,source={path},target={target}' + (',readonly' if ro else '')]
                    cmd += ['--entrypoint','python',family['native_image'],'/reference/'+NATIVE_FILES[row['family']][0],'/inputs/request.json','/outputs']
                    row.update(status='running', output=str(dest)); save()
                    with (dest / 'runtime.log').open('w', encoding='utf8') as log:
                        result = native_run(cmd, log, req['execution']['timeout_seconds'], row, checkpoint=save)
                    require(result.returncode == 0 and read_json(dest / 'receipt.json')['status'] == 'passed', 'E_REFERENCE', 'Native fit incomplete')
                    row.update(status='passed', receipt_sha256=sha256(dest / 'receipt.json'))
                    for item in rows:
                        if item['family'] != row['family'] or item['kind'] != 'generated_third_data' or item['status'] != 'passed': continue
                        comparator = family['comparator']
                        try:
                            if comparator['kind'] == 'native_bulk':
                                from evaluation.experiment_judge import native_bulk
                                item['comparison'] = native_bulk(item['output'], dest, comparator['columns'])
                            else:
                                module, name = comparator['entrypoint'].split(':')
                                item['comparison'] = getattr(importlib.import_module(module), name)(item['output'], dest)
                        except Exception as exc: item['comparison'] = dict(status='failed', error=str(exc))
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc, 'code', 'E_REFERENCE'), error=str(exc))
                    if row['code'].startswith(('E_HOST','E_RUNTIME_HOST','E_ACTIVE','E_USER','E_FROZEN')): raise
                finally: row['elapsed_seconds'] = time.monotonic() - tick; save()
        verify_files(lock['files'])
        record['status'] = ('passed_development_increment' if all(r['status'] == 'passed' for r in rows + references)
            and all(r.get('comparison', {}).get('status') == 'passed' for r in rows if r['kind'] == 'generated_third_data') else 'incomplete')
    except Exception as exc: record.update(status='blocked_remaining_not_run', code=getattr(exc, 'code', 'E_INCREMENT'), error=str(exc))
    record['ended_utc'] = datetime.now(timezone.utc).isoformat(); save(); print(record['status'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); sub = parser.add_subparsers(dest='action', required=True)
    prepare = sub.add_parser('freeze'); prepare.add_argument('--output', required=True)
    run_parser = sub.add_parser('run'); run_parser.add_argument('--lock', required=True); run_parser.add_argument('--output', required=True)
    args = parser.parse_args()
    if args.action == 'freeze':
        existed = Path(args.output).exists()
        try: freeze(args.output)
        except Exception as exc:
            if not existed and Path(args.output).is_dir():
                write_json(Path(args.output) / 'preparation.json', dict(status='failed',
                    code=getattr(exc, 'code', 'E_PREPARATION'), error=str(exc), new_analysis_runs=0))
            raise
    else: execute(args.lock, args.output)
