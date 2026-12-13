"""Controller-side checks for the optional Linux Python bootstrap."""
from contextlib import contextmanager
import hashlib
import io
from types import SimpleNamespace

import pytest

from biopack import process
from biopack.common import BioPackError
from biopack.web import remote
from evaluation.tests.test_remote_workspace import Child, reply, wheel


def need_python():
    return SimpleNamespace(returncode=0, stdout=b'BIOPACK_RESULT {"error":"need_python"}\n', stderr=b'')


def test_missing_python_resends_the_original_payload_with_fresh_ssh_prompts(wheel, monkeypatch):
    archive = b'\x1f\x8b\x00\xff\nsynthetic archive'
    password = 'one-use synthetic 密码'
    payload = remote._payload('/数据/Run 1', wheel)
    calls, prompts, uploads = [], [], []
    child = Child(b'BIOPACK_READY\n')

    @contextmanager
    def askpass(env, secret):
        assert secret == password and len(prompts) == 2 * len(calls)
        ident = str(len(calls))
        prompts.append(('open', ident))
        try:
            yield dict(env, SSH_ASKPASS=ident)
        finally:
            prompts.append(('close', ident))

    def run(argv, **opts):
        assert opts['env']['SSH_ASKPASS'] == str(len(calls))
        assert argv[-3:-1] == ['--', 'bio@server']
        assert 'StrictHostKeyChecking=yes' in argv and 'ProxyCommand=none' in argv
        assert password not in str(argv) and password not in str(opts['env'])
        assert password.encode() not in opts.get('input', b'')
        calls.append(argv[-1])
        if len(calls) == 1:
            assert argv[-1] == remote._BOOT and opts['input'] == payload
            return need_python()
        if len(calls) == 2:
            assert argv[-1] == remote._BOOT_PORTABLE and opts['input'] == archive + payload
            return reply(port=14000, token='x' * 43)
        assert '-L' in argv and argv[-1] == remote._READY
        return child

    def portable_archive(path):
        assert calls == [remote._BOOT] and prompts[-1] == ('close', '0')
        uploads.append(path)
        return archive

    monkeypatch.setattr(remote, 'askpass', askpass)
    monkeypatch.setattr(remote, 'portable_archive', portable_archive)
    monkeypatch.setattr(process, 'run', run)
    monkeypatch.setattr(process, 'Popen', run)
    target = remote.connect_remote('bio@server', 22, '/数据/Run 1', wheel, password)
    try:
        assert target.alive() and uploads == [wheel]
        assert calls == [remote._BOOT, remote._BOOT_PORTABLE, remote._READY]
        assert prompts == [(action, str(i)) for i in range(3) for action in ('open', 'close')]
    finally:
        target.close()


@pytest.mark.parametrize('stage', ['probe', 'upload'])
@pytest.mark.parametrize('error', ['python_integrity', 'python_unsupported', 'python_storage', 'python_tools'])
def test_portable_errors_are_redacted_and_terminal(wheel, monkeypatch, stage, error):
    calls, archives = [], []

    def run(argv, **opts):
        calls.append(argv[-1])
        if len(calls) == 1 and stage == 'upload':
            return need_python()
        return reply(error=error, detail='sensitive remote data')

    def archive(path):
        archives.append(path)
        return b'archive'

    monkeypatch.setattr(remote, 'portable_archive', archive)
    monkeypatch.setattr(process, 'run', run)
    monkeypatch.setattr(process, 'Popen', lambda *a, **k: pytest.fail('unexpected tunnel'))
    with pytest.raises(BioPackError) as exc:
        remote.connect_remote('alias', 22, '/data', wheel)
    assert exc.value.code == 'E_REMOTE_' + error.upper()
    assert 'sensitive remote data' not in str(exc.value)
    assert calls == ([remote._BOOT] if stage == 'probe' else [remote._BOOT, remote._BOOT_PORTABLE])
    assert archives == ([] if stage == 'probe' else [wheel])


def test_failed_ssh_cannot_request_a_python_upload(wheel, monkeypatch):
    result = need_python()
    result.returncode = 127
    result.stderr = b'sensitive remote data'
    monkeypatch.setattr(process, 'run', lambda *a, **k: result)
    monkeypatch.setattr(remote, 'portable_archive', lambda *a: pytest.fail('unexpected upload'))
    monkeypatch.setattr(process, 'Popen', lambda *a, **k: pytest.fail('unexpected tunnel'))
    with pytest.raises(BioPackError) as exc:
        remote.connect_remote('alias', 22, '/data', wheel)
    assert 'sensitive remote data' not in str(exc.value)


def test_shipped_archive_tamper_fails_closed(wheel, monkeypatch):
    runtime = remote.runtime
    (wheel.parent / runtime.ARCHIVE).write_bytes(b'broken')
    monkeypatch.setattr(runtime.urllib.request, 'urlopen', lambda *a, **kw: pytest.fail('unexpected network'))
    with pytest.raises(BioPackError) as exc:
        remote.portable_archive(wheel)
    assert exc.value.code == 'E_REMOTE_PYTHON_INTEGRITY'


@pytest.mark.parametrize('received', [b'valid', b'wrong', b'valid-more'])
def test_download_only_from_pinned_url_with_size_and_hash_checks(received, wheel, monkeypatch):
    runtime = remote.runtime
    monkeypatch.setattr(runtime, 'SIZE', 5)
    monkeypatch.setattr(runtime, 'SHA256', hashlib.sha256(b'valid').hexdigest())

    def download(url, timeout):
        assert url.startswith('https://github.com/astral-sh/python-build-standalone/releases/download/')
        assert timeout > 0
        response = io.BytesIO(received)
        response.geturl = lambda: 'https://release-assets.githubusercontent.com/archive'
        return response

    monkeypatch.setattr(runtime.urllib.request, 'urlopen', download)
    if received == b'valid':
        assert remote.portable_archive(wheel) == received
    else:
        with pytest.raises(BioPackError) as exc:
            remote.portable_archive(wheel)
        assert exc.value.code == 'E_REMOTE_PYTHON_INTEGRITY'


def test_duplicate_request_cannot_trigger_another_upload(monkeypatch, wheel):
    uploads = []
    monkeypatch.setattr(process, 'run', lambda *a, **kw: need_python())
    monkeypatch.setattr(remote, 'portable_archive', lambda w: uploads.append(w) or b'archive')
    with pytest.raises(BioPackError) as exc:
        remote.connect_remote('alias', 22, '/work', wheel)
    assert exc.value.code == 'E_REMOTE_PROTOCOL'
    assert uploads == [wheel]
