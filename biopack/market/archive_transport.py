"""Load a verified archive through binary stdin, avoiding WSL drive-file reads."""
import hashlib
import re
import time
from pathlib import Path
from .oci import write_json
from .install import run_command


def load_archive(receipt, folder):
    expected=receipt['sha256']
    if not isinstance(expected,str) or not re.fullmatch('[0-9a-f]{64}',expected):
        raise ValueError('A SHA256 archive receipt is required')
    archive=Path(receipt['archive'])
    if archive.is_symlink() or not archive.is_file():raise ValueError('Archive must be a regular file')
    folder=Path(folder);folder.mkdir(parents=True)
    row={'status':'verifying','started':time.time(),'archive':str(archive),'expected_sha256':expected,
         'transport':'Binary archive stdin via biopack.process; no WSL drive-path read',
         'scientific_analysis':'not_run'}
    write_json(folder/'result.json',row)
    try:
        with archive.open('rb') as stream:
            actual=hashlib.file_digest(stream,'sha256').hexdigest()
            row.update(actual_sha256=actual,bytes=stream.tell(),hash_finished=time.time())
            if actual!=expected:raise ValueError('Archive checksum differs from the recorded receipt')
            if 'bytes' in receipt and receipt['bytes']!=row['bytes']:raise ValueError('Archive size differs from the recorded receipt')
            stream.seek(0)
            row.update(status='loading',load_started=time.time());write_json(folder/'result.json',row)
            run_command(['docker','load'],folder/'load.log',{'stdin_archive':str(archive),'stdin_sha256':actual},stdin=stream)
        row['status']='passed'
    except Exception as exc:
        row.update(status='failed',reason=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        row.update(finished=time.time(),seconds=time.time()-row['started']);write_json(folder/'result.json',row)
    return row
