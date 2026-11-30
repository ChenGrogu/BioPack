"""Container command transport. Default: native CLI; optional Windows WSL backend.

Only runtime argv are translated. Model processes and credentials stay on the
controller. No shell interpolation and no unauthenticated daemon TCP endpoint.
"""
import json
import os
from pathlib import Path
import re
import shutil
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


@contextmanager
def runtime_session():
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
    try:yield
    finally:
        if keeper is not None and keeper.poll() is None:
            keeper.terminate()
            try:keeper.wait(timeout=10)
            except _subprocess.TimeoutExpired:keeper.kill();keeper.wait()


def __getattr__(name):
    return getattr(_subprocess, name)
