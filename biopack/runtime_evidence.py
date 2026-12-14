"""Preserve container reports before recording a host runtime failure.

    This module records evidence, never turns an exit or partial output into
    success. Symlinks are not read and oversized reports remain as raw files.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import uuid
from biopack.common import BioPackError


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read_report(output, name):
    root = Path(output).resolve()
    if name not in ('result.json', 'provenance.json'):
        raise BioPackError('E_PATH', 'Unknown runtime report name')
    path = root / name
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
        raise BioPackError('E_OUTPUT', 'Runtime report must be a regular file inside outputs: ' + name)
    if path.stat().st_size > 8 * 1024**2:
        raise BioPackError('E_OUTPUT', 'Runtime report exceeds the 8 MiB metadata limit: ' + name)
    try:
        value = json.loads(path.read_text(encoding='utf8'))
    except (UnicodeError, ValueError) as exc:
        raise BioPackError('E_OUTPUT', 'Malformed runtime report: ' + name) from exc
    if not isinstance(value, dict):
        raise BioPackError('E_OUTPUT', 'Runtime report must be a JSON object: ' + name)
    return value


def copy_runtime_log(output, source):
    """Copy an owned host log without following container-created links."""
    output = Path(output).resolve()
    folder = output / 'logs'
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        raise BioPackError('E_PATH', 'Output logs must be a directory inside outputs')
    folder.mkdir(exist_ok=True)
    if not folder.resolve().is_relative_to(output):
        raise BioPackError('E_PATH', 'Output logs escape the output directory')
    temporary = folder / ('.runtime-' + uuid.uuid4().hex + '.tmp')
    try:
        try:
            stream = temporary.open('xb')
        except PermissionError:
            # UID 65532 owns logs/ on native Linux and NFS. The immutable raw
            # log was already copied by preserve_reports. Keep the convenience
            # copy in a new controller-owned directory without changing ACLs.
            folder = output / ('host-logs-' + uuid.uuid4().hex)
            folder.mkdir(mode=0o700)
            temporary = folder / 'runtime.tmp'
            stream = temporary.open('xb')
        with stream, Path(source).open('rb') as raw:
            shutil.copyfileobj(raw, stream)
        os.replace(temporary, folder / 'runtime.log')
    finally:
        if temporary.exists(): temporary.unlink()


def atomic_json(path, value):
    """Replace the output leaf itself; never follow an existing file symlink."""
    path = Path(path)
    temporary = path.with_name('.' + path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('x', encoding='utf8') as stream:
            json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
            stream.write('\n')
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def preserve_reports(output, runtime_log=None):
    output = Path(output).resolve()
    folder = output / ('runtime-evidence-' + uuid.uuid4().hex)
    folder.mkdir(exist_ok=False)
    entries, parsed = {}, {}
    for name in ('result.json', 'provenance.json'):
        source = output / name
        if not source.exists() and not source.is_symlink():
            entries[name] = {'status': 'absent'}
            continue
        if source.is_symlink() or not source.is_file() or not source.resolve().is_relative_to(output):
            entries[name] = {'status': 'untrusted_path_not_read'}
            continue
        target = folder / name
        # A regular produced report is preserved by a same-directory-tree move,
        # not read and rewritten. This also avoids duplicating a large report.
        os.replace(source, target)
        entries[name] = {'status': 'preserved', 'path': target.relative_to(output).as_posix(),
                         'sha256': digest(target), 'size_bytes': target.stat().st_size}
        if target.stat().st_size <= 8 * 1024**2:
            try:
                value = json.loads(target.read_text(encoding='utf8'))
                if isinstance(value, dict): parsed[name] = value
            except (UnicodeError, ValueError):
                entries[name]['metadata_parse'] = 'invalid_json_raw_preserved'
        else:
            entries[name]['metadata_parse'] = 'not_read_size_limit'
    if runtime_log is not None and Path(runtime_log).is_file():
        target = folder / 'runtime.log'
        shutil.copyfile(runtime_log, target)
        entries['runtime.log'] = {'path': target.relative_to(output).as_posix(),
                                  'sha256': digest(target)}
    return entries, parsed
