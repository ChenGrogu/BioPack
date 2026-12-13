import io
import os
from types import SimpleNamespace

import pytest

from biopack import process
from biopack.common import BioPackError


@pytest.fixture
def activity(monkeypatch):
    calls = []
    starts = []
    keeper = SimpleNamespace(stdin=io.BytesIO(), poll=lambda: None, wait=lambda **kw: 0)
    image_id = 'sha256:' + 'a' * 64

    def run(args, **kwargs):
        calls.append(args)
        if args[1:3] == ['image', 'inspect']:
            return SimpleNamespace(returncode=0, stdout=image_id, stderr='')
        if args[-1] == '{{.State.Running}}':
            return SimpleNamespace(returncode=0, stdout='true', stderr='')
        return SimpleNamespace(returncode=1, stdout='', stderr='Error: No such object')

    def popen(args, **kwargs):
        starts.append((args, kwargs))
        return keeper

    monkeypatch.setattr(process, 'run', run)
    monkeypatch.setattr(process, 'Popen', popen)
    monkeypatch.setenv('BIOPACK_JOB_MODEL_API_KEY', 'private-test-key')
    monkeypatch.setenv('BIOPACK_CONSOLE_JOB_ID', 'fixture-job')
    return SimpleNamespace(calls=calls, starts=starts, keeper=keeper, image_id=image_id)


def test_lease_is_unmounted_unprivileged_and_closed_on_failure(activity):
    with pytest.raises(ValueError):
        with process.docker_activity('base:tag') as receipt:
            assert receipt['status'] == 'active'
            raise ValueError('analysis failure preserved')
    args, kwargs = activity.starts[0]
    assert args[-1] == activity.image_id
    assert '--mount' not in args and '-v' not in args and '-e' not in args
    assert '--privileged' not in args and '--read-only' in args
    assert args[args.index('--network') + 1] == 'none'
    assert 'biopack.console.job=fixture-job' in args
    assert 'private-test-key' not in str(args)
    assert activity.keeper.stdin.closed and receipt['cleanup'] == 'removed'
    assert not any('restart' in args or 'prune' in args for args in activity.calls)


def test_missing_daemon_does_not_launch_or_reset(activity, monkeypatch):
    monkeypatch.setattr(process, 'run', lambda *a, **kw: SimpleNamespace(returncode=1, stdout='', stderr='Cannot connect'))
    with pytest.raises(BioPackError, match='Docker or the configured base image') as error:
        with process.docker_activity('base:tag'):
            pytest.fail('body must not run')
    assert error.value.code == 'E_RUNTIME_HOST'
    assert not activity.starts


def test_non_desktop_session_does_not_start_container(activity, monkeypatch):
    monkeypatch.setattr(process, 'wsl_distribution', lambda: None)
    with process.runtime_session(docker_image='base:tag') as receipt:
        assert receipt['docker_activity'] == 'not_required'
    assert not activity.calls


def test_native_desktop_packaging_session_holds_lease(activity, monkeypatch):
    monkeypatch.setattr(process, 'wsl_distribution', lambda: None)
    monkeypatch.setattr(process, 'desktop_docker', lambda: True)
    with process.runtime_session(docker_image='base:tag') as receipt:
        assert not activity.keeper.stdin.closed
    assert receipt['cleanup'] == 'removed'


@pytest.mark.skipif(os.name != 'nt', reason='Windows process creation flags')
def test_background_runtime_transport_hides_console_and_preserves_explicit_flags(monkeypatch):
    monkeypatch.setattr(process, 'wsl_distribution', lambda: None)
    options = {}
    process._options(['docker', 'ps'], options)
    assert options['creationflags'] == process.CREATE_NO_WINDOW
    explicit = {'creationflags': 123}
    process._options(['docker', 'ps'], explicit)
    assert explicit['creationflags'] == 123
    unrelated = {}
    process._options(['interactive-program'], unrelated)
    assert 'creationflags' not in unrelated
