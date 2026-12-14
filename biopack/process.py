"""Container command transport. Default: native CLI; optional Windows WSL backend.

Only runtime argv are translated. Model processes and credentials stay on the
controller. No shell interpolation and no unauthenticated daemon TCP endpoint.
"""
import json
import os
from pathlib import Path
import re
import shutil
import time
import uuid
import subprocess as _subprocess
from contextlib import contextmanager

RUNTIMES = {'docker', 'apptainer', 'singularity'}


def settings():
    path = Path(os.environ.get('BIOPACK_RUNTIME_CONFIG', Path.home()/'.biopack/runtime.json'))
    if not path.is_file():
        return {}
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('Runtime configuration must be an object')
    return value


def wsl_distribution():
    if os.name != 'nt':
        return None
    value = os.environ.get('BIOPACK_WSL_DISTRO', settings().get('wsl_distribution', ''))
    if value and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', value):
        raise ValueError('Invalid WSL distribution name')
    return value or None


def linux_path(value):
    """Translate drive-absolute paths only; never guess UNC/relative mounts."""
    match = re.match(r'^([A-Za-z]):[\\/](.*)$', str(value))
    if match:
        return '/mnt/' + match[1].lower() + '/' + match[2].replace('\\', '/')
    if str(value).startswith('\\\\'):
        raise ValueError('WSL runtime needs a local drive path, not an UNC share')
    return str(value)


def command(args):
    if isinstance(args, (str, bytes)) or not args or str(args[0]) not in RUNTIMES:
        return args
    distribution = wsl_distribution()
    if not distribution:
        return args
    translated = []
    for token in args:
        token = str(token)
        if token.startswith('type=bind,'):
            parts = token.split(',')
            token = ','.join(k+'='+linux_path(v) if k in ('source','src') else part
                             for part in parts for k, _, v in [part.partition('=')])
        elif token.startswith('docker-archive://'):
            token = 'docker-archive://' + linux_path(token[len('docker-archive://'):])
        elif re.match(r'^[A-Za-z]:[\\/]', token):
            # Also preserves an optional SIF bind destination suffix.
            token = linux_path(token)
        translated.append(token)
    return ['wsl.exe', '--distribution', distribution, '--user', 'biopack', '--exec', *translated]


def runtime_available(name):
    if name not in RUNTIMES or not wsl_distribution():
        return shutil.which(name)
    try:
        result = _subprocess.run(['wsl.exe','--distribution',wsl_distribution(),
                                  '--user','biopack','--exec','which',name],
                                 capture_output=True, timeout=45)
        return name if result.returncode == 0 else None
    except (OSError, _subprocess.TimeoutExpired):
        return None


def _options(args, kwargs):
    actual = command(args)
    if os.name == 'nt' and not isinstance(args, (str, bytes)) and args and str(args[0]) in RUNTIMES:
        # Native runtime CLIs are background helpers in the desktop app.
        # Honor an explicit caller choice, but do not open console windows.
        kwargs.setdefault('creationflags', getattr(_subprocess, 'CREATE_NO_WINDOW', 0))
    if actual is not args and kwargs.get('shell'):
        raise ValueError('Container transport does not accept shell execution')
    if actual is not args and (kwargs.get('text') or kwargs.get('universal_newlines')):
        kwargs.setdefault('encoding','utf-8')
        kwargs.setdefault('errors','replace')
    return actual


def run(args, **kwargs):
    return _subprocess.run(_options(args, kwargs), **kwargs)


def check_output(args, **kwargs):
    return _subprocess.check_output(_options(args, kwargs), **kwargs)


def Popen(args, **kwargs):
    return _subprocess.Popen(_options(args, kwargs), **kwargs)


def desktop_docker():
    """Only native Windows Docker needs protection from Desktop idle suspend."""
    return os.name == 'nt' and not wsl_distribution()


@contextmanager
def docker_activity(image):
    """Hold stdin open on a credential-free, unmounted container for this job.

    This does not restart Docker or change Desktop settings. EOF ends cat;
    --rm removes the container. Console cancellation also finds its job label.
    """
    from biopack.common import BioPackError
    receipt = {'kind': 'docker_activity', 'status': 'starting',
               'started': time.time(), 'image_requested': image}
    keeper = None
    name = 'biopack-activity-' + uuid.uuid4().hex
    receipt['container_name'] = name
    try:
        try:
            inspected = run(['docker', 'image', 'inspect', image, '--format', '{{.Id}}'],
                            capture_output=True, text=True, timeout=30)
        except (OSError, _subprocess.TimeoutExpired) as exc:
            raise BioPackError('E_RUNTIME_HOST', 'Docker did not answer the base-image check. Check Docker Desktop before retrying; BioPack has not restarted the runtime or removed images.') from exc
        if inspected.returncode:
            if any(s in inspected.stderr.lower() for s in ('no such image', 'no such object')):
                raise BioPackError('E_RUNTIME_HOST', f'Docker 已连接，但缺少基础镜像 {image}。请检查运行位置，使用完整安装包恢复离线镜像后重新提交。')
            raise BioPackError('E_RUNTIME_HOST', 'Docker or the configured base image is unavailable; open Docker and prepare the base environment before packaging. ' + inspected.stderr[-1000:])
        image_id = inspected.stdout.strip()
        if not re.fullmatch(r'sha256:[0-9a-f]{64}', image_id):
            raise BioPackError('E_RUNTIME_HOST', 'Docker returned an invalid base image identity')
        receipt['image_id'] = image_id
        args = ['docker', 'run', '--rm', '--pull', 'never', '--name', name,
                '--label', 'biopack.runtime.activity=true', '--network', 'none',
                '--read-only', '--user', '65532:65532', '--cap-drop', 'ALL',
                '--security-opt', 'no-new-privileges', '--memory', '16m',
                '--cpus', '0.05', '--pids-limit', '8', '-i', '--entrypoint', '/bin/cat']
        if os.environ.get('BIOPACK_CONSOLE_JOB_ID'):
            args += ['--label', 'biopack.console.job=' + os.environ['BIOPACK_CONSOLE_JOB_ID']]
        keeper = Popen(args + [image_id], stdin=_subprocess.PIPE, stdout=_subprocess.DEVNULL, stderr=_subprocess.DEVNULL,
                       creationflags=getattr(_subprocess, 'CREATE_NO_WINDOW', 0))
        deadline = time.monotonic() + 30
        while keeper.poll() is None and time.monotonic() < deadline:
            ready = run(['docker', 'inspect', name, '--format', '{{.State.Running}}'],
                        capture_output=True, text=True, timeout=10)
            if ready.returncode == 0 and ready.stdout.strip() == 'true':
                receipt['status'] = 'active'
                break
            time.sleep(.2)
        if receipt['status'] != 'active':
            raise BioPackError('E_RUNTIME_HOST', 'Docker activity container could not start; no packaging worker was submitted')
        yield receipt
    finally:
        receipt['finished'] = time.time()
        if keeper is not None:
            if keeper.stdin is not None:
                try:
                    keeper.stdin.close()
                except OSError:
                    pass
            try:
                keeper.wait(timeout=10)
            except _subprocess.TimeoutExpired:
                # The name is generated for this invocation, never a daemon-wide cleanup.
                try:
                    run(['docker', 'rm', '-f', name], capture_output=True, timeout=20)
                except (OSError, _subprocess.TimeoutExpired):
                    pass
                keeper.terminate()
                try:
                    keeper.wait(timeout=5)
                except _subprocess.TimeoutExpired:
                    keeper.kill()
                    keeper.wait(timeout=5)
            try:
                remaining = run(['docker', 'inspect', name, '--format', '{{.Id}}'], capture_output=True, text=True, timeout=10)
                receipt['cleanup'] = 'removed' if remaining.returncode != 0 and ('no such' in remaining.stderr.lower()) else 'not_confirmed'
            except (OSError, _subprocess.TimeoutExpired):
                receipt['cleanup'] = 'not_confirmed'
            receipt['status'] = 'finished'


@contextmanager
def runtime_session(docker_image=None):
    """Keep the selected WSL host alive during long model calls or web sessions.

    WSL services alone need not keep a distribution running. The child belongs
    to this caller; no unrelated distribution or process is stopped.
    """
    keeper = None
    if wsl_distribution():
        keeper = _subprocess.Popen(['wsl.exe','--distribution',wsl_distribution(),
            '--user','biopack','--exec','sleep','2147483647'],stdin=_subprocess.DEVNULL,
            stdout=_subprocess.DEVNULL,stderr=_subprocess.DEVNULL,
            creationflags=getattr(_subprocess,'CREATE_NO_WINDOW',0))
    try:
        if docker_image and desktop_docker():
            with docker_activity(docker_image) as receipt:
                yield receipt
        else:
            yield {'kind': 'runtime_session', 'docker_activity': 'not_required'}
    finally:
        if keeper is not None and keeper.poll() is None:
            keeper.terminate()
            try:keeper.wait(timeout=10)
            except _subprocess.TimeoutExpired:keeper.kill();keeper.wait()


def __getattr__(name):
    return getattr(_subprocess, name)
