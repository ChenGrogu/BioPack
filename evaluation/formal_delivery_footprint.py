"""Describe shared, already-verified delivery files without a speed claim.

Archive checksums are inherited explicitly from the actual delivery receipt.
This inventory rechecks descriptor hashes and file sizes, not whole images.
Logical bytes are not filesystem allocation or measured transfer savings.
"""
import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json, write_json, sha256, require


def inventory(delivery, output):
    delivery = Path(delivery).resolve()
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    index = delivery / 'delivery-index.json'
    captured = output / 'delivery-index.snapshot.json'
    captured.write_bytes(index.read_bytes())
    document = read_json(captured)
    require(document['status'] == 'prepared_shared_artifacts_not_new_runtime_validation',
            'E_DELIVERY', 'A completed, verified packaging receipt is required')
    rows = []
    for group in document['groups']:
        folder = (delivery / group['folder']).resolve()
        require(folder.is_relative_to(delivery), 'E_PATH', 'Environment escapes delivery')
        methods = group['methods']
        for method in methods:
            bundle = (folder / method['bundle']).resolve()
            require(bundle.is_relative_to(folder) and sha256(bundle) == method['sha256'],
                    'E_CHECKSUM', 'Method descriptor changed')
        for kind, artifact in group['artifacts'].items():
            path = (folder / artifact['path']).resolve()
            require(path.is_relative_to(folder), 'E_PATH', 'Artifact escapes environment')
            stat = path.stat()
            require(stat.st_size == artifact['size_bytes'], 'E_SIZE', 'Archive size changed')
            rows.append(dict(environment=group['folder'], image_id=group['image_id'],
                             interface_id=group['contract_id'], format=kind,
                             methods=';'.join(m['tool_id'] for m in methods),
                             method_count=len(methods), file=str(path), logical_bytes=stat.st_size,
                             recorded_sha256=artifact['sha256'],
                             observed_hardlink_count=stat.st_nlink,
                             hypothetical_per_method_copy_bytes=stat.st_size * len(methods)))
    with (output / 'shared-artifacts.tsv').open('w', encoding='utf8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter='\t')
        writer.writeheader()
        writer.writerows(rows)
    record = dict(status='descriptive_inventory', observed_utc=datetime.now(timezone.utc).isoformat(),
                  source=str(index), source_snapshot_sha256=sha256(captured),
                  script_sha256=sha256(__file__), methods=sum(len(g['methods']) for g in document['groups']),
                  shared_environments=len(document['groups']), delivered_archive_files=len(rows),
                  shared_logical_bytes=sum(r['logical_bytes'] for r in rows),
                  hypothetical_one_copy_per_method_bytes=sum(r['hypothetical_per_method_copy_bytes'] for r in rows),
                  verification='Actual descriptor SHA256 and archive sizes rechecked; archive SHA256 inherited from delivery receipt',
                  actual_disk_allocation_bytes=None, measured_network_transfer_bytes=None,
                  measured_build_time_saving_seconds=None, new_scientific_runs=0,
                  limitations=['Hypothetical duplicated bytes are arithmetic, not an executed baseline',
                               'Hardlinks are aliases, not independent backups',
                               'Shared image grouping does not imply scientific request compatibility without prerequisites',
                               'This inventory does not validate the standalone launcher or target HPC'])
    write_json(output / 'report.json', record)
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--delivery', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    print(inventory(args.delivery, args.output))
