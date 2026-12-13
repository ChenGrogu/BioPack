import json
import os
from pathlib import Path
import subprocess
import sys
from biopack.desktop_service import configure_paths, publish_connection, service_lock, service_status


def test_desktop_paths_do_not_adopt_operator_state(tmp_path, monkeypatch):
    monkeypatch.setenv('BIOPACK_WSL_DISTRO', 'DoNotStartThisDistro')
    monkeypatch.setenv('BIOPACK_ROOT', 'not-this-checkout')
    monkeypatch.setenv('BIOPACK_JOB_ROOT', str(tmp_path / 'operator-runtime'))
    configure_paths(tmp_path)
    assert Path(os.environ['BIOPACK_ENVIRONMENT_REGISTRY']).parent == tmp_path
    assert Path(os.environ['BIOPACK_KNOWLEDGE_DIR']).parent == tmp_path
    assert Path(os.environ['BIOPACK_JOB_ROOT']) == tmp_path / 'runtime-jobs'
    assert 'BIOPACK_WSL_DISTRO' not in os.environ
    assert 'BIOPACK_ROOT' not in os.environ


def test_runtime_staging_is_owned_by_selected_workspace(tmp_path, monkeypatch):
    # A second desktop workspace must not inherit the first workspace's jobs.
    monkeypatch.setenv('BIOPACK_JOB_ROOT', str(tmp_path / 'first' / 'runtime-jobs'))
    selected = tmp_path / 'second'
    selected.mkdir()
    configure_paths(selected)
    assert Path(os.environ['BIOPACK_JOB_ROOT']) == selected / 'runtime-jobs'
    assert not (tmp_path / 'first').exists()


def test_connection_publish_replaces_atomically_without_stale_temporary(tmp_path):
    publish_connection(tmp_path, {'version': 'old'})
    publish_connection(tmp_path, {'version': 'new'})
    assert json.loads((tmp_path / 'connection.json').read_text()) == {'version': 'new'}
    assert not (tmp_path / 'connection.tmp').exists()


def test_service_lock_refuses_second_start_but_recovers_after_exit(tmp_path):
    script = 'from pathlib import Path;from biopack.desktop_service import service_lock;import sys\nwith service_lock(Path(sys.argv[1])): print("locked")'
    with service_lock(tmp_path):
        second = subprocess.run([sys.executable, '-c', script, str(tmp_path)], capture_output=True, text=True)
        assert second.returncode != 0
    resumed = subprocess.run([sys.executable, '-c', script, str(tmp_path)], capture_output=True, text=True)
    assert resumed.returncode == 0, resumed.stderr
    assert resumed.stdout.strip() == 'locked'


def test_liveness_remains_available_during_blocked_storage_read(tmp_path, monkeypatch):
    import threading
    from biopack.web.queue import JobQueue
    from biopack.web.store import Store
    store = Store(tmp_path)
    queue = JobQueue(store)
    assert service_status({}, queue)['pending_jobs'] is None
    entered, release = threading.Event(), threading.Event()

    def blocked():
        entered.set()
        assert release.wait(5)
        return [{'id': 'preserved'}]

    monkeypatch.setattr(store, 'pending', blocked)
    queue.thread = threading.Thread(target=queue.pending_jobs, daemon=True)
    queue.thread.start()
    try:
        assert entered.wait(2)
        status = service_status({'kind': 'biopack-desktop-service'}, queue)
        assert status['queue_alive']
        assert status['pending_jobs'] is None
        assert status['pending_jobs_observation']['status'] == 'refreshing'
    finally:
        release.set()
        queue.thread.join(2)
    assert service_status({}, queue)['pending_jobs'] == 1


def test_storage_error_does_not_report_empty_queue(tmp_path, monkeypatch):
    import sqlite3
    from biopack.web.queue import JobQueue
    from biopack.web.store import Store
    store = Store(tmp_path)
    queue = JobQueue(store)
    store.create({'source': 'preserved'})
    assert len(queue.pending_jobs()) == 1
    checked_at = queue.health()['pending_snapshot']['checked_at']

    def unavailable():
        raise sqlite3.OperationalError('unavailable drive')

    monkeypatch.setattr(store, 'pending', unavailable)
    assert queue.pending_jobs() == []
    status = service_status({}, queue)
    assert status['pending_jobs'] == 1
    assert status['pending_jobs_observation']['checked_at'] == checked_at
    assert status['pending_jobs_observation']['status'] == 'unavailable'
    assert status['queue_health']['last_error']['code'] == 'E_QUEUE_STORE'
