"""Full ATAC10246 fragment audit against the existing native Signac fit."""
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

STUDY = Path('D:/BioPack/formal-study-20261125')
SSD = ROOT / 'artifacts/formal-recovery-20261126'
IMAGE = 'sha256:4435a848bd2ff0f2f14307c5e5760437fdc37958baede5eaf70f3d67d5c6eeb8'


def main():
    out = SSD / 'fragment-atac-content-audit-02'
    out.mkdir(exist_ok=False)
    code = out / 'code'; code.mkdir()
    shutil.copyfile(ROOT / 'evaluation/fragment_stream_audit.py', code / 'audit.py')
    require(sha256(code / 'audit.py') == read_json(SSD / 'fragment-qc-recovery-02/report.json')['code']['audit.py'],
        'E_FROZEN', 'Use the same pre-execution full-stream auditor')
    record = dict(status='waiting_for_macs_and_multiome_fragment_audit', driver_sha256=sha256(__file__),
        code_sha256=sha256(code / 'audit.py'), image_id=IMAGE, dataset='atac_10246',
        original_fit_count_increment=0, complete_source=True, formal_heldout=False,
        scientific_scope='Independent complete stream content and count audit; existing original Signac QC, no TSS enrichment/FRiP')
    write_json(out / 'report.json', record); start = time.monotonic()
    try:
        gates = [SSD / 'macs3-heldout-original-references-03/report.json', SSD / 'fragment-qc-recovery-02/report.json']
        while not all(read_json(p)['status'] in ('passed', 'failed', 'incomplete', 'blocked') for p in gates):
            require(time.monotonic() - start < 14400, 'E_UPSTREAM_TIMEOUT', 'Four-hour bounded wait expired')
            time.sleep(10)
        native_report = STUDY / 'fragment-qc-original-references-01/report.json'
        native = next(r for r in read_json(native_report)['runs'] if r['dataset'] == 'atac_10246')
        require(native['status'] == 'passed', 'E_REFERENCE', 'Full original Signac counts are required')
        downloads = read_json(STUDY / 'fragments-downloads-01/downloads.json')
        fragment = next(x for x in downloads['files'] if x['name'] == 'atac_10246.fragments.tsv.gz')
        index = next(x for x in downloads['files'] if x['name'] == 'atac_10246.fragments.tsv.gz.tbi')
        inputs = Path(os.environ['LOCALAPPDATA']) / 'BioPack/formal-native-staging-20261126/atac-fragment-audit02'
        inputs.mkdir(parents=True, exist_ok=False)
        record['status'] = 'staging_complete_source'; write_json(out / 'report.json', record)
        record['input_staging'] = stage(fragment['path'], inputs / 'fragments.tsv.gz', fragment['sha256'])
        for source, name, expected in [(Path(index['path']), 'fragments.tsv.gz.tbi', index['sha256']),
            (Path(native['output']) / 'cells.tsv', 'cells.tsv', native['cells_sha256']),
            (Path(native['output']) / 'native_counts.tsv', 'native_counts.tsv', native['reference_sha256'])]:
            require(sha256(source) == expected, 'E_CHECKSUM', 'Original index/counts/identities changed')
            shutil.copyfile(source, inputs / name)
            require(sha256(inputs / name) == expected, 'E_CHECKSUM', 'Staged index/counts/identities differ')
        record.update(status='running', native_report_sha256=sha256(native_report),
            native_counts_sha256=native['reference_sha256'], cells_sha256=native['cells_sha256'], index_sha256=index['sha256'])
        write_json(out / 'report.json', record)
        cmd = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '65532:65532', '--cap-drop', 'ALL',
            '--security-opt', 'no-new-privileges', '--cpus', '1', '--memory', '1024m', '--tmpfs', '/tmp:rw,size=32m', '-e', 'HOME=/tmp']
        for src, target, readonly in [(code, '/reference', True), (inputs, '/inputs', True), (out, '/outputs', False)]:
            cmd += ['--mount', f'type=bind,source={src},target={target}' + (',readonly' if readonly else '')]
        cmd += ['--entrypoint', 'python', IMAGE, '/reference/audit.py', '/inputs/fragments.tsv.gz', '/inputs/fragments.tsv.gz.tbi',
            '/inputs/cells.tsv', '/inputs/native_counts.tsv', '/outputs', fragment['sha256']]
        native_start = time.monotonic()
        with process.runtime_session(), (out / 'runtime.log').open('w', encoding='utf8') as log:
            result = native_container.run(cmd, log, 7200, record)
        record.update(returncode=result.returncode, native_elapsed_seconds=time.monotonic() - native_start)
        require(result.returncode == 0, 'E_CONTENT', 'Complete-stream audit failed; no reduced-data fallback')
        audit = read_json(out / 'audit.json')
        require(audit['status'] == 'passed', 'E_CONTENT', 'Incomplete audit')
        record.update(status='passed', audit_sha256=sha256(out / 'audit.json'), audit=audit)
    except Exception as exc:
        record.update(status='failed', code=getattr(exc, 'code', 'E_AUDIT'), error=str(exc))
    record['elapsed_seconds_including_wait_and_staging'] = time.monotonic() - start
    write_json(out / 'report.json', record)
    print(record['status'], flush=True)


if __name__ == '__main__':
    main()
