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
import zipfile
from contextlib import contextmanager
from urllib.parse import urlsplit


def finish(**result):
    print('BIOPACK_RESULT ' + json.dumps(result), flush=True)
    raise SystemExit(0)


def check_command(argv, error, timeout, log=None, env=None):
    try:
        # The workspace root is private. Installed scripts and staged Docker
        # inputs inside it need to remain readable when mounted under UID 65532.
        subprocess.run(argv, check=True, timeout=timeout, stdin=subprocess.DEVNULL, env=env,
                       stdout=log or subprocess.DEVNULL, stderr=subprocess.STDOUT, umask=0o022)
    except (OSError, subprocess.SubprocessError) as exc:
        if log:
            log.write(f'\n{error}: {type(exc).__name__}\n'.encode())
        finish(error=error)


@contextmanager
def receive(control, options, kind):
    """Consume only the requested frame. Never unpack unchecked bytes."""
    if options.get('transfer') != kind:
        finish(error='need_' + kind)
    try:
        with tempfile.TemporaryDirectory(dir=control, prefix='stage-') as name:
            archive = Path(name) / 'payload'
            digest = hashlib.sha256()
            with archive.open('xb') as stream:
                for block in iter(lambda: sys.stdin.buffer.read(1024*1024), b''):
                    digest.update(block)
                    stream.write(block)
            if digest.hexdigest() != options['offline'][kind]:
                finish(error='offline')
            yield archive
    except OSError as exc:
        finish(error='space' if exc.errno in (28, 122) else 'offline')


def unpack_wheels(archive):
    folder = archive.parent / 'wheels'
    folder.mkdir()
    try:
        with zipfile.ZipFile(archive) as package:
            for entry in package.infolist():
                if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.+-]*\.whl', entry.filename):
                    finish(error='offline')
                with package.open(entry) as source, (folder / entry.filename).open('xb') as dest:
                    shutil.copyfileobj(source, dest)
    except (zipfile.BadZipFile, FileExistsError):
        finish(error='offline')
    return folder


def prepare(control, data, options):
    """Create an isolated installation once. Never mutate another installation."""
    pointer = control / 'installed.json'
    if pointer.is_file():
        record = json.loads(pointer.read_text())
        if not re.fullmatch(r'install-[a-z0-9_-]+', record['dir']):
            finish(error='directory')
        if record['sha256'] != options['sha256']:
            finish(error='busy')
        folder = control / record['dir'] / 'env'
        if folder.resolve() != folder:
            finish(error='directory')
        stored = folder.parent / options['name']
        if stored.is_symlink() or not stored.is_file() or hashlib.sha256(stored.read_bytes()).hexdigest() != options['sha256']:
            finish(error='install')
        return folder / 'bin/python'

    offline = options.get('offline')
    if offline and options.get('transfer') != 'deps':
        finish(error='need_deps')
    if offline and shutil.disk_usage(control).free < 2_000_000_000:
        finish(error='space')
    attempt = Path(tempfile.mkdtemp(prefix='install-', dir=control))
    wheel = attempt / options['name']
    wheel.write_bytes(data)
    python = attempt / 'env/bin/python'
    with (attempt / f'setup-{time.time_ns()}.log').open('xb') as log:
        check_command([sys.executable, '-I', '-m', 'venv', str(attempt / 'env')], 'venv', 120, log)
        pip = [str(python), '-I', '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input']
        if offline:
            with receive(control, options, 'deps') as archive:
                folder = unpack_wheels(archive)
                env = {k:v for k,v in os.environ.items() if not k.startswith('PIP_')}
                env.update(PIP_CONFIG_FILE=os.devnull, TMPDIR=str(archive.parent))
                check_command(pip + ['--no-index', '--only-binary=:all:', '--no-cache-dir',
                                     '--find-links', str(folder), str(wheel)+'[web,agent]'], 'install', 900, log, env)
        else:
            # Never copy online index URLs or credentials into a persistent log.
            log.write(b'Installing web and agent dependencies via configured package index\n')
            check_command(pip + [str(wheel) + '[web,agent]'], 'install', 900)
        check_command([str(python), '-I', '-m', 'pip', 'check'], 'install', 90, log)
        check_command([str(python), '-I', '-c',
                       'import biopack.web.app, biopack.desktop_service, uvicorn, psutil'], 'install', 90, log)
        check_command([str(python), '-I', '-m', 'biopack', 'catalog', 'check'], 'catalog', 120, log)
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


def run_service(root, control, python, version, sif_only=False):
    import fcntl

    command = [str(python), '-I', '-m', 'biopack.desktop_service', '--workspace-only',
               '--prepare-core', '--data-dir', str(root)]
    if sif_only:command.append('--sif-only')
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
    data = sys.stdin.buffer.read(options.get('length', -1))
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
    for path in (marker, control / 'installed.json', control / 'installed.tmp', control / 'core.json',
                 root / 'service.lock', root / 'connection.json', root / 'connection.tmp',
                 root / 'state', root / 'state/token'):
        if path.resolve() != path:
            finish(error='directory')
    control.mkdir(exist_ok=True)
    if not marker.exists():
        marker.touch(exist_ok=False)

    if not shutil.which('git'):
        finish(error='git')
    sif_only = options.get('sif_only',False)
    if sif_only and not (shutil.which('apptainer') or shutil.which('singularity')):
        finish(error='sif')
    if not sif_only and not shutil.which('docker'):
        finish(error='docker')
    for key in list(os.environ):
        if key.startswith(('BIOPACK_', 'PYTHON')) or key in ('DOCKER_CONTEXT', 'DOCKER_HOST'):
            del os.environ[key]
    os.environ['PYTHONSAFEPATH'] = '1'
    os.environ['PYTHONNOUSERSITE'] = '1'
    if (root / 'conversion-component/runtime.json').is_file():
        os.environ['BIOPACK_CONVERSION_COMPONENT'] = str(root / 'conversion-component')
    python = prepare(control, data, options)
    if sif_only:
        return run_service(root, control, python, options['version'], sif_only=True)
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
    if options.get('offline'):
        info = options['offline']
        args = [str(python), '-I', '-c',
                'import sys; from biopack.web.core_setup import import_core; import_core(*sys.argv[2:], index_id=sys.argv[1] or None)',
                info.get('index_id') or '', str(control), info['tag'], info['image_id'], info['core']]
        with (control / f'import-{time.time_ns()}.log').open('xb') as log:
            if options.get('transfer') == 'core':
                with receive(control, options, 'core') as archive:
                    check_command(args + [str(archive)], 'import_core', 900, log)
            else:
                try:
                    subprocess.run(args, check=True, timeout=60, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT)
                except subprocess.CalledProcessError as exc:
                    finish(error='need_core' if exc.returncode == 42 else 'import_core')
                except (OSError, subprocess.TimeoutExpired):
                    finish(error='import_core')
    run_service(root, control, python, options['version'])


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError):
        finish(error='directory')
