"""Remote controller boundaries. These tests do not use any SSH credentials."""
import hashlib
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from biopack import __version__, process
from biopack.common import BioPackError
from biopack.web import _remote_setup as setup
from biopack.web import remote


@pytest.fixture
def wheel(tmp_path):
    path = tmp_path / f'biopack_rna_atac-{__version__}-py3-none-any.whl'
    path.write_bytes(b'only the wheel\x00\xff')
    return path


@pytest.mark.parametrize('host,port,root', [
    ('-oProxyCommand=bad', 22, '/ok'), ('a@-oProxy', 22, '/ok'),
    ('a;id', 22, '/ok'), ('host\n', 22, '/ok'), ('host', True, '/ok'),
    ('alias', 65536, '/ok'), ('alias', 0, '/ok'), ('alias', 22, '~/tmp'),
    ('alias', 22, '/a/../b'), ('alias', 22, '//tmp'), ('alias', 22, '/'),
    ('alias', 22, r'C:\windows'), ('alias', 22, '/tmp/$HOME'),
    ('alias', 22, '/tmp\ncommand'), ('alias', 22, '/tmp/a,ro'),
])
def test_reject_invalid_destination_before_running_ssh(host, port, root, monkeypatch, wheel):
    monkeypatch.setattr(process, 'run', lambda *a, **kw: pytest.fail('unexpected SSH'))
    with pytest.raises(BioPackError):
        remote.connect_remote(host, port, root, wheel)


class Child:
    def __init__(self, output):
        self.stdin = io.BytesIO()
        self.stdout = io.BytesIO(output)
        self.returncode = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 1

    def wait(self, **kwargs):
        return self.returncode


def reply(**body):
    return SimpleNamespace(returncode=0, stdout=b'banner\nBIOPACK_RESULT ' + json.dumps(body).encode())


def test_connect_pinned_ssh_tunnel_and_close_only_tunnel(wheel, monkeypatch):
    token = 'x' * 43
    monkeypatch.setenv('BIOPACK_MODEL_API_KEY', 'cannot-send')
    monkeypatch.setenv('BIOPACK_ROOT', '/other')
    child = Child(b'welcome\nBIOPACK_READY\n')
    calls = []

    def run(argv, **kw):
        calls.append((argv, kw))
        return reply(token=token, port=53001)

    def start(argv, **kw):
        calls.append((argv, kw))
        return child

    monkeypatch.setattr(process, 'run', run)
    monkeypatch.setattr(process, 'Popen', start)
    target = remote.connect_remote('bio@my-alias', 2022, '/数据/Run 1/', wheel)
    assert target.alive() and target.token == token and token not in repr(target)
    assert target.root == '/数据/Run 1' and target.url.startswith('http://127.0.0.1:')
    assert len(calls) == 2
    for argv, kw in calls:
        assert argv[0] == 'ssh' and argv[-3:-1] == ['--', 'bio@my-alias']
        assert argv[argv.index('-p') + 1] == '2022'
        assert 'BatchMode=yes' in argv and 'StrictHostKeyChecking=yes' in argv
        assert 'ForwardAgent=no' in argv and 'ExitOnForwardFailure=yes' in argv
        assert 'shell' not in kw and 'BIOPACK_MODEL_API_KEY' not in kw['env']
        assert not any(target.root in arg or token in arg for arg in argv)
    assert f"127.0.0.1:{target.url.split(':')[-1]}:127.0.0.1:53001" in calls[1][0]
    payload = io.BytesIO(calls[0][1]['input'])
    assert payload.read(int(payload.readline())) == Path(setup.__file__).read_bytes()
    config = json.loads(payload.readline())
    assert config['root'] == target.root
    assert config['sha256'] == hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert payload.read() == wheel.read_bytes()
    target.close()
    assert not target.alive() and child.stdin.closed and child.stdout.closed
    assert len(calls) == 2


def test_tunnel_fails_closed_without_bound_marker(wheel, monkeypatch):
    child = Child(b'noise\n')
    monkeypatch.setattr(process, 'run', lambda *a, **kw: reply(token='x' * 43, port=1234))
    monkeypatch.setattr(process, 'Popen', lambda *a, **kw: child)
    with pytest.raises(BioPackError) as error:
        remote.connect_remote('alias', 22, '/workspace', wheel)
    assert error.value.code == 'E_REMOTE_TUNNEL'
    assert child.poll() is not None


@pytest.mark.parametrize('result,code', [
    (reply(port=70000, token='sensitive'), 'E_REMOTE_PROTOCOL'),
    (reply(port=2345, token='sensitive\n'), 'E_REMOTE_PROTOCOL'),
    (reply(error='docker', token='sensitive'), 'E_REMOTE_DOCKER'),
    (reply(error='sensitive'), 'E_REMOTE_PROTOCOL'),
    (SimpleNamespace(returncode=255, stderr=b'sensitive'), 'E_REMOTE_SSH'),
])
def test_invalid_handshake_does_not_disclose_output_or_open_port(result, code, monkeypatch, wheel):
    monkeypatch.setattr(process, 'run', lambda *a, **kw: result)
    monkeypatch.setattr(process, 'Popen', lambda *a, **kw: pytest.fail('unexpected forwarding'))
    with pytest.raises(BioPackError) as error:
        remote.connect_remote('alias', 22, '/workspace', wheel)
    assert error.value.code == code and 'sensitive' not in str(error.value)


def test_setup_reuse_requires_same_wheel(tmp_path, monkeypatch, wheel):
    cmds = []
    monkeypatch.setattr(setup, 'check_command', lambda argv, *args: cmds.append(argv))
    opts = {'name': wheel.name, 'sha256': hashlib.sha256(wheel.read_bytes()).hexdigest()}
    path = setup.prepare(tmp_path, wheel.read_bytes(), opts)
    assert any(c[-1].endswith('.whl[web,agent]') for c in cmds)
    assert path.is_relative_to(tmp_path) and 'venv' in cmds[0]
    cmds.clear()
    assert setup.prepare(tmp_path, wheel.read_bytes(), opts) == path
    with pytest.raises(SystemExit):
        setup.prepare(tmp_path, b'other', {**opts, 'sha256': 'another'})
    assert not cmds and (tmp_path / 'installed.json').is_file()


def test_wire_format_and_program_reject_tampered_wheel_before_setup(tmp_path, wheel):
    payload = remote._payload(str(tmp_path / 'new'), wheel) + b'tampered'
    # Execute the actual isolated Python bootstrap framing locally, without SSH.
    command = remote._BOOT.split("-c '")[1].split("'")[0]
    result = process.run([sys.executable, '-I', '-u', '-c', command], input=payload,
                         capture_output=True, timeout=15)
    with pytest.raises(BioPackError) as error:
        remote._parse(result)
    assert error.value.code == ('E_REMOTE_INSTALL' if sys.platform == 'linux' else 'E_REMOTE_PYTHON')
    assert not (tmp_path / 'new').exists()
