"""Complete K562 native peak calls; SSD BAM and bounded Linux RAM scratch.

The explicit development requests already allow 7200 seconds. No change is
made to the 3600-second GM heldout requests, original algorithm or tolerances.
"""
from pathlib import Path
import os
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from evaluation import native_container
from evaluation.formal_macs3_ssd_references import stage
from evaluation.experiment_storage import active_mounts

STUDY = Path('D:/BioPack/formal-study-20261125')
SSD = ROOT / 'artifacts/formal-recovery-20261126'


def release_completed_fragment_cache(record):
    report = read_json(SSD / 'fragment-atac-content-audit-02/report.json')
    if report['status'] != 'passed':
        record['fragment_cache_release'] = dict(status='retained_failed_audit_copy')
        return
    copied = report['input_staging']
    target = Path(copied['copy']).resolve()
    exact = (Path(os.environ['LOCALAPPDATA']) / 'BioPack/formal-native-staging-20261126/atac-fragment-audit02/fragments.tsv.gz').resolve()
    require(target == exact, 'E_PATH', 'Unexpected generated fragment cache')
    receipt_path = SSD / 'fragment-atac-content-audit-02/input-release.json'
    if receipt_path.exists():
        receipt = read_json(receipt_path)
        require(receipt['copy'] == str(target) and receipt['sha256'] == copied['sha256'] and not target.exists(), 'E_RELEASE', 'Ambiguous prior cache release')
        record['fragment_cache_release'] = receipt
        return
    require(sha256(copied['source']) == copied['sha256'] and sha256(target) == copied['sha256'], 'E_CHECKSUM', 'Retained source/copy must still match')
    linux = '/mnt/c' + target.as_posix()[2:]
    for mounted in active_mounts():
        require(not (linux == mounted or linux.startswith(mounted + '/')), 'E_ACTIVE_INPUT', 'Fragment copy is still mounted')
    target.unlink()
    record['fragment_cache_release'] = dict(status='passed_exact_generated_copy_released', source_retained=copied['source'],
        copy=copied['copy'], sha256=copied['sha256'], bytes=copied['bytes'], audit_report_sha256=sha256(SSD / 'fragment-atac-content-audit-02/report.json'))
    write_json(receipt_path, record['fragment_cache_release'])


def main(attempt=4):
    out = SSD / f'macs3-k562-original-references-{attempt:02d}'; out.mkdir(exist_ok=False)
    code = out / 'code'; code.mkdir()
    old = read_json(SSD / 'macs3-heldout-original-references-03/protocol.json')
    for source, expected in old['files'].items():
        target = code / Path(source).name; shutil.copyfile(source, target)
        require(sha256(target) == expected, 'E_FROZEN', 'Original MACS3 code/comparator changed')
    selected = read_json(STUDY / 'macs3-k562-reference-selection-02/report.json')
    require(selected['status'] == 'passed', 'E_UPSTREAM', 'Explicit complete-data7200s development requests required')
    cache = Path(os.environ['LOCALAPPDATA']) / f'BioPack/formal-native-staging-20261126/macs3-k562{attempt:02d}'
    cache.mkdir(parents=True, exist_ok=False)
    protocol = dict(old)
    protocol.update(files={str(p): sha256(p) for p in code.iterdir()}, driver_sha256=sha256(__file__),
        requests={r['request']: r['request_sha256'] for r in selected['runs']},
        limits=dict(cpus=4, memory_mb=12288, timeout_seconds=7200, tmpfs_work_max_bytes=8 * 1024**3),
        native_transport_sha256=sha256(native_container.__file__), source_selection_report_sha256=sha256(STUDY / 'macs3-k562-reference-selection-02/report.json'),
        scope='Additional full K562 development inputs; no heldout request budget change or new automatic adapter',
        storage='One complete C SSD BAM at a time; native /work tmpfs8GiB charged to12GiB cgroup, E outputs; no D bind mounts')
    write_json(out / 'protocol.json', protocol)
    record = dict(status='waiting_for_atac_sif_and_full_audit', runs=[], planned=2, protocol_sha256=sha256(out / 'protocol.json'),
        formal_onboarding='not_started', source_kind='complete_primary_nuclear_BAM', algorithm_modified=False)
    write_json(out / 'report.json', record); tick = time.monotonic()
    gates = [SSD / 'atac-sif-recovery-03/report.json', SSD / 'fragment-atac-content-audit-02/report.json', SSD / 'pycistopic-original-references-04/report.json']
    try:
        while not all(p.exists() and read_json(p)['status'] in ('passed', 'failed', 'incomplete', 'blocked') for p in gates):
            require(time.monotonic() - tick < 25200, 'E_UPSTREAM_TIMEOUT', 'Seven-hour bounded queue expired')
            time.sleep(10)
        with process.runtime_session():
            release_completed_fragment_cache(record)
            record['status'] = 'running'; write_json(out / 'report.json', record)
            for item in selected['runs']:
                name = item['file_id']; dest = out / name; dest.mkdir()
                scratch = cache / name; scratch.mkdir()
                row = dict(file_id=name, status='running', output=str(dest), request=item['request'], request_sha256=item['request_sha256'])
                record['runs'].append(row); write_json(out / 'report.json', record); start = time.monotonic()
                try:
                    request = Path(item['request'])
                    require(sha256(request) == item['request_sha256'], 'E_FROZEN', 'Development request changed')
                    req = read_json(request)
                    require(req['execution']['timeout_seconds'] == 7200, 'E_BUDGET', 'Expected explicitly declared longer development budget')
                    shutil.copyfile(request, dest / 'original-request.json')
                    require(sha256(dest / 'original-request.json') == item['request_sha256'], 'E_CHECKSUM', 'Request copy differs')
                    bam = scratch / 'input.bam'
                    row['input_staging'] = stage(req['inputs']['alignment']['path'], bam, req['inputs']['alignment']['sha256'])
                    write_json(out / 'report.json', record)
                    cmd = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '65532:65532',
                        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--cpus', '4', '--memory', '12288m',
                        '--tmpfs', '/tmp:rw,size=128m', '--tmpfs', '/work:rw,size=8g,mode=1777', '--workdir', '/work',
                        '-e', 'HOME=/work', '-e', 'TMPDIR=/work', '-e', 'OPENBLAS_NUM_THREADS=4']
                    for src, target, readonly in [(dest / 'original-request.json', '/request.json', True), (bam, '/input.bam', True), (code, '/reference', True), (dest, '/outputs', False)]:
                        cmd += ['--mount', f'type=bind,source={src},target={target}' + (',readonly' if readonly else '')]
                    cmd += ['--entrypoint', 'python', old['image_id'], '/reference/macs3_original_full.py', '/request.json', '/input.bam', '/outputs']
                    native_start = time.monotonic()
                    with (dest / 'runtime.log').open('w', encoding='utf8') as log:
                        result = native_container.run(cmd, log, 7200, row)
                    row.update(returncode=result.returncode, native_elapsed_seconds=time.monotonic() - native_start)
                    require(result.returncode == 0, 'E_REFERENCE', 'Full K562 native call failed; preserve request and resource limit')
                    receipt = read_json(dest / 'receipt.json')
                    require(receipt['status'] == 'passed', 'E_REFERENCE', 'Incomplete native peaks')
                    row.update(status='passed', receipt=receipt)
                    require(bam.resolve().parent == scratch.resolve() and scratch.resolve().parent == cache.resolve(), 'E_PATH', 'Wrong owned BAM cache')
                    bam.unlink(); row['input_staging']['active_copy_released_after_success'] = True
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc, 'code', 'E_REFERENCE'), error=str(exc))
                row['elapsed_seconds_including_staging'] = time.monotonic() - start
                write_json(out / 'report.json', record); print(name, row['status'], flush=True)
        record['status'] = 'passed' if all(r['status'] == 'passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:
        record.update(status='blocked', code=getattr(exc, 'code', 'E_REFERENCE'), error=str(exc))
    write_json(out / 'report.json', record)


if __name__ == '__main__':
    main()
