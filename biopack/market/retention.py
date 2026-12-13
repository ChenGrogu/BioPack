"""Retire transient files from a single completed installation, never from a queue."""
from pathlib import Path
import hashlib
import re
import stat
import tarfile

from . import scope
from .oci import Store, digest, read_json


def _local(path, parent, directory=False):
    """Reject junctions, links and unexpected entries before the first deletion."""
    attrs = path.lstat()
    if (getattr(attrs, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or path.is_symlink() or path.resolve().parent != parent
            or not (path.is_dir() if directory else path.is_file())):
        raise ValueError('Unsafe retention path: ' + str(path))
    return path


def retire(root, attempt):
    root = Path(root).resolve(strict=True)
    directory = Path(attempt).absolute()
    env = directory.parent.name
    if (not re.fullmatch(r'[0-9a-f]{20}(?:--[a-z0-9-]{1,49})?', env)
            or not re.fullmatch(r'[0-9]{3,}', directory.name)
            or directory != root / 'installations' / env / directory.name):
        raise ValueError('Not a campaign installation directory')
    _local(root / 'installations', root, True)
    _local(directory.parent, root / 'installations', True)
    _local(directory, directory.parent, True)
    row = read_json(_local(directory / 'attempt.json', directory))
    if row.get('status') != 'installation_checked' or row.get('environment_id') != env:
        raise ValueError('Retain unfinished and failed attempts')
    key = row['software_id']
    if key != env.split('--')[0]:
        raise ValueError('Installation software mismatch')
    device = 'gpu' if row.get('gpu_requested') else 'cpu'
    if scope.existing(root, key, device) != row or Path(row['attempt']).resolve() != directory:
        raise ValueError('Missing or mismatched successful installation')
    _local(directory / 'software-inventory.json', directory)
    if device == 'gpu' and read_json(_local(directory / 'gpu-result.json', directory))['status'] != 'passed':
        raise ValueError('GPU test is incomplete')
    receipt = row['oci_receipt']
    if (receipt['descriptor']['digest'] != row['image_id']
            or Store(root / 'oci-store').closure(receipt['descriptor']) != receipt['blobs']):
        raise ValueError('OCI content did not pass verification')
    paths = []
    archive = directory / 'context.tar'
    folder = directory / 'context'
    if archive.exists():
        if digest(_local(archive, directory)) != row['context_sha256']:
            raise ValueError('Build context changed')
        paths.append(archive)
    if folder.exists():
        _local(folder, directory, True)
        with tarfile.open(archive, 'r:') as stored:
            members = {m.name: m for m in stored.getmembers() if m.isfile()}
            for path in folder.iterdir():
                _local(path, folder)
                if path.name not in members or members[path.name].size != path.stat().st_size:
                    raise ValueError('Unexpected build context file')
                with stored.extractfile(members[path.name]) as stream:
                    if hashlib.file_digest(stream, 'sha256').hexdigest() != digest(path):
                        raise ValueError('Build input was edited')
                paths.append(path)
    for name in ('build.log', 'offline-probe.log', 'offline-probe.stderr.log', 'export.log',
                 'content-transfer.stderr.log', 'gpu-probe.log', 'gpu-probe.stderr.log',
                 'cuda-package.log', 'cuda-package.stderr.log'):
        path = directory / name
        if path.exists():
            paths.append(_local(path, directory))
    size = sum(p.stat().st_size for p in paths)
    for path in reversed(paths):
        path.unlink()
    if folder.exists():
        folder.rmdir()
    return {'reference': receipt['reference'], 'files_removed': len(paths), 'logical_bytes': size,
            'verified_blobs': len(receipt['blobs'])}
