"""Opt-in, persistent admission guard for a shared installation runtime.

An outage never starts/restarts WSL or Docker. Recovery is an explicit operator
action; observing a healthy daemon does not erase a prior incident.
"""
import json
from pathlib import Path
import re
import time
import uuid
from biopack import process
from .oci import write_json


class RuntimeUnavailable(RuntimeError):
    code = 'E_MARKET_RUNTIME_UNAVAILABLE'


def configuration():
    value = process.settings().get('market_runtime_guard')
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {'state_dir', 'stop_file'}:
        raise ValueError('market_runtime_guard needs state_dir and stop_file')
    for key in value:
        path = Path(value[key])
        if not path.is_absolute() or path.is_symlink():
            raise ValueError('Runtime guard paths must be absolute and not symlinks')
    return value


def require_open(config=None):
    config = configuration() if config is None else config
    if config is None:
        return
    if (Path(config['state_dir']) / 'BLOCKED.json').exists():
        raise RuntimeUnavailable('Shared runtime is blocked; inspect the retained incident before recovery')
    if Path(config['stop_file']).exists():
        raise RuntimeUnavailable('Campaign submissions are stopped; no runtime command was started')


def _text(value):
    if isinstance(value, bytes):
        return value.decode('utf-16' if value.startswith((b'\xff\xfe', b'\xfe\xff')) else
                            ('utf-16-le' if b'\0' in value else 'utf8'), errors='replace')
    return value or ''


def probe():
    """Read-only check; never implicitly launch a stopped WSL distribution."""
    distribution = process.wsl_distribution()
    if distribution:
        listed = process.run(['wsl.exe', '--list', '--running', '--quiet'],
                             capture_output=True, timeout=30)
        if listed.returncode or distribution not in _text(listed.stdout).split():
            raise RuntimeUnavailable('Selected WSL distribution is not running; automatic startup is disabled')
    result = process.run(['docker', 'info', '--format', '{{json .ServerVersion}}'],
                         capture_output=True, timeout=30)
    if result.returncode:
        # Store a bounded diagnostic, never environment variables or daemon config.
        raise RuntimeUnavailable('Docker health check failed: ' + _text(result.stderr)[-2000:])
    version = json.loads(_text(result.stdout))
    if not isinstance(version, str) or not re.fullmatch(r'[0-9][A-Za-z0-9.+_-]{0,100}', version):
        raise RuntimeUnavailable('Docker returned no valid server version')
    return {'status': 'passed', 'server_version': version, 'distribution': distribution,
            'checked': time.time(), 'scope': 'daemon availability only; not container or filesystem qualification'}


def latch(config, reason):
    folder = Path(config['state_dir'])
    folder.mkdir(parents=True, exist_ok=True)
    row = {'status': 'blocked', 'error_code': RuntimeUnavailable.code,
           'created': time.time(), 'reason': reason,
           'recovery': 'inspect storage and runtime; retain incident; qualify containers before resubmission'}
    path = folder / 'incidents' / (str(time.time_ns()) + '-' + uuid.uuid4().hex + '.json')
    write_json(path, row)
    # Exclusive creation retains the first incident when multiple workers fail.
    for target in (folder / 'BLOCKED.json', Path(config['stop_file'])):
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with target.open('x', encoding='utf8') as stream:
                json.dump({**row, 'incident': str(path)}, stream, indent=2)
        except FileExistsError:
            pass
        except OSError:
            # The durable guard may be on a different disk than the campaign.
            # Its latch must still stop callers if the campaign disk disappeared.
            if target == folder / 'BLOCKED.json':
                raise
    return path


def ensure_available():
    config = configuration()
    if config is None:
        return None
    require_open(config)
    try:
        result = probe()
    except (OSError, process.SubprocessError, ValueError, RuntimeUnavailable) as exc:
        path = latch(config, f'{type(exc).__name__}: {exc}')
        raise RuntimeUnavailable('Shared runtime failed; new submissions stopped. Incident: ' + str(path)) from exc
    require_open(config)
    return result
