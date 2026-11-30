"""Release one generated SSD copy only after completed audit and source recheck."""
from pathlib import Path
from datetime import datetime, timezone
import json
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require


def main():
    root = ROOT / 'artifacts/formal-recovery-20261126'
    out = root / 'fragment-staging-01/release-receipt.json'
    require(not out.exists(), 'E_OUTPUT_EXISTS', 'Release attempt already recorded')
    record = dict(status='waiting_for_successful_audit', driver_sha256=sha256(__file__),
        deleted_original_source=False, deleted_scientific_results=False)
    write_json(out, record)
    start = time.monotonic()
    try:
        report_path = root / 'fragment-qc-recovery-02/report.json'
        while read_json(report_path)['status'] in ('running', 'waiting_for_complete_ssd_staging'):
            require(time.monotonic() - start < 10800, 'E_TIMEOUT', 'Audit did not finish within three hours')
            time.sleep(10)
        report = read_json(report_path)
        require(report['status'] == 'passed', 'E_AUDIT', 'Keep the full working copy after failed audit')
        receipt_path = root / 'fragment-staging-01/receipt.json'
        receipt = read_json(receipt_path)
        target = Path(receipt['copy']).resolve()
        exact = (root / 'fragment-staging-01/multiome_10970.fragments.tsv.gz').resolve()
        original = Path(receipt['source']['path']).resolve()
        require(receipt['status'] == 'passed' and target == exact and original != target,
            'E_PATH', 'Refuse cleanup outside this exact generated working copy')
        expected = receipt['expected_sha256']
        require(sha256(original) == expected, 'E_CHECKSUM', 'Original archive must still pass checksum after USB failure')
        require(sha256(target) == expected, 'E_CHECKSUM', 'Generated working copy changed after audit')
        with process.runtime_session():
            p = process.run(['docker', 'ps', '-q'], capture_output=True, text=True, timeout=30)
            require(p.returncode == 0, 'E_RUNTIME_HOST', 'Cannot establish active mount inventory')
            if p.stdout.split():
                q = process.run(['docker', 'inspect', *p.stdout.split()], capture_output=True, text=True, timeout=30)
                require(q.returncode == 0, 'E_RUNTIME_HOST', 'Keep cache if active mount inventory is incomplete')
                linux_parent = '/mnt/e' + target.parent.as_posix()[2:]
                for container in json.loads(q.stdout):
                    for mount in container.get('Mounts', []):
                        source = mount.get('Source', '').rstrip('/')
                        require(source != linux_parent and not linux_parent.startswith(source + '/'),
                            'E_ACTIVE_INPUT', 'A running container still mounts this working copy or its parent')
        record.update(status='verified_ready_to_release', target=str(target), retained_original=str(original),
            sha256=expected, bytes=target.stat().st_size, audit_report_sha256=sha256(report_path),
            staging_receipt_sha256=sha256(receipt_path), source_rechecked_after_incident=True)
        write_json(out, record)
        target.unlink()
        record.update(status='passed_generated_copy_released', completed_utc=datetime.now(timezone.utc).isoformat())
    except Exception as exc:
        record.update(status='blocked_copy_retained', code=getattr(exc, 'code', 'E_RELEASE'), error=str(exc))
    write_json(out, record)
    print(record['status'], flush=True)


if __name__ == '__main__':
    main()
