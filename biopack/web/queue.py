import os
import signal
from biopack import process as subprocess
import sys
import threading
import time
import sqlite3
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

    def pending_jobs(self):
        try:
            jobs=self.store.pending()
            self.last_error=None
            return jobs
        except sqlite3.OperationalError as exc:
            # A temporarily unavailable drive must not permanently kill the queue.
            message=str(exc)
            if not self.last_error or self.last_error['message']!=message:
                print('BioPack queue storage unavailable; retrying: '+message,flush=True)
            self.last_error={'code':'E_QUEUE_STORE','message':message}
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
        with self.lock:
            if self.active:
                self.store.update(self.active, 'cancelling')
                self.terminate()
        self.thread.join(timeout=45)
        self.file_lock.close()

    def loop(self):
        while not self.stop.wait(0.5):
            with self.lock:
                jobs = [j for j in self.pending_jobs() if j['status'] == 'queued']
                if not jobs:
                    continue
                job = jobs[0]
                key = job['id']
                folder = self.store.root / 'jobs' / key
                self.active = key
                self.store.update(key, 'running')
                log = (folder / 'worker.log').open('w', encoding='utf-8')
                # The controller may use the operator's model login; it never forwards it to images.
                env = {**os.environ, 'BIOPACK_CONSOLE_JOB_ID': key, 'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8'}
                try:
                    self.process = subprocess.Popen([sys.executable, '-m', 'biopack.web.worker', str(folder)], stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=os.name != 'nt')
                    try:
                        record_worker(folder, self.process.pid)
                    except psutil.NoSuchProcess:
                        pass
                except OSError as exc:
                    log.close()
                    self.store.update(key, 'failed', {'error': {'code': 'E_WORKER', 'message': str(exc)}})
                    self.active = None
                    continue
            started = time.monotonic()
            timeout = job['payload'].get('job_timeout_seconds', 7200)
            timed_out = False
            while self.process.poll() is None:
                if time.monotonic() - started > timeout:
                    with self.lock:
                        timed_out = True
                        self.terminate()
                    break
                self.stop.wait(0.3)
            self.process.wait()
            log.close()
            cleanup_containers(key)
            with self.lock:
                current = self.store.get(key)['status']
                if timed_out:
                    summary = {'status': 'failed', 'error': {'code': 'E_TIMEOUT', 'message': 'Console job time budget exceeded'}}
                elif current == 'cancelling':
                    summary = {'status': 'cancelled', 'error': {'code': 'E_CANCELLED', 'message': 'Worker stopped; labelled containers cleaned'}}
                elif (folder / 'completion.json').exists():
                    summary = read_json(folder / 'completion.json')
                else:
                    summary = {'status': 'failed', 'error': {'code': 'E_WORKER', 'message': f'Worker exited {self.process.returncode} without completion record'}}
                summary['console_elapsed_seconds'] = time.monotonic() - started
                self.store.update(key, summary.get('status', 'failed'), summary)
                self.process = self.active = None
