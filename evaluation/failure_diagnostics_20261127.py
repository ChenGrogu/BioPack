"""Serial bounded diagnosis after the two Full development packaging replays."""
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
OUT = ROOT / 'artifacts/failure-completion-20261127'
MULTIVI = 'sha256:936be2b475cbfd975543689486e7f0f3b8d0685d27e41fa02a88a6a85cbf8927'
PYCI = 'sha256:9c185163f0385864d05c5b99dbe23feeb14b06c273a69707b1433bd5e7894096'


def command(image, inputs, code, run_dir, target, work, memory, cpus, python, script, args, env):
    cmd = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '65532:65532',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--pids-limit', '256',
        '--cpus', str(cpus), '--memory', str(memory) + 'm', '--tmpfs', '/tmp:rw,size=128m',
        '--workdir', '/work', '-e', 'HOME=/work', '-e', 'TMPDIR=/work',
        '-e', 'XDG_CACHE_HOME=/cache', '-e', 'NUMBA_CACHE_DIR=/cache/numba']
    for key, value in env.items():
        cmd += ['-e', key + '=' + str(value)]
    for path, mount, readonly in [(inputs, '/inputs', True), (code, '/code', True),
            (run_dir, '/run', True), (target, '/outputs', False), (work, '/work', False), (work, '/cache', False)]:
        cmd += ['--mount', f'type=bind,source={path},target={mount}' + (',readonly' if readonly else '')]
    if image == PYCI:
        cmd += ['--shm-size', '1536m']
    return cmd + ['--entrypoint', python, image, '/code/' + script, *args]


def multivi():
    out = OUT / 'multivi-update-trace-01'
    out.mkdir(exist_ok=False)
    code = out / 'code'; code.mkdir()
    for source in [ROOT / 'evaluation/multivi_update_trace.py',
                   SSD / 'multiome-original-references-03/code/multivi_original_full.py']:
        shutil.copyfile(source, code / source.name)
    files = {str(path): sha256(path) for path in [Path(__file__), *code.iterdir()]}
    source = read_json(SSD / 'multiome-original-references-03/report.json')['runs'][1]
    require(source['dataset'] == 'pbmc_granulocyte_sorted_10k', 'E_PROTOCOL', 'Unexpected dataset')
    inputs = ROOT / '.runtime/formal-native-staging-20261126/multivi03' / source['dataset']
    write_json(out / 'protocol.json', dict(files=files, image_id=MULTIVI, input_dataset=source['dataset'],
        original_request_sha256=source['request_sha256'], planned_runs=4, training_steps_per_run=3,
        full_input=True, acceptance_changed=False, algorithm_changed=False, timed_limit_seconds_per_run=600,
        scientific_fits=0, classification='development_diagnostic_only'))
    record = dict(status='running', runs=[], analysis_acceptance=False, completed_scientific_fits=0,
                  protocol_sha256=sha256(out / 'protocol.json'))
    def save(): write_json(out / 'report.json', record)
    save()
    with process.runtime_session():
        for mode, repeat in itertools.product(('biotool', 'reference'), (1, 2)):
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
                          'multivi_update_trace.py', [mode, '/run/request.json', '/outputs'], env)
            row = dict(mode=mode, repeat=repeat, status='running', output=str(target),
                       mapped_request_sha256=sha256(run_dir / 'request.json'))
            record['runs'].append(row); save(); tick = time.monotonic()
            try:
                with (dest / 'runtime.log').open('w', encoding='utf8') as log:
                    result = run(cmd, log, 600, row)
                trace = target / 'trace.json'
                require(result.returncode == 0 and trace.is_file(), 'E_DIAGNOSTIC', 'Trace failed')
                doc = read_json(trace)
                require(doc['completed_training_steps'] == 3 and not doc['analysis_acceptance'],
                        'E_DIAGNOSTIC', 'Unexpected diagnostic completion')
                row.update(status='captured_not_analysis', trace_sha256=sha256(trace))
            except Exception as exc:
                row.update(status='failed', code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
            row['elapsed_seconds'] = time.monotonic() - tick; save()
    comparisons = []
    done = [row for row in record['runs'] if row['status'] == 'captured_not_analysis']
    for left, right in itertools.combinations(done, 2):
        a = read_json(Path(left['output']) / 'trace.json')['records']
        b = read_json(Path(right['output']) / 'trace.json')['records']
        points = []
        require(len(a) == len(b) == 6, 'E_DIAGNOSTIC', 'Expected six observations')
        for x, y in zip(a, b):
            points.append(dict(event=x['event'], batch_idx=x['batch_idx'],
                batch_equal=x['batch'] == y['batch'], plan_state_equal=x['plan_state'] == y['plan_state'],
                differing_keys=[key for key in set(x['plan_state']) | set(y['plan_state'])
                                if x['plan_state'].get(key) != y['plan_state'].get(key)],
                loss_equal=x['loss'] == y['loss'], left_loss=x['loss'], right_loss=y['loss'],
                rng_equal={key: x['rng'][key] == y['rng'][key] for key in x['rng']}))
        comparisons.append(dict(left=left['output'], right=right['output'], observations=points))
    record.update(status='diagnostics_complete' if len(done) == 4 else 'incomplete_diagnostics', comparisons=comparisons)
    save()
    return out / 'report.json'


def pycistopic():
    out = OUT / 'pycistopic-progress-trace-01'; out.mkdir(exist_ok=False)
    code = out / 'code'; code.mkdir()
    for path in [ROOT / 'evaluation/pycistopic_progress_trace.py', ROOT / 'evaluation/pycistopic_original.py']:
        shutil.copyfile(path, code / path.name)
    source = read_json(SSD / 'pycistopic-original-references-06/report.json')['runs'][0]
    prior_dir = Path(source['output'])
    inputs = prior_dir / 'inputs'
    require(sha256(inputs / 'atac_binary.h5ad') == source['input_staging']['sha256'], 'E_CHECKSUM', 'Input changed')
    require(sha256(inputs / 'atac_request.json') == source['request_sha256'], 'E_CHECKSUM', 'Request changed')
    work = out / 'work'; work.mkdir()
    target = out / 'output'; target.mkdir()
    files = {str(p): sha256(p) for p in [Path(__file__), *code.iterdir()]}
    write_json(out / 'protocol.json', dict(files=files, image_id=PYCI, dataset=source['dataset'],
        request_sha256=source['request_sha256'], input_sha256=source['input_staging']['sha256'],
        wall_limit_seconds=600, full_input=True, n_iter=150, native_function_unmodified=True,
        observation='New Ray wrapper records native LDA function entry/return and periodic stacks; profile overhead exists',
        analysis_acceptance=False, planned_completed_scientific_fits=0))
    row = dict(status='running', analysis_acceptance=False, completed_scientific_fits=0,
               protocol_sha256=sha256(out / 'protocol.json'))
    write_json(out / 'report.json', row)
    cmd = command(PYCI, inputs, code, inputs, target, work, 24576, 2, '/opt/reference-env/bin/python',
                  'pycistopic_progress_trace.py', ['/inputs/atac_request.json', '/outputs'],
                  dict(OMP_NUM_THREADS=1, OPENBLAS_NUM_THREADS=1))
    tick = time.monotonic()
    try:
        idle(); verify_files(files)
        with process.runtime_session(), (out / 'runtime.log').open('w', encoding='utf8') as log:
            result = run(cmd, log, 600, row)
        row.update(status='probe_exited', returncode=result.returncode)
    except Exception as exc:
        row.update(status='bounded_probe_stopped' if getattr(exc, 'code', '') == 'E_TIMEOUT' else 'failed',
                   code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
    row.update(elapsed_seconds=time.monotonic() - tick,
               traces={str(p): sha256(p) for p in target.glob('*') if p.is_file()})
    write_json(out / 'report.json', row)
    return out / 'report.json'


def main():
    out = OUT / 'diagnostic-queue-01'; out.mkdir(exist_ok=False)
    record = dict(status='waiting_for_packaging', started_utc=datetime.now(timezone.utc).isoformat(), stages=[])
    frozen = {str(p): sha256(p) for p in [Path(__file__), ROOT / 'evaluation/multivi_update_trace.py',
               ROOT / 'evaluation/pycistopic_progress_trace.py', ROOT / 'evaluation/pycistopic_original.py']}
    write_json(out / 'protocol.json', dict(files=frozen, gate=str(OUT / 'full-replay-01/report.json'),
                                         scope='Full inputs; bounded diagnostic traces, not scientific acceptance'))
    def save(): write_json(out / 'report.json', record)
    save(); tick = time.monotonic()
    try:
        gate = OUT / 'full-replay-01/report.json'
        while not gate.is_file() or read_json(gate)['status'] == 'running':
            require(time.monotonic() - tick < 43200, 'E_WAIT_TIMEOUT', 'Bounded wait expired')
            time.sleep(10)
        record.update(status='running', gate_sha256=sha256(gate)); save()
        for name, function in [('multivi', multivi), ('pycistopic', pycistopic)]:
            verify_files(frozen)
            stage = dict(name=name, status='running'); record['stages'].append(stage); save()
            path = function()
            stage.update(status=read_json(path)['status'], report=str(path), sha256=sha256(path)); save()
        record['status'] = 'diagnostic_queue_finished'
    except Exception as exc:
        record.update(status='incomplete', code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
    record['ended_utc'] = datetime.now(timezone.utc).isoformat(); save(); print(record['status'], flush=True)


if __name__ == '__main__':
    main()
