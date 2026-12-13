"""Self-contained Linux installer sent on SSH stdin before BioPack is installed."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit


def finish(**result):
    print('BIOPACK_RESULT ' + json.dumps(result), flush=True)
    raise SystemExit(0)


def check_command(argv, error, timeout):
    try:
        # The workspace root is private. Installed scripts and staged Docker
        # inputs inside it need to remain readable when mounted under UID 65532.
        subprocess.run(argv, check=True, timeout=timeout, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, umask=0o022)
    except (OSError, subprocess.SubprocessError):
        finish(error=error)


def prepare(control, data, options):
    """Create an isolated installation once. Never mutate another installation."""
    pointer = control / 'installed.json'
    if pointer.is_file():
        record = json.loads(pointer.read_text())
        if not re.fullmatch(r'install-[a-z0-9_]+', record['dir']):
            finish(error='directory')
        if record['sha256'] != options['sha256']:
            finish(error='busy')
        folder = control / record['dir'] / 'env'
        if folder.resolve() != folder:
            finish(error='directory')
        return folder / 'bin/python'

    attempt = Path(tempfile.mkdtemp(prefix='install-', dir=control))
    wheel = attempt / options['name']
    wheel.write_bytes(data)
    python = attempt / 'env/bin/python'
    check_command([sys.executable, '-I', '-m', 'venv', str(attempt / 'env')], 'venv', 120)
    check_command([str(python), '-I', '-m', 'pip', 'install', '--disable-pip-version-check',
                   '--no-input', str(wheel) + '[web,agent]'], 'install', 900)
    check_command([str(python), '-I', '-c',
                   'import biopack.web.app, biopack.desktop_service, uvicorn, psutil'], 'install', 60)
    temporary = pointer.with_suffix('.tmp')
    temporary.write_text(json.dumps({'dir': attempt.name, 'sha256': options['sha256']}))
    temporary.replace(pointer)
    return python


def connection(root, version, command):
    """Only reconnect to the detached service we provisioned, never a stale port."""
    try:
        record = json.loads((root / 'connection.json').read_text())
        pid = record['pid']
        if (record['kind'] != 'biopack-desktop-service' or record['version'] != version
                or record['data_dir'] != str(root) or type(pid) is not int or pid <= 0):
            return None
        actual = Path(f'/proc/{pid}/cmdline').read_bytes().rstrip(b'\0').split(b'\0')
        if actual != [os.fsencode(arg) for arg in command]:
            return None
        url = urlsplit(record['url'])
        if url.scheme == 'http' and url.hostname == '127.0.0.1' and url.port:
            return {'port': url.port, 'token': record['token']}
    except (OSError, KeyError, ValueError, TypeError):
        return None


def run_service(root, control, python, version):
    import fcntl

    command = [str(python), '-I', '-m', 'biopack.desktop_service', '--workspace-only',
               '--prepare-core', '--data-dir', str(root)]
    with (root / 'service.lock').open('a+b') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            ready = connection(root, version, command)
            if ready:
                finish(**ready)
            finish(error='busy')

    log = control / f'service-{time.time_ns()}.log'
    with log.open('xb') as stream:
        child = subprocess.Popen(command, cwd=control, stdin=subprocess.DEVNULL, stdout=stream,
                                 stderr=subprocess.STDOUT, start_new_session=True, umask=0o022)
    deadline = time.monotonic() + 60
    while child.poll() is None and time.monotonic() < deadline:
        ready = connection(root, version, command)
        if ready:
            finish(**ready)
        time.sleep(0.2)
    finish(error='service')


def main():
    options = json.loads(sys.stdin.buffer.readline())
    data = sys.stdin.buffer.read()
    if sys.platform != 'linux' or sys.version_info < (3, 11):
        finish(error='python')
    if (not re.fullmatch(r'biopack_rna_atac-[a-zA-Z0-9.+]+-py3-none-any\.whl', options['name'])
            or hashlib.sha256(data).hexdigest() != options['sha256']):
        finish(error='install')
    import fcntl

    os.umask(0o077)
    root = Path(options['root'])
    if not root.is_absolute() or root == Path('/') or root.resolve() != root:
        finish(error='directory')
    root.mkdir(parents=True, exist_ok=True)
    # Serialize installers via the directory itself, without creating a lock
    # file inside an unrelated directory or disturbing the service's own lock.
    descriptor = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        finish(error='busy')
    info = os.fstat(descriptor)
    control = root / '.biopack-remote'
    marker = control / 'workspace-v1'
    if (info.st_uid != os.geteuid() or info.st_mode & 0o077 or control.is_symlink()
            or (any(root.iterdir()) and not marker.is_file())):
        finish(error='directory')
    for path in (marker, control / 'installed.json', control / 'installed.tmp',
                 root / 'service.lock', root / 'connection.json', root / 'connection.tmp',
                 root / 'state', root / 'state/token'):
        if path.resolve() != path:
            finish(error='directory')
    control.mkdir(exist_ok=True)
    if not marker.exists():
        marker.touch(exist_ok=False)

    if not shutil.which('git'):
        finish(error='git')
    if not shutil.which('docker'):
        finish(error='docker')
    for key in list(os.environ):
        if key.startswith(('BIOPACK_', 'PYTHON')) or key in ('DOCKER_CONTEXT', 'DOCKER_HOST'):
            del os.environ[key]
    os.environ['PYTHONSAFEPATH'] = '1'
    os.environ['PYTHONNOUSERSITE'] = '1'
    if (root / 'conversion-component/runtime.json').is_file():
        os.environ['BIOPACK_CONVERSION_COMPONENT'] = str(root / 'conversion-component')
    python = prepare(control, data, options)
    # All runtime commands use the installed BioPack transport. A configured
    # Docker context pointing off the server would break remote bind mounts.
    check_command([str(python), '-I', '-c', '''
from biopack import process
endpoint = process.check_output(['docker','context','inspect','--format','{{.Endpoints.docker.Host}}'], timeout=10)
if not endpoint.strip().startswith(b'unix://'):
    raise SystemExit(1)
system = process.check_output(['docker','info','--format','{{.OSType}}'], timeout=15)
raise SystemExit(0 if system.strip() == b'linux' else 1)
'''], 'docker', 40)
    run_service(root, control, python, options['version'])


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError):
        finish(error='directory')
