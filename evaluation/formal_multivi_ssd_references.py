"""Independent original MultiVI fits on the two complete frozen inputs.

Queued after current recovery and CGS feasibility to avoid competing fits.
Original scripts, parameters, input bytes and comparison tolerance are retained.
"""
from pathlib import Path
import os
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from evaluation import native_container
from evaluation.formal_macs3_ssd_references import stage
from evaluation.multivi_compare import compare

STUDY = Path('D:/BioPack/formal-study-20261125')
SSD = ROOT / 'artifacts/formal-recovery-20261126'


def main():
    out = SSD / 'multiome-original-references-03'
    out.mkdir(exist_ok=False)
    code = out / 'code'; code.mkdir()
    selection = STUDY / 'multiome-selection-02'
    lock = read_json(selection / 'lock.json')
    protocol = read_json(selection / 'protocol.json')
    verify_files(protocol['reference_files'])
    for source, expected in protocol['reference_files'].items():
        target = code / Path(source).name
        shutil.copyfile(source, target)
        require(sha256(target) == expected, 'E_FROZEN', 'Independent original code changed')
    method = lock['methods'][0]
    cache = ROOT / '.runtime/formal-native-staging-20261126/multivi03'
    cache.mkdir(parents=True, exist_ok=False)
    analysis_reports = [STUDY / 'multiome-analysis-02/report.json', SSD / 'multiome-analysis-recovery-03/analysis/report.json']
    gates = [analysis_reports[-1], SSD / 'pycistopic-original-references-06/report.json']
    protocol.update(reference_files={str(p): sha256(p) for p in code.iterdir()},
        source_lock_sha256=sha256(selection / 'lock.json'), image_id=method['image_id'],
        driver_sha256=sha256(__file__), staging_helper_sha256=sha256(stage.__code__.co_filename),
        native_transport_sha256=sha256(native_container.__file__),
        limits=dict(cpus=4, memory_mb=12288, timeout_seconds=7200),
        rtol=1e-4, atol=1e-5, identities_and_features='exact', independent_native_fits=2,
        storage='Serial recovery after host interruption: complete checksum-verified E inputs and outputs; D archive read only before fit. Original failed02 retained.',
        formal_heldout=False, manual_intervention='Developer executes pre-frozen independent original script; not human expert packaging control')
    write_json(out / 'protocol.json', protocol)
    record = dict(status='waiting_for_adapter_and_cgs_recovery', runs=[], planned=2, gates=list(map(str, gates)),
        protocol_sha256=sha256(out / 'protocol.json'), formal_heldout=False)
    write_json(out / 'report.json', record)
    tick = time.monotonic()
    try:
        terminal = {'passed', 'failed', 'incomplete', 'blocked'}
        while not all(p.exists() and read_json(p).get('status') in terminal for p in gates):
            require(time.monotonic() - tick < 21600, 'E_UPSTREAM_TIMEOUT', 'Native references did not start within six-hour queue budget')
            time.sleep(10)
        actual = {}
        for report in analysis_reports:
            for row in read_json(report)['runs']:
                if row['status'] == 'passed': actual[row['dataset']] = (report, row)
        record['status'] = 'running'; write_json(out / 'report.json', record)
        with process.runtime_session():
            for ds in lock['datasets']:
                dest = out / ds['id']; dest.mkdir()
                inputs = cache / ds['id']; inputs.mkdir()
                work = dest / 'work'; work.mkdir()
                row = dict(dataset=ds['id'], method=method['id'], output=str(dest), status='running',
                    request=ds['request'], request_sha256=ds['request_sha256'])
                record['runs'].append(row); write_json(out / 'report.json', record)
                start = time.monotonic()
                try:
                    require(ds['id'] in actual, 'E_UPSTREAM', 'No passing full adapter output; retain missing case')
                    report, observed = actual[ds['id']]
                    row.update(analysis_report=str(report), analysis_report_sha256=sha256(report))
                    request = Path(ds['request'])
                    require(sha256(request) == ds['request_sha256'], 'E_FROZEN', 'Original request changed')
                    copied_request = dest / 'original-request.json'
                    shutil.copyfile(request, copied_request)
                    require(sha256(copied_request) == ds['request_sha256'], 'E_CHECKSUM', 'Request copy changed')
                    row['input_staging'] = []
                    for descriptor in read_json(request)['inputs'].values():
                        source = (request.parent / descriptor['path']).resolve()
                        row['input_staging'].append(stage(source, inputs / source.name, descriptor['sha256']))
                    adapter = dest / 'adapter-result-copy'; adapter.mkdir()
                    source = Path(observed['output']); res = read_json(source / 'result.json')
                    require(sha256(source / res['outputs']['core']['path']) == res['outputs']['core']['sha256'], 'E_CHECKSUM', 'Adapter core changed')
                    row['adapter_copy'] = {}
                    for name in ['result.json', 'provenance.json', res['outputs']['core']['path'], 'rna_features.tsv', 'atac_features.tsv']:
                        original = (source / name).resolve()
                        require(original.is_relative_to(source.resolve()) and Path(name).name == name, 'E_PATH', 'Unexpected adapter artifact path')
                        expected = sha256(original); shutil.copyfile(original, adapter / name)
                        require(sha256(adapter / name) == expected, 'E_CHECKSUM', 'Adapter receipt copy differs')
                        row['adapter_copy'][name] = expected
                    write_json(out / 'report.json', record)
                    cmd = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '65532:65532',
                        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--cpus', '4', '--memory', '12288m',
                        '--tmpfs', '/tmp:rw,size=128m', '--workdir', '/work', '-e', 'HOME=/work', '-e', 'TMPDIR=/work',
                        '-e', 'OMP_NUM_THREADS=4', '-e', 'OPENBLAS_NUM_THREADS=4', '-e', 'PYTHONHASHSEED=17']
                    for src, target, readonly in [(inputs, '/inputs', True), (code, '/reference', True), (dest, '/outputs', False),
                        (work, '/work', False), (work, '/cache', False), (copied_request, '/request.json', True)]:
                        cmd += ['--mount', f'type=bind,source={src},target={target}' + (',readonly' if readonly else '')]
                    cmd += ['--entrypoint', 'python', method['image_id'], '/reference/multivi_original_full.py', '/request.json', '/outputs']
                    native_start = time.monotonic()
                    with (dest / 'runtime.log').open('w', encoding='utf8') as log:
                        result = native_container.run(cmd, log, 7200, row)
                    row.update(returncode=result.returncode, native_elapsed_seconds=time.monotonic() - native_start)
                    require(result.returncode == 0, 'E_REFERENCE', 'Original full MultiVI call failed')
                    row.update(comparison=compare(adapter, dest), reference_sha256=sha256(dest / 'reference.tsv'), status='passed')
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc, 'code', 'E_REFERENCE'), error=str(exc))
                row['elapsed_seconds_including_staging'] = time.monotonic() - start
                write_json(out / 'report.json', record)
                print(row['dataset'], row['status'], flush=True)
        record['status'] = 'passed' if all(r['status'] == 'passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:
        record.update(status='blocked', code=getattr(exc, 'code', 'E_REFERENCE'), error=str(exc))
    write_json(out / 'report.json', record)


if __name__ == '__main__':
    main()
