"""Native-reference transport with a deadline enforced inside the container.

For new development attempts only. Images must contain GNU /usr/bin/timeout.
The inner deadline still applies if the controller or Docker client disappears.
Existing frozen experiment commands and results are not retroactively changed.
"""
import re
from biopack.common import require, BioPackError
from evaluation.native_container import run as original_run


def guarded_command(command, timeout):
    require(type(timeout) is int and 0 < timeout <= 86400, 'E_TIMEOUT_CONFIG', 'Positive integer deadline up to one day required')
    require(command[:2] == ['docker', 'run'] and command.count('--entrypoint') == 1,
            'E_REFERENCE', 'Explicit Docker entrypoint required')
    index = command.index('--entrypoint')
    require(len(command) >= index + 4 and re.fullmatch(r'sha256:[0-9a-f]{64}', command[index + 2]),
            'E_REFERENCE', 'Expected explicit executable then immutable image and arguments')
    program = command[index + 1]
    require(bool(program) and not program.startswith('-'), 'E_REFERENCE', 'Invalid executable')
    return command[:index] + ['--entrypoint', '/usr/bin/timeout', command[index + 2],
        '--signal=TERM', '--kill-after=15s', str(timeout) + 's', program, *command[index + 3:]]


def run(command, log, timeout, record):
    cmd = guarded_command(command, timeout)
    record['deadline'] = dict(enforced_by='GNU timeout inside container', seconds=timeout,
        terminate_grace_seconds=15, host_fallback_seconds=timeout + 60,
        requirement='Image contains /usr/bin/timeout; this is verified per image, not assumed for arbitrary tools')
    result = original_run(cmd, log, timeout + 60, record)
    if result.returncode in (124, 137):
        raise BioPackError('E_TIMEOUT' if result.returncode == 124 else 'E_RUNTIME_TERMINATED',
            'Container deadline expired' if result.returncode == 124 else 'Container was killed; timeout vs OOM requires separate evidence')
    return result
