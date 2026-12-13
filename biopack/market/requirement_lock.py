"""Pin floating GitHub requirements in a copy of one verified Python sdist."""
from hashlib import sha256
import gzip
import io
from pathlib import PurePosixPath
import re
import tarfile


def pin_archive(path, lock):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != lock['archive_sha256']:
        raise ValueError('Dependency lock does not belong to this source archive')
    output = io.BytesIO()
    changes = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as source, \
            tarfile.open(fileobj=output, mode='w') as dest:
        files = set()
        for item in source:
            name = PurePosixPath(item.name)
            if (name.is_absolute() or '..' in name.parts or name in files
                    or not (item.isfile() or item.isdir())):
                raise ValueError('Unsafe or ambiguous dependency archive')
            files.add(name)
            data = source.extractfile(item) if item.isfile() else None
            if len(name.parts) == 2 and name.name == 'requirements.txt':
                body = data.read()
                if changes or sha256(body).hexdigest() != lock['requirements_sha256']:
                    raise ValueError('Dependency file changed')
                lines = body.decode('utf8').splitlines(keepends=True)
                for old, pin in lock['pins'].items():
                    m = re.fullmatch(r'([A-Za-z0-9_.-]+) @ git\+https://github\.com/'
                                     r'([A-Za-z0-9_-]+/[A-Za-z0-9_-]+)(?:@(?:main|master))?', old)
                    if (not m or not re.fullmatch('[a-f0-9]{40}', pin['commit'])
                            or not re.fullmatch('[a-f0-9]{64}', pin['sha256'])):
                        raise ValueError('Invalid dependency pin')
                    pos, = [i for i, line in enumerate(lines) if line.rstrip('\r\n') == old]
                    new = (m[1] + ' @ https://codeload.github.com/' + m[2] + '/tar.gz/'
                           + pin['commit'] + '#sha256=' + pin['sha256'])
                    # Versioneer projects can need Git history to compute their release version.
                    if pin.get('transport') == 'git':
                        new = m[1] + ' @ git+https://github.com/' + m[2] + '@' + pin['commit']
                    elif pin.get('transport', 'archive') != 'archive':
                        raise ValueError('Unknown dependency transport')
                    changes[old] = new
                    lines[pos] = new + lines[pos][len(old):]
                body = ''.join(lines).encode('utf8')
                item.size = len(body)
                item.pax_headers.pop('size', None)
                data = io.BytesIO(body)
            dest.addfile(item, data)
    if not changes:
        raise ValueError('Missing pinned requirements')
    result = gzip.compress(output.getvalue(), mtime=0)
    return result, {'source_sha256': lock['archive_sha256'], 'changes': changes,
                    'locked_archive_sha256': sha256(result).hexdigest(), 'basis': lock['basis']}
