import json
from types import SimpleNamespace
import pytest
from biopack.common import BioPackError
from evaluation import bounded_native_container_v3 as runner

IMAGE = 'sha256:' + 'b' * 64
COMMAND = ['docker', 'run', '--rm', '--entrypoint', 'python', IMAGE, '-c', 'pass']


def transport(monkeypatch, record, *, code=0, inspect_timeout=False, wrong_owner=False, oom=False):
    calls = []
    def run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[1] == 'run': return SimpleNamespace(returncode=code)
        if cmd[1] == 'inspect':
            if inspect_timeout: raise runner.process.TimeoutExpired(cmd, 30)
            return SimpleNamespace(returncode=0, stdout=json.dumps([dict(Image=IMAGE,
                Config=dict(Labels={'biopack.reference.owner': 'alien' if wrong_owner else record['owner_label']}),
                State=dict(Running=False, ExitCode=code, OOMKilled=oom))]))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(runner.process, 'run', run)
    return calls


def test_ownership_checkpoint_precedes_launch(monkeypatch):
    record = {}; calls = transport(monkeypatch, record); saved = []
    def checkpoint(): saved.append((len(calls), record.copy()))
    assert runner.run(COMMAND, None, 30, record, checkpoint=checkpoint).returncode == 0
    assert saved[0][0] == 0 and saved[0][1]['owner_label'] and saved[0][1]['command']
    assert record['state_capture']['status'] == 'passed'


def test_inspect_timeout_does_not_erase_primary_exit(monkeypatch):
    record = {}; calls = transport(monkeypatch, record, code=1, inspect_timeout=True)
    with pytest.raises(BioPackError) as exc: runner.run(COMMAND, None, 30, record)
    assert exc.value.code == 'E_RUNTIME_HOST'
    assert record['returncode'] == 1 and record['state_capture']['kind'] == 'TimeoutExpired'
    assert not any(c[:2] == ['docker', 'rm'] for c in calls)


def test_ownership_mismatch_never_removes(monkeypatch):
    record = {}; calls = transport(monkeypatch, record, wrong_owner=True)
    with pytest.raises(BioPackError) as exc: runner.run(COMMAND, None, 30, record)
    assert exc.value.code == 'E_OWNERSHIP'
    assert not any(c[:2] == ['docker', 'rm'] for c in calls)


@pytest.mark.parametrize('code,oom,expected', [(137,False,'E_RUNTIME_TERMINATED'),
                                              (137,True,'E_MEMORY'),(124,False,'E_TIMEOUT')])
def test_signal_classification(monkeypatch, code, oom, expected):
    record = {}; transport(monkeypatch, record, code=code, oom=oom)
    with pytest.raises(BioPackError) as exc: runner.run(COMMAND, None, 30, record)
    assert exc.value.code == expected
