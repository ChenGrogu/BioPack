import hashlib
import io
import tarfile

import pytest

from biopack.market.requirement_lock import pin_archive


@pytest.mark.parametrize('failure', [None, 'archive', 'requirements', 'other', 'unrelated', 'malformed', 'transport'])
def test_frozen_dependency_only(tmp_path, failure):
    src = tmp_path/'source.tar.gz'
    entry = 'example @ git+https://github.com/owner/repo@main'
    requirements = ('numpy==1.26.4\n' + entry + '\n').encode()
    with tarfile.open(src, 'w:gz') as f:
        for name, data in [('requirements.txt', requirements), ('example.py', b'# unchanged')]:
            item = tarfile.TarInfo('root/' + name)
            item.size = len(data)
            f.addfile(item, io.BytesIO(data))
    old = src.read_bytes()
    key = {'other':entry + '2', 'unrelated':'numpy==1.26.4'}.get(failure, entry)
    lock = dict(archive_sha256=hashlib.sha256(old).hexdigest(),
                requirements_sha256=hashlib.sha256(requirements).hexdigest(),
                basis='release', pins={key:dict(commit='a'*40, sha256='b'*64)})
    if failure in ('archive', 'requirements'):
        lock[failure+'_sha256'] = 'f'*64
    if failure == 'malformed':
        lock['pins'][key]['commit'] = 'branch'
    if failure == 'transport':
        lock['pins'][key]['transport'] = 'local'
    if failure:
        with pytest.raises(ValueError):
            pin_archive(src, lock)
    else:
        built, change = pin_archive(src, lock)
        with tarfile.open(fileobj=io.BytesIO(built)) as f:
            assert f.extractfile('root/example.py').read() == b'# unchanged'
            assert f.extractfile('root/requirements.txt').read().decode() == (
                'numpy==1.26.4\nexample @ https://codeload.github.com/owner/repo/tar.gz/'
                + 'a'*40 + '#sha256=' + 'b'*64 + '\n')
        assert change['locked_archive_sha256'] == hashlib.sha256(built).hexdigest()
        lock['pins'][key]['transport'] = 'git'
        git_built, _ = pin_archive(src, lock)
        with tarfile.open(fileobj=io.BytesIO(git_built)) as f:
            assert f.extractfile('root/requirements.txt').read().decode() == (
                'numpy==1.26.4\nexample @ git+https://github.com/owner/repo@' + 'a'*40 + '\n')
    assert src.read_bytes() == old
