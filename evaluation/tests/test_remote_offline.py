import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest
from biopack import runtime_evidence
from biopack.common import BioPackError
from biopack.web import _remote_setup as setup, core_setup, remote


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def kit(tmp_path, monkeypatch):
    wheel = tmp_path / 'biopack_rna_atac-1-py3-none-any.whl'
    wheel.write_bytes(b'program')
    info = dict(version=remote.__version__, wheel=sha(b'program'), deps=sha(b'zip'), core=sha(b'tar'))
    raw = json.dumps(info).encode()
    (tmp_path/'offline.json').write_bytes(raw)
    (tmp_path/'linux-wheels.zip').write_bytes(b'zip')
    (tmp_path/'linux-core.tar').write_bytes(b'tar')
    monkeypatch.setenv('BIOPACK_OFFLINE_SHA256', sha(raw))
    return wheel


def test_manifest_bound_to_launch_and_wheel(kit):
    assert remote.offline_manifest(kit)['wheel'] == sha(b'program')
    kit.write_bytes(b'different')
    with pytest.raises(BioPackError):
        remote.offline_manifest(kit)
    kit.write_bytes(b'program')
    (kit.parent/'offline.json').write_bytes(b'{}')
    with pytest.raises(BioPackError):
        remote.offline_manifest(kit)


def test_offline_transfer_checks_bytes_and_duplicate_requests(kit, monkeypatch):
    calls = []

    def ssh(argv, **kw):
        calls.append(kw['stdin'].read() if 'stdin' in kw else kw['input'])
        return SimpleNamespace(returncode=0, stdout=b'BIOPACK_RESULT {"error": "need_deps"}', stderr=b'')

    monkeypatch.setattr(remote.process, 'run', ssh)
    with pytest.raises(BioPackError, match='连接信息'):
        remote.connect_remote('alias', 22, '/work', kit)
    assert len(calls) == 2 and calls[1].endswith(b'programzip')
    (kit.parent/'linux-wheels.zip').write_bytes(b'corrupt')
    with pytest.raises(BioPackError) as exc:
        remote.connect_remote('alias', 22, '/work', kit)
    assert exc.value.code == 'E_REMOTE_OFFLINE' and len(calls) == 3


@pytest.mark.parametrize('name', ['../bad.whl', 'C:/bad.whl', 'x.py', 'etc/a.whl', 'x\\z.whl'])
def test_no_archive_path_escape(tmp_path, name):
    path = tmp_path/'archive'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr(name, b'no')
    with pytest.raises(SystemExit):
        setup.unpack_wheels(path)
    assert not (tmp_path/'bad.whl').exists()


def test_interrupted_upload_is_never_installed(tmp_path, monkeypatch):
    monkeypatch.setattr(setup.sys, 'stdin', SimpleNamespace(buffer=io.BytesIO(b'truncated')))
    with pytest.raises(SystemExit):
        with setup.receive(tmp_path, {'transfer':'core', 'offline':{'core':sha(b'full')}}, 'core'):
            pytest.fail('unchecked content exposed')
    assert not list(tmp_path.iterdir())


def test_import_never_replaces_existing_tag(tmp_path, monkeypatch):
    tag = 'biopack/core:studio-' + 'a'*32
    expected = 'sha256:' + '1'*64
    monkeypatch.setattr(core_setup, 'inspect', lambda _: 'sha256:' + '2'*64)
    monkeypatch.setattr(core_setup.process, 'run', lambda *a, **kw: pytest.fail('unexpected load'))
    with pytest.raises(BioPackError):
        core_setup.import_core(tmp_path, tag, expected, 'a'*64)
    assert not (tmp_path/'core.json').exists()
    monkeypatch.setattr(core_setup, 'inspect', lambda _: expected)
    core_setup.import_core(tmp_path, tag, expected, 'a'*64)
    assert json.loads((tmp_path/'core.json').read_bytes())['image_id'] == expected


def test_native_log_owner_and_untrusted_symlink(tmp_path, monkeypatch):
    source = tmp_path/'stdout'
    source.write_bytes(b'original')
    output = tmp_path/'out'
    logs = output/'logs'
    logs.mkdir(parents=True)
    original = Path.open
    def access(path, mode='r', *args, **kwargs):
        if path.parent == logs and mode == 'xb':
            raise PermissionError('non-owner')
        return original(path, mode, *args, **kwargs)
    monkeypatch.setattr(Path, 'open', access)
    runtime_evidence.copy_runtime_log(output, source)
    assert [p.read_bytes() for p in output.glob('host-logs-*/runtime.log')] == [b'original']
    monkeypatch.setattr(Path, 'is_symlink', lambda p: p == logs)
    with pytest.raises(BioPackError):
        runtime_evidence.copy_runtime_log(output, source)
