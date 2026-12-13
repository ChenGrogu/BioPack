"""Test the local OpenSSH credential handoff without contacting a server."""
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from biopack import process
from biopack.common import BioPackError
from biopack.web import remote


@pytest.mark.parametrize('blank', [None, ''])
def test_empty_password_keeps_key_mode(blank):
    assert remote._ssh_args(2202, blank) == [*remote._SSH, '-p', '2202']
    with remote.askpass({}, blank) as env:
        assert env == {}


@pytest.mark.parametrize('invalid', ['a\x00b', 'a\rb', 'a\nb', '密' * 342, '\ud800'])
def test_unrepresentable_password_rejected_before_bootstrap(tmp_path, invalid):
    with pytest.raises(BioPackError) as exc:
        remote.connect_remote('fixture@127.0.0.1', 22, '/work', tmp_path/'missing.whl', invalid)
    assert exc.value.code == 'E_REMOTE_PASSWORD'


def invoke_helper(run, env):
    return run([sys.executable, '-I', '-S', '-B', env['BIOPACK_ASKPASS_SCRIPT']], env=env,
               capture_output=True, timeout=10, creationflags=getattr(process, 'CREATE_NO_WINDOW', 0))


def test_one_shot_helper_rejects_an_invalid_capability_and_replay():
    base = {k: v for k, v in os.environ.items() if k.upper() in {'SYSTEMROOT', 'TEMP', 'TMP', 'PATH'}}
    password = '  synthetic-密码-!%&  '
    with remote.askpass(base, password) as env:
        invalid = dict(env, BIOPACK_ASKPASS_CHALLENGE='00' * 32)
        response = invoke_helper(process.run, invalid)
        assert response.returncode and not response.stdout
        replay = invoke_helper(process.run, env)
        assert replay.returncode and not replay.stdout
    assert not Path(env['SSH_ASKPASS']).exists()


def test_password_setup_and_tunnel_use_separate_private_prompts(tmp_path, monkeypatch):
    wheel = tmp_path/'biopack_rna_atac-1-py3-none-any.whl'
    wheel.write_bytes(b'synthetic deployment')
    password = '  !%&$" 仅供测试  '
    real_run = process.run
    paths, pipes = [], []

    def check(argv, env):
        assert 'StrictHostKeyChecking=yes' in argv and 'BatchMode=no' in argv
        assert 'PreferredAuthentications=password' in argv and 'NumberOfPasswordPrompts=1' in argv
        assert 'PubkeyAuthentication=no' in argv and 'ProxyCommand=none' in argv
        assert env['SSH_ASKPASS_REQUIRE'] == 'force'
        helper = Path(env['SSH_ASKPASS'])
        assert password not in str(argv) and password not in str(env)
        assert password.encode() not in helper.read_bytes()
        assert env['BIOPACK_ASKPASS_PIPE'] not in pipes
        paths.append(helper)
        pipes.append(env['BIOPACK_ASKPASS_PIPE'])
        response = invoke_helper(real_run, env)
        assert response.returncode == 0 and response.stdout == password.encode() + b'\n'

    def boot(argv, **opts):
        assert opts['input'] == remote._payload('/work', wheel)
        assert password.encode() not in opts['input']
        check(argv, opts['env'])
        reply = b'BIOPACK_RESULT {"port":1700,"token":"' + b'x'*32 + b'"}'
        return SimpleNamespace(returncode=0, stdout=reply)

    def forward(ssh, opts, host, root, port, token):
        assert not paths[0].exists() and port == 1700
        check(ssh, opts['env'])
        return 'forwarded'

    monkeypatch.setattr(process, 'run', boot)
    monkeypatch.setattr(remote, '_forward', forward)
    assert remote.connect_remote('fixture@127.0.0.1', 22, '/work', wheel, password) == 'forwarded'
    assert len(paths) == 2 and all(not path.exists() for path in paths)


def test_auth_error_redacted_without_retry_or_forward(tmp_path, monkeypatch):
    wheel = tmp_path/'biopack_rna_atac-1-py3-none-any.whl'
    wheel.write_bytes(b'test')
    attempts = []
    password = 'synthetic-do-not-echo'

    def deny(argv, **opts):
        attempts.append(Path(opts['env']['SSH_ASKPASS']))
        return SimpleNamespace(returncode=255, stderr=b'Permission denied ' + password.encode())

    monkeypatch.setattr(process, 'run', deny)
    with pytest.raises(BioPackError) as exc:
        remote.connect_remote('fixture@127.0.0.1', 22, '/work', wheel, password)
    assert exc.value.code == 'E_REMOTE_AUTH' and password not in str(exc.value)
    assert len(attempts) == 1 and not attempts[0].exists()
