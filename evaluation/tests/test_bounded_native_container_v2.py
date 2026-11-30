import json
from types import SimpleNamespace
import pytest
from biopack.common import BioPackError
from evaluation import bounded_native_container_v2 as runner

IMAGE = 'sha256:' + 'a' * 64


def arrange(monkeypatch, exit_code=0, oom=False, wrong_owner=False):
    calls = []
    def native(cmd, log, timeout, record):
        calls.append(cmd)
        assert '--rm' not in cmd[:cmd.index('--entrypoint')]
        assert cmd[-1] == '--rm'  # Literal program argument must be preserved.
        assert '--verbose' in cmd
        record.update(container_name='owned', owner_label='token')
        return SimpleNamespace(returncode=exit_code)
    def transport(cmd, **kwargs):
        calls.append(cmd)
        if cmd[1] == 'inspect':
            return SimpleNamespace(returncode=0, stdout=json.dumps([dict(Image=IMAGE,
                Config=dict(Labels={'biopack.reference.owner': 'alien' if wrong_owner else 'token'}),
                State=dict(Running=False, ExitCode=exit_code, OOMKilled=oom))]))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(runner, 'original_run', native)
    monkeypatch.setattr(runner.process, 'run', transport)
    return calls


def invoke(record):
    return runner.run(['docker', 'run', '--rm', '--entrypoint', 'python', IMAGE,
                       'program.py', '--rm'], None, 30, record)


@pytest.mark.parametrize('exit_code,oom,error', [(137, False, 'E_RUNTIME_TERMINATED'),
                                                (137, True, 'E_MEMORY'), (124, False, 'E_TIMEOUT')])
def test_exit_reason_needs_real_state(monkeypatch, exit_code, oom, error):
    calls = arrange(monkeypatch, exit_code, oom); record = {}
    with pytest.raises(BioPackError) as exc: invoke(record)
    assert exc.value.code == error
    assert record['returncode'] == exit_code
    assert record['container_state']['OOMKilled'] == oom
    assert calls[-1] == ['docker', 'rm', '--force', 'owned']


def test_mismatched_owner_cannot_be_removed(monkeypatch):
    calls = arrange(monkeypatch, wrong_owner=True)
    with pytest.raises(BioPackError) as exc: invoke({})
    assert exc.value.code == 'E_OWNERSHIP'
    assert not any(cmd[:2] == ['docker', 'rm'] for cmd in calls)


def test_success_is_returned_after_state_and_cleanup(monkeypatch):
    arrange(monkeypatch); record = {}
    assert invoke(record).returncode == 0
    assert record['container_state']['ExitCode'] == 0
    assert record['retained_state_cleanup']['returncode'] == 0
