"""Development evaluator: retain exit/OOM evidence before owned cleanup.

V1 remains frozen for earlier experiments. This version records actual state
and verbose inner-timer messages; SIGKILL alone is never called an OOM/timeout.
"""
import json
from biopack import process
from biopack.common import require, BioPackError
from evaluation.native_container import run as original_run
from evaluation.bounded_native_container import guarded_command


def run(command, log, timeout, record):
    cmd = guarded_command(command, timeout)
    index = cmd.index('--entrypoint')
    image = cmd[index + 2]
    cmd = [arg for arg in cmd[:index] if arg != '--rm'] + cmd[index:]
    index = cmd.index('--entrypoint')
    cmd.insert(index + 3, '--verbose')
    record['deadline'] = dict(enforced_by='GNU timeout inside container', seconds=timeout,
        terminate_grace_seconds=15, host_fallback_seconds=timeout + 60, verbose=True,
        requirement='Image-specific detached timer test required')
    result = None
    try:
        result = original_run(cmd, log, timeout + 60, record)
        record['returncode'] = result.returncode
    finally:
        name = record.get('container_name')
        if name:
            inspected = process.run(['docker', 'inspect', name], capture_output=True, text=True, timeout=30)
            require(inspected.returncode == 0, 'E_EXIT_EVIDENCE', 'Cannot retain final container state')
            info = json.loads(inspected.stdout)[0]
            require(info['Config']['Labels'].get('biopack.reference.owner') == record['owner_label']
                    and info['Image'] == image, 'E_OWNERSHIP', 'Refuse to inspect/clean an unrelated container')
            record['container_state'] = info['State']
            removed = process.run(['docker', 'rm', '--force', name], capture_output=True, text=True, timeout=30)
            record['retained_state_cleanup'] = dict(returncode=removed.returncode)
            require(removed.returncode == 0, 'E_CLEANUP', 'Owned container cleanup failed')
    if result.returncode == 124:
        raise BioPackError('E_TIMEOUT', 'Inner deadline expired; container state retained')
    if result.returncode == 137:
        oom = record.get('container_state', {}).get('OOMKilled')
        raise BioPackError('E_MEMORY' if oom else 'E_RUNTIME_TERMINATED',
                          'Docker recorded OOM' if oom else 'SIGKILL without recorded OOM; inspect inner-timer log')
    return result
