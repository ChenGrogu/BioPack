"""Full native CGS references after USB failure, using verified SSD inputs.

This is the last bounded larger-memory development retry. Full inputs, native
script, iteration count and tolerance stay fixed. A prospective 24 GiB request
replaces the failed 8/12 GiB budgets; Ray's memory guard remains enabled.
"""
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from evaluation import native_container
from evaluation.formal_macs3_ssd_references import stage

STUDY = Path('D:/BioPack/formal-study-20261125')
SSD = ROOT / 'artifacts/formal-recovery-20261126'


def main():
    out = SSD / 'pycistopic-original-references-06'
    out.mkdir(exist_ok=False)
    code = out / 'code'
    code.mkdir()
    old = read_json(STUDY / 'pycistopic-original-references-02/protocol.json')
    selected_path = SSD / 'pycistopic-reference-selection-05/report.json'
    selected = read_json(selected_path)
    require(selected['status'] == 'passed_prospective_resource_selection', 'E_UPSTREAM', 'Larger-memory input selection required')
    requests = {r['request']: r['request_sha256'] for r in selected['runs']}
    for source, expected in old['reference_files'].items():
        target = code / Path(source).name
        shutil.copyfile(source, target)
        require(sha256(target) == expected, 'E_FROZEN', 'Original script/comparator changed')
    protocol = dict(old)
    protocol.update(reference_files={str(p): sha256(p) for p in code.iterdir()},
        limits=dict(cpus=2, memory_mb=24576, timeout_seconds=3600, shared_memory_mb=1536),
        request_files=requests, previous_request_files=old['request_files'],
        source_selection_sha256=sha256(selected_path),
        driver_sha256=sha256(__file__), staging_helper_sha256=sha256(stage.__code__.co_filename),
        native_transport_sha256=sha256(native_container.__file__),
        recovery_reason='Attempt04 stopped before fitting because Windows backslashes were not a Linux basename. Only public input path spelling changed to a portable relative path; original script, complete data, scientific parameters and24GiB cap unchanged.',
        changed_limits='8/12 GiB failed native preparation; prospective final24GiB cap, same complete input,150iterations,seed,Ray guard and tolerances.',
        transport_note='Verified SSD staging and native Linux Ray sockets; VM nominal24GB, actual MemTotal measured separately, not a promise of24GiB available/used.',
        active_storage='E internal SSD; Ray sockets/shared-memory on native Linux tmpfs',
        formal_onboarding='not_started', adapter_authored=False)
    write_json(out / 'protocol.json', protocol)
    record = dict(status='waiting_for_other_native_fits_to_complete', runs=[], planned=2,
        protocol_sha256=sha256(out / 'protocol.json'), adapter_authored=False,
        formal_onboarding='not_started', execution_overlap='Development recovery; elapsed time is not a controlled speed comparison')
    write_json(out / 'report.json', record)
    start_wait = time.monotonic()
    try:
        while True:
            audit = read_json(SSD / 'fragment-qc-recovery-02/report.json')
            memory = read_json(SSD / 'runtime-memory-recovery-01/report.json')
            require(memory['status'] != 'blocked', 'E_HOST_MEMORY', 'Idle host memory recovery blocked; no scientific fit launched')
            terminal = {'passed', 'failed', 'incomplete', 'blocked'}
            pending = [SSD / 'multiome-original-references-02/report.json', SSD / 'macs3-k562-original-references-04/report.json']
            idle = all(p.exists() and read_json(p)['status'] in terminal for p in pending)
            if idle and memory['status'] == 'passed' and audit['status'] == 'passed' and shutil.disk_usage(SSD).free > 3 * 1024**3:
                break
            require(time.monotonic() - start_wait < 21600, 'E_HOST_STORAGE', 'Six-hour bounded wait for idle host and SSD headroom expired')
            time.sleep(10)
        record['runtime_memory_receipt_sha256'] = sha256(SSD / 'runtime-memory-recovery-01/report.json')
        record['status'] = 'running'
        write_json(out / 'report.json', record)
        with process.runtime_session():
            node = process.run(['docker','info','--format','{{.MemTotal}}'],capture_output=True,text=True,timeout=45)
            require(node.returncode == 0 and int(node.stdout.strip()) >= 22 * 1024**3, 'E_HOST_MEMORY', 'Measured VM does not meet this final feasibility setup')
            record['measured_daemon_memory_bytes'] = int(node.stdout.strip())
            for source_request, request_hash in requests.items():
                source_request = Path(source_request)
                dest = out / source_request.parent.name
                dest.mkdir()
                inputs, work = dest / 'inputs', dest / 'work'
                inputs.mkdir(); work.mkdir()
                row = dict(dataset=source_request.parent.name, status='running', output=str(dest),
                    request=str(source_request), request_sha256=request_hash)
                record['runs'].append(row)
                write_json(out / 'report.json', record)
                tick = time.monotonic()
                try:
                    require(sha256(source_request) == request_hash, 'E_FROZEN', 'Original request changed')
                    request = inputs / source_request.name
                    shutil.copyfile(source_request, request)
                    require(sha256(request) == request_hash, 'E_CHECKSUM', 'Request copy differs')
                    descriptor = read_json(request)['inputs']['matrix']
                    require(read_json(request)['execution']['memory_mb'] == 24576, 'E_BUDGET', 'All arms must use explicit24GiB request')
                    original = source_request.parent / descriptor['path']
                    row['input_staging'] = stage(original, inputs / original.name, descriptor['sha256'])
                    write_json(out / 'report.json', record)
                    cmd = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '65532:65532',
                        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--cpus', '2', '--memory', '24576m',
                        '--shm-size', '1536m', '--tmpfs', '/tmp:rw,size=128m', '--workdir', '/work',
                        '-e', 'HOME=/work', '-e', 'TMPDIR=/work', '-e', 'OPENBLAS_NUM_THREADS=1', '-e', 'OMP_NUM_THREADS=1']
                    for src, target, readonly in [(inputs, '/inputs', True), (code, '/reference', True), (dest, '/outputs', False), (work, '/work', False)]:
                        cmd += ['--mount', f'type=bind,source={src},target={target}' + (',readonly' if readonly else '')]
                    cmd += ['--entrypoint', '/opt/reference-env/bin/python', old['image_id'], '-I',
                        '/reference/pycistopic_original.py', '/inputs/atac_request.json', '/outputs']
                    run_tick = time.monotonic()
                    with (dest / 'runtime.log').open('w', encoding='utf8') as log:
                        result = native_container.run(cmd, log, 3600, row)
                    row.update(returncode=result.returncode, native_elapsed_seconds=time.monotonic() - run_tick)
                    require(result.returncode == 0, 'E_REFERENCE', 'Complete native CGS failed; no parameter fallback')
                    receipt = read_json(dest / 'receipt.json')
                    require(receipt['status'] == 'passed', 'E_REFERENCE', 'Incomplete original output')
                    row.update(status='passed', receipt=receipt, reference_sha256=sha256(dest / 'reference.tsv'))
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc, 'code', 'E_REFERENCE'), error=str(exc))
                row['elapsed_seconds_including_staging'] = time.monotonic() - tick
                write_json(out / 'report.json', record)
                print(row['dataset'], row['status'], flush=True)
        record['status'] = 'passed' if all(r['status'] == 'passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:
        record.update(status='blocked', code=getattr(exc, 'code', 'E_REFERENCE'), error=str(exc))
    write_json(out / 'report.json', record)


if __name__ == '__main__':
    main()
