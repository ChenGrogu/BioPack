"""Finite post-failure diagnosis after the existing machine studies."""
from datetime import datetime, timezone
import itertools
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from evaluation.native_container import run
from evaluation.formal_serial_recovery_v3 import idle

SSD = ROOT / 'artifacts/formal-recovery-20261126'
IMAGE = 'sha256:936be2b475cbfd975543689486e7f0f3b8d0685d27e41fa02a88a6a85cbf8927'


def main():
    out = SSD / 'multivi-first-step-diagnostics-01'
    out.mkdir(exist_ok=False)
    code = out / 'code'
    code.mkdir()
    for source in (ROOT / 'evaluation/multivi_first_step_capture.py',
                   SSD / 'multiome-original-references-03/code/multivi_original_full.py'):
        shutil.copyfile(source, code / source.name)
    refs = SSD / 'multiome-original-references-03/report.json'
    prior = SSD / 'multivi-prefit-comparison-02/report.json'
    files = {str(p): sha256(p) for p in [Path(__file__), refs, prior, *code.iterdir()]}
    protocol = dict(files=files, image_id=IMAGE, planned=4, cases=[
        dict(mode=mode, python_hash_seed=seed, repeat=repeat)
        for mode, seed in [('biotool', None), ('reference', '17')] for repeat in (1, 2)],
        scope='Same full 11898-cell input, original image/entrypoints, observation before first optimizer update. '
              'Previous capture matched inputs/initial parameters/Torch/NumPy states. '
              'This probe compares actual biotool entry, split indices, first batch and training-plan state.',
        scientific_code_modified=False, acceptance_changed=False, completed_scientific_fits=0,
        caution='Sanity validation may execute. Missing captures do not establish that no training occurred. '
                'These intentional diagnostic stops are not full analyses or new acceptance passes.')
    write_json(out / 'protocol.json', protocol)
    record = dict(status='waiting_for_existing_machine_studies',
        started_utc=datetime.now(timezone.utc).isoformat(), protocol_sha256=sha256(out / 'protocol.json'),
        runs=[], planned=4, completed_scientific_fits=0, analysis_acceptance=False)
    def save():
        write_json(out / 'report.json', record)
    save()
    start = time.monotonic()
    try:
        gate = SSD / 'posthoc-prompt-parity-02/report.json'
        while not gate.is_file() or read_json(gate).get('status') not in (
                'completed_posthoc_attempts_inspect_outcomes', 'interrupted_incomplete'):
            require(time.monotonic() - start < 5 * 86400, 'E_UPSTREAM_TIMEOUT', 'Bounded wait expired')
            time.sleep(10)
        record.update(status='running_diagnostics', gate_sha256=sha256(gate))
        source = read_json(refs)['runs'][1]
        require(source['dataset'] == 'pbmc_granulocyte_sorted_10k', 'E_PROTOCOL', 'Unexpected fixed dataset')
        inputs = ROOT / '.runtime/formal-native-staging-20261126/multivi03' / source['dataset']
        with process.runtime_session():
            for case in protocol['cases']:
                idle()
                verify_files(files)
                dest = out / (case['mode'] + '_' + str(case['repeat']))
                dest.mkdir()
                target = dest / 'output'
                target.mkdir()
                work = dest / 'work'
                work.mkdir()
                run_dir = dest / 'run'
                run_dir.mkdir()
                req = read_json(source['request'])
                require(sha256(source['request']) == source['request_sha256'], 'E_CHECKSUM', 'Original request changed')
                for descriptor in req['inputs'].values():
                    path = inputs / Path(descriptor['path'].replace('\\', '/')).name
                    require(sha256(path) == descriptor['sha256'], 'E_CHECKSUM', 'Full diagnostic input changed')
                    descriptor['path'] = '/inputs/' + path.name
                write_json(run_dir / 'request.json', req)
                row = dict(**case, status='running', output=str(target), optimizer_updates=None,
                    original_request_sha256=source['request_sha256'], mapped_request_sha256=sha256(run_dir / 'request.json'))
                record['runs'].append(row)
                save()
                command = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '65532:65532',
                    '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--pids-limit', '256',
                    '--cpus', str(req['execution']['cpus']), '--memory', str(req['execution']['memory_mb']) + 'm',
                    '--tmpfs', '/tmp:rw,size=128m', '--workdir', '/work', '-e', 'HOME=/work', '-e', 'TMPDIR=/work',
                    '-e', 'XDG_CACHE_HOME=/cache', '-e', 'NUMBA_CACHE_DIR=/cache/numba',
                    '-e', 'OMP_NUM_THREADS=4', '-e', 'OPENBLAS_NUM_THREADS=4']
                if case['python_hash_seed'] is not None:
                    command += ['-e', 'PYTHONHASHSEED=' + case['python_hash_seed']]
                if case['mode'] == 'biotool':
                    command += ['-e', 'BIOPACK_TOOL=multivi-paired-presence', '-e', 'BIOPACK_IMAGE_ID=' + IMAGE,
                                '-e', 'BIOPACK_ORIGINAL_REQUEST_SHA256=' + source['request_sha256']]
                for path, mount, readonly in [(inputs, '/inputs', True), (code, '/code', True),
                        (run_dir, '/run', True), (target, '/outputs', False), (work, '/work', False), (work, '/cache', False)]:
                    command += ['--mount', f'type=bind,source={path},target={mount}' + (',readonly' if readonly else '')]
                command += ['--entrypoint', 'python', IMAGE, '/code/multivi_first_step_capture.py',
                            case['mode'], '/run/request.json', '/outputs']
                tick = time.monotonic()
                try:
                    with (dest / 'runtime.log').open('w', encoding='utf8') as log:
                        result = run(command, log, 600, row)
                    capture = target / 'first-step.json'
                    require(result.returncode == 0 and capture.is_file(), 'E_DIAGNOSTIC', 'First-step observation failed')
                    doc = read_json(capture)
                    require(doc['optimizer_updates'] == 0 and doc['analysis_acceptance'] is False,
                            'E_DIAGNOSTIC', 'Unexpected optimization or analysis claim')
                    row.update(status='captured_not_analysis', optimizer_updates=0, capture_sha256=sha256(capture))
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
                row['elapsed_seconds'] = time.monotonic() - tick
                save()
        comparisons = []
        done = [r for r in record['runs'] if r['status'] == 'captured_not_analysis']
        for left, right in itertools.combinations(done, 2):
            a = read_json(Path(left['output']) / 'first-step.json')
            b = read_json(Path(right['output']) / 'first-step.json')
            comparisons.append(dict(left=left['output'], right=right['output'],
                batch_equal=a['batch'] == b['batch'], split_equal=a['split_indices'] == b['split_indices'],
                plan_state_equal=a['plan_state'] == b['plan_state'],
                differing_state_keys=[k for k in set(a['plan_state']) | set(b['plan_state'])
                                      if a['plan_state'].get(k) != b['plan_state'].get(k)],
                rng_equal={k: a['rng'][k] == b['rng'][k] for k in a['rng']}))
        record.update(status='first_step_diagnostics_complete' if len(done) == 4 else 'incomplete_diagnostics',
                      comparisons=comparisons)
    except Exception as exc:
        record.update(status='blocked_diagnostics', code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
    record['ended_utc'] = datetime.now(timezone.utc).isoformat()
    save()
    print(record['status'], flush=True)


if __name__ == '__main__':
    main()
