import os
import signal
from biopack import process as subprocess
import sys
import threading
import time
import sqlite3
import json
import psutil
from biopack.common import read_json, write_json


def record_worker(folder, pid):
    process = psutil.Process(pid)
    write_json(folder / 'worker-identity.json', {'pid': pid, 'created': process.create_time()})


def stop_orphan(folder):
    """Never kill a recycled PID or an unrelated process after a server crash."""
    path = folder / 'worker-identity.json'
    if not path.exists():
        return 'no_worker_identity'
    try:
        identity = read_json(path)
        process = psutil.Process(identity['pid'])
        args = process.cmdline()
        if process.create_time() != identity['created'] or 'biopack.web.worker' not in args or str(folder.resolve()) not in args:
            return 'identity_mismatch_not_killed'
        children = process.children(recursive=True)
        for child in reversed(children):
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
        process.kill()
        _, alive = psutil.wait_procs(children + [process], timeout=10)
        return 'stopped' if not alive else 'cleanup_incomplete'
    except psutil.NoSuchProcess:
        return 'already_exited'
    except (psutil.AccessDenied, OSError, ValueError, KeyError) as exc:
        return 'cleanup_failed: ' + str(exc)


def cleanup_containers(job_id):
    """Remove only this console job's explicitly labelled containers."""
    try:
        result = subprocess.run(['docker', 'ps', '-aq', '--filter', f'label=biopack.console.job={job_id}'], capture_output=True, text=True, timeout=15)
        ids = [s for s in result.stdout.split() if len(s) >= 12 and all(c in '0123456789abcdef' for c in s)]
        if ids:
            subprocess.run(['docker', 'rm', '-f', *ids], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass


class JobQueue:
    def __init__(self, store):
        self.store = store
        self.stop = threading.Event()
        self.lock = threading.RLock()
        self.process = None
        self.active = None
        self.last_error = None
        self.phase = 'idle'
        self.log = None
        self.job = None
        self.terminal = None
        self.failure = None
        self.timed_out = False
        self.cleaned = False
        self.fault_count = 0
        # Desktop liveness must remain readable while a storage call is stuck.
        # This snapshot is advisory; mutations always consult the durable store.
        self.pending_snapshot = {'status': 'not_checked', 'count': None,
                                 'checked_at': None, 'refresh_started_at': None}

    def pending_jobs(self):
        self.pending_snapshot = {**self.pending_snapshot, 'status': 'refreshing',
                                 'refresh_started_at': time.time()}
        try:
            jobs=self.store.pending()
            self.pending_snapshot = {'status': 'ready', 'count': len(jobs),
                                     'checked_at': time.time(), 'refresh_started_at': None}
            self.last_error=None
            return jobs
        except sqlite3.OperationalError as exc:
            # A temporarily unavailable drive must not permanently kill the queue.
            message=str(exc)
            if not self.last_error or self.last_error['message']!=message:
                print('BioPack queue storage unavailable; retrying: '+message,flush=True)
            self.last_error={'code':'E_QUEUE_STORE','message':message}
            self.pending_snapshot = {**self.pending_snapshot, 'status': 'unavailable',
                                     'refresh_started_at': None}
            return []

    def start(self):
        self.file_lock = (self.store.root / 'queue.lock').open('a+b')
        self.file_lock.seek(0)
        if os.name == 'nt':
            import msvcrt
            if not self.file_lock.read(1):
                self.file_lock.write(b'0'); self.file_lock.flush()
            self.file_lock.seek(0)
            msvcrt.locking(self.file_lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.file_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for job in self.store.pending():
            if job['status'] in ('preparing', 'running', 'cancelling'):
                recovery = stop_orphan(self.store.root / 'jobs' / job['id'])
                cleanup_containers(job['id'])
                self.store.update(job['id'], 'interrupted', {'worker_recovery': recovery, 'error': {'code': 'E_INTERRUPTED', 'message': 'Server restarted. Job was not automatically rerun.'}})
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def terminate(self):
        if self.process and self.process.poll() is None:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(self.process.pid), '/T', '/F'], capture_output=True, timeout=20)
            else:
                os.killpg(self.process.pid, signal.SIGKILL)

    def cancel(self, key):
        with self.lock:
            job = self.store.get(key)
            if job['status'] in ('preparing', 'queued'):
                summary={'error': {'code': 'E_CANCELLED', 'message': 'Cancelled before execution'}}
                if not self.store.transition(key, job['status'], 'cancelled', summary):
                    self.store.transition(key, 'queued', 'cancelled', summary)
            elif job['status'] in ('running', 'cancelling') and key == self.active:
                self.store.update(key, 'cancelling')
                self.terminate()
            return self.store.get(key)

    def close(self):
        self.stop.set()
        try:
            with self.lock:
                if self.active:
                    try:
                        self.store.update(self.active, 'cancelling')
                    except Exception as exc:
                        self.record_fault(exc)
                    finally:
                        self.terminate()
            self.thread.join(timeout=45)
        finally:
            if self.log is not None:
                self.log.close()
                self.log = None
            self.file_lock.close()

    def loop(self):
        while not self.stop.wait(0.5):
            self.cycle()

    def health(self):
        return {'phase': self.phase, 'active_job': self.active,
                'finalizing': self.terminal is not None,
                'fault_count': self.fault_count, 'last_error': self.last_error,
                'pending_snapshot': dict(self.pending_snapshot)}

    def record_fault(self, exc):
        self.fault_count += 1
        self.last_error = {'code': 'E_QUEUE_CONTROL', 'message': str(exc)[:2000],
                           'phase': self.phase, 'job_id': self.active, 'time': time.time()}
        # Retain faults independently of the job's scientific completion record.
        try:
            with (self.store.root / 'queue-events.jsonl').open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(self.last_error, ensure_ascii=False) + '\n')
        except OSError:
            pass  # A failed disk must not also terminate the polling thread.

    def cycle(self):
        """Retry control-plane persistence, never resubmit an active worker."""
        with self.lock:
            try:
                self.step()
            except Exception as exc:
                self.record_fault(exc)
                if self.active and self.phase in ('starting', 'running'):
                    self.failure = {'status': 'failed', 'error': {
                        'code': 'E_WORKER', 'message': 'Worker control failed: ' + str(exc)[:1500]}}
                    # Keep ownership until the worker has exited and the terminal
                    # state has been saved. A later cycle cannot submit it twice.
                    try:
                        self.terminate()
                    except Exception as cleanup_error:
                        self.record_fault(cleanup_error)

    def step(self):
        if self.active is None:
            self.phase = 'idle'
            jobs = [j for j in self.pending_jobs() if j['status'] == 'queued']
            if not jobs:
                return
            self.job = jobs[0]
            self.active = self.job['id']
            self.started = time.monotonic()
            self.phase = 'starting'
            if not self.store.transition(self.active, 'queued', 'running'):
                self.clear_active()
                return
            folder = self.store.root / 'jobs' / self.active
            self.log = (folder / 'worker.log').open('w', encoding='utf-8')
            env = {**os.environ, 'BIOPACK_CONSOLE_JOB_ID': self.active,
                   'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8'}
            self.process = subprocess.Popen([sys.executable, '-m', 'biopack.web.worker', str(folder)],
                stdout=self.log, stderr=subprocess.STDOUT, env=env, start_new_session=os.name != 'nt',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0)
            try:
                record_worker(folder, self.process.pid)
            except psutil.NoSuchProcess:
                pass
            self.phase = 'running'
            return

        if self.process is not None and self.process.poll() is None:
            self.phase = 'running'
            timeout = self.job['payload'].get('job_timeout_seconds', 7200)
            if self.failure or (timeout is not None and time.monotonic() - self.started > timeout):
                self.timed_out = self.failure is None
                self.terminate()
            return

        self.phase = 'finalizing'
        if self.process is not None:
            self.process.wait()
        if self.log is not None:
            self.log.close()
            self.log = None
        if not self.cleaned:
            cleanup_containers(self.active)
            self.cleaned = True
        if self.terminal is None:
            current = self.store.get(self.active)['status']
            folder = self.store.root / 'jobs' / self.active
            if self.timed_out:
                summary = {'status': 'failed', 'error': {'code': 'E_TIMEOUT', 'message': 'Console job time budget exceeded'}}
            elif current == 'cancelling':
                summary = {'status': 'cancelled', 'error': {'code': 'E_CANCELLED', 'message': 'Worker stopped; labelled containers cleaned'}}
            elif self.failure:
                summary = self.failure
            elif (folder / 'completion.json').exists():
                try:
                    summary = read_json(folder / 'completion.json')
                    if not isinstance(summary, dict) or summary.get('status') not in ('passed', 'failed', 'blocked', 'partial', 'cancelled', 'not_run'):
                        raise ValueError('Invalid completion status')
                except (ValueError, TypeError):
                    summary = {'status': 'failed', 'error': {'code': 'E_WORKER_COMPLETION', 'message': 'Worker completion record is malformed; original file retained'}}
                if self.process is not None and self.process.returncode != 0 and summary.get('status') == 'passed':
                    summary = {'status': 'failed', 'error': {'code': 'E_WORKER_COMPLETION', 'message': 'Worker exited unsuccessfully after writing a success record; original file retained'}}
            else:
                summary = {'status': 'failed', 'error': {'code': 'E_WORKER', 'message': f'Worker exited {getattr(self.process, "returncode", None)} without completion record'}}
            summary['console_elapsed_seconds'] = time.monotonic() - self.started
            self.terminal = summary
        # If storage fails here, retry only this write on the next cycle. The
        # completed process, outcome and time endpoint are retained in memory.
        self.store.update(self.active, self.terminal['status'], self.terminal)
        self.clear_active()

    def clear_active(self):
        self.process = self.active = self.job = self.terminal = self.failure = None
        self.timed_out = self.cleaned = False
        self.phase = 'idle'
