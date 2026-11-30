"""Atomically hard-link verified identical, immutable project image archives.

Logical files and bundle checksums remain intact. Linked paths are explicitly
not independent physical backups. New versions must use new artifact paths.
"""
from pathlib import Path
import os
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from evaluation.experiment_storage import active_mounts
from biopack import process


def check_paths(root, paths, expected):
    root = Path(root).resolve()
    require(len(paths) >= 2, 'E_PATH', 'At least two declared immutable paths required')
    resolved = []
    for value in paths:
        raw = Path(value)
        p = raw.resolve()
        require(not raw.is_symlink() and p.is_relative_to(root) and p.is_file(), 'E_PATH', 'Archive must remain inside the specified project directory')
        require(p.name in ('image.docker.tar', 'image.sif'), 'E_PATH', 'Only declared immutable OCI/SIF archives')
        require(sha256(p) == expected, 'E_CHECKSUM', 'Actual image differs from immutable bundle receipt')
        resolved.append(p)
    require(len(set(resolved)) == len(resolved), 'E_PATH', 'Repeated path')
    require(len({p.stat().st_dev for p in resolved}) == 1, 'E_PATH', 'Hard links require the same filesystem')
    return resolved


def link_identical(root, canonical, target, expected):
    canonical, target = check_paths(root, [canonical, target], expected)
    if os.path.samefile(canonical, target):
        return dict(status='already_shared', canonical=str(canonical), target=str(target), sha256=expected)
    temporary = target.with_name(target.name + '.biopack-hardlink-tmp')
    require(not temporary.exists(), 'E_OUTPUT_EXISTS', 'Hard-link replacement already exists')
    before = dict(bytes=target.stat().st_size, file_id=target.stat().st_ino)
    os.link(canonical, temporary)
    try:
        require(os.path.samefile(canonical, temporary) and sha256(temporary) == expected, 'E_CHECKSUM', 'Replacement verification failed')
        # Both resolved paths were checked inside the named project directory.
        # Atomic rename retains the original path; canonical identical bytes exist.
        os.replace(temporary, target)
    finally:
        if temporary.exists() and os.path.samefile(temporary, canonical): temporary.unlink()
    require(os.path.samefile(canonical, target) and sha256(target) == expected, 'E_CHECKSUM', 'Post-replacement identity/hash mismatch')
    return dict(status='passed_shared_immutable_bytes', canonical=str(canonical), target=str(target), sha256=expected,
                before=before, shared_file_id=target.stat().st_ino, separate_file_payload_bytes_removed=before['bytes'])


def main():
    root = ROOT / 'artifacts/irena-delivery/methods'
    out = ROOT / 'artifacts/formal-recovery-20261126/immutable-image-storage-01'
    out.mkdir(exist_ok=False)
    folders = ['grn', 'modules', 'module_network', 'refinement', 'trajectory']
    bundles = {name: read_json(root / name / 'bundle.json') for name in folders}
    hashes = {str(root / name / 'bundle.json'): sha256(root / name / 'bundle.json') for name in folders}
    record = dict(status='verifying_all_existing_images', driver_sha256=sha256(__file__), bundles_before=hashes, groups=[],
        policy='Identical immutable image payloads share NTFS file identity. Paths, bytes, image versions, user jobs, logs and results remain; these aliases are not independent physical backups.')
    write_json(out / 'report.json', record)
    try:
        verified = []
        for role in ['docker_archive', 'sif']:
            expected = bundles[folders[0]]['artifacts'][role]['sha256']
            require(all(b['artifacts'][role]['sha256'] == expected for b in bundles.values()), 'E_IMAGE', 'Different image versions must stay separate')
            paths = [root / name / bundles[name]['artifacts'][role]['path'] for name in folders]
            verified.append((role, expected, check_paths(root, paths, expected)))
        with process.runtime_session(): mounts = active_mounts()
        for _, _, paths in verified:
            for p in paths:
                linux = process.linux_path(str(p)).replace('\\', '/')
                require(not any(linux == m or linux.startswith(m + '/') for m in mounts), 'E_ACTIVE_IMAGE', 'An active container mounts this image or parent')
        record['status'] = 'linking_verified_archives'; write_json(out / 'report.json', record)
        for role, expected, paths in verified:
            group = dict(role=role, sha256=expected, canonical=str(paths[0]), changes=[])
            record['groups'].append(group)
            for target in paths[1:]:
                group['changes'].append(link_identical(root, paths[0], target, expected))
                write_json(out / 'report.json', record)
            # Protect the shared immutable bytes against accidental in-place edits.
            paths[0].chmod(stat.S_IREAD)
            group['read_only'] = True
            group['shared_file_id'] = paths[0].stat().st_ino
            group['link_count'] = paths[0].stat().st_nlink
            require(all(os.path.samefile(paths[0], p) and sha256(p) == expected for p in paths), 'E_CHECKSUM', 'Final image byte verification failed')
        require(all(sha256(p) == expected for p, expected in hashes.items()), 'E_CHECKSUM', 'Bundle metadata unexpectedly changed')
        record.update(status='passed', unique_image_payloads=2, logical_image_paths=10,
            separate_file_payload_bytes_removed=sum(c.get('separate_file_payload_bytes_removed', 0) for g in record['groups'] for c in g['changes']))
    except Exception as exc:
        record.update(status='incomplete_check_recorded_paths', code=getattr(exc, 'code', 'E_STORAGE'), error=str(exc))
    write_json(out / 'report.json', record)
    print({k:record.get(k) for k in ['status', 'unique_image_payloads', 'logical_image_paths', 'separate_file_payload_bytes_removed', 'error']}, flush=True)


if __name__ == '__main__':
    main()
