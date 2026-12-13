"""Control-plane faults must not lose jobs or launch a worker twice."""
import json
import sqlite3
import time
from types import SimpleNamespace

import pytest

from biopack.common import write_json
from biopack.web.queue import JobQueue
from biopack.web.store import Store


@pytest.fixture
def rig(tmp_path, monkeypatch):
    store = Store(tmp_path)
    queue = JobQueue(store)
    launches = []
    cleaned = []

    def launch(args, **kwargs):
        process = SimpleNamespace(pid=12345, returncode=None)
        process.poll = lambda: process.returncode
        process.wait = lambda: process.returncode
        launches.append(process)
        return process

    monkeypatch.setattr('biopack.web.queue.subprocess.Popen', launch)
    monkeypatch.setattr('biopack.web.queue.record_worker', lambda *args: None)
    monkeypatch.setattr('biopack.web.queue.cleanup_containers', cleaned.append)
    monkeypatch.setattr(queue, 'terminate', lambda: setattr(queue.process, 'returncode', -9) if queue.process else None)

    def submit(payload=None):
        key = store.create(payload or {})['id']
        (tmp_path / 'jobs' / key).mkdir(parents=True)
        store.update(key, 'queued')
        return key

    yield SimpleNamespace(store=store, queue=queue, launches=launches, cleaned=cleaned, submit=submit)
    if queue.log:
        queue.log.close()


def complete(rig, key, value=None):
    write_json(rig.store.root / 'jobs' / key / 'completion.json', value or {'status': 'passed'})
    rig.launches[-1].returncode = 0


def test_final_write_retries_without_resubmission_or_changed_timing(rig, monkeypatch):
    first, second = rig.submit(), rig.submit()
    rig.queue.cycle()
    complete(rig, first)
    original = rig.store.update
    writes = []

    def unavailable_once(key, status, summary=None):
        writes.append((key, status))
        if len(writes) == 1:
            raise sqlite3.OperationalError('database is locked')
        original(key, status, summary)

    monkeypatch.setattr(rig.store, 'update', unavailable_once)
    rig.queue.cycle()
    assert rig.queue.health()['finalizing']
    endpoint = rig.queue.terminal['console_elapsed_seconds']
    assert rig.store.get(first)['status'] == 'running'
    rig.queue.cycle()
    assert rig.store.get(first)['summary']['console_elapsed_seconds'] == endpoint
    assert len(rig.launches) == 1 and rig.cleaned == [first]
    rig.queue.cycle()
    assert len(rig.launches) == 2 and rig.queue.active == second
    assert json.loads((rig.store.root / 'queue-events.jsonl').read_text())['phase'] == 'finalizing'


def test_identity_write_failure_stops_only_its_worker_and_advances(rig, monkeypatch):
    first, second = rig.submit(), rig.submit()

    def fail(*args):
        raise OSError('drive temporarily unavailable')

    monkeypatch.setattr('biopack.web.queue.record_worker', fail)
    rig.queue.cycle()
    assert rig.launches[0].returncode == -9
    rig.queue.cycle()
    assert rig.store.get(first)['summary']['error']['code'] == 'E_WORKER'
    monkeypatch.setattr('biopack.web.queue.record_worker', lambda *args: None)
    rig.queue.cycle()
    assert rig.queue.active == second and len(rig.launches) == 2


def test_log_open_failure_does_not_kill_poller(rig):
    first, second = rig.submit(), rig.submit()
    (rig.store.root / 'jobs' / first / 'worker.log').mkdir()
    rig.queue.cycle()
    rig.queue.cycle()
    assert rig.store.get(first)['status'] == 'failed'
    rig.queue.cycle()
    assert rig.queue.active == second and len(rig.launches) == 1


@pytest.mark.parametrize('content', ['{bad json', '[]', '{"status":"invented"}'])
def test_malformed_completion_is_retained_and_queue_advances(rig, content):
    first, second = rig.submit(), rig.submit()
    rig.queue.cycle()
    path = rig.store.root / 'jobs' / first / 'completion.json'
    path.write_text(content)
    rig.launches[0].returncode = 0
    rig.queue.cycle()
    assert rig.store.get(first)['summary']['error']['code'] == 'E_WORKER_COMPLETION'
    assert path.read_text() == content
    rig.queue.cycle()
    assert rig.queue.active == second


def test_cancel_race_during_claim_never_launches_worker(rig, monkeypatch):
    key = rig.submit()
    original = rig.store.transition

    def cancel_before_claim(key, expected, target, summary=None):
        rig.store.update(key, 'cancelled')
        return original(key, expected, target, summary)

    monkeypatch.setattr(rig.store, 'transition', cancel_before_claim)
    rig.queue.cycle()
    assert not rig.launches and rig.queue.active is None
    assert rig.store.get(key)['status'] == 'cancelled'


def test_idle_io_failure_recovers_without_losing_pending_job(rig, monkeypatch):
    key = rig.submit()
    original = rig.store.pending
    monkeypatch.setattr(rig.store, 'pending', lambda: (_ for _ in ()).throw(OSError('unavailable')))
    rig.queue.cycle()
    assert rig.queue.health()['fault_count'] == 1
    monkeypatch.setattr(rig.store, 'pending', original)
    rig.queue.cycle()
    assert rig.queue.active == key and len(rig.launches) == 1


def test_null_timeout_and_active_cancellation(rig):
    key = rig.submit({'job_timeout_seconds': None})
    rig.queue.cycle()
    rig.queue.started = time.monotonic() - 999999
    rig.queue.cycle()
    assert rig.launches[0].returncode is None
    assert rig.queue.cancel(key)['status'] == 'cancelling'
    rig.queue.cycle()
    assert rig.store.get(key)['status'] == 'cancelled'
    assert len(rig.launches) == 1


def test_timeout_preserves_completion_but_does_not_accept_it(rig):
    key = rig.submit({'job_timeout_seconds': 1})
    rig.queue.cycle()
    rig.queue.started -= 2
    rig.queue.cycle()
    complete(rig, key)
    rig.queue.cycle()
    assert rig.store.get(key)['summary']['error']['code'] == 'E_TIMEOUT'
    assert (rig.store.root / 'jobs' / key / 'completion.json').is_file()


def test_nonzero_exit_cannot_publish_success(rig):
    key = rig.submit()
    rig.queue.cycle()
    complete(rig, key)
    rig.launches[0].returncode = 7
    rig.queue.cycle()
    assert rig.store.get(key)['status'] == 'failed'
    assert rig.store.get(key)['summary']['error']['code'] == 'E_WORKER_COMPLETION'
    assert json.loads((rig.store.root / 'jobs' / key / 'completion.json').read_text())['status'] == 'passed'


def test_shutdown_stops_owned_worker_even_when_database_write_fails(rig, monkeypatch):
    rig.submit()
    rig.queue.cycle()
    closed = []
    rig.queue.thread = SimpleNamespace(join=lambda **kw: None)
    rig.queue.file_lock = SimpleNamespace(close=lambda: closed.append(True))
    monkeypatch.setattr(rig.store, 'update', lambda *a: (_ for _ in ()).throw(sqlite3.OperationalError('unavailable')))
    rig.queue.close()
    assert rig.launches[0].returncode == -9 and closed == [True]
