"""Persist ownership before launch and preserve transport/state-capture failures.

New development attempts only. V1/V2 and their recorded failures stay frozen.
"""
import json
import uuid
from biopack import process
from biopack.common import require, BioPackError
from evaluation.bounded_native_container import guarded_command


def run(command, log, timeout, record, *, checkpoint=None):
    cmd = guarded_command(command, timeout)
    index = cmd.index('--entrypoint'); image = cmd[index + 2]
    cmd = [arg for arg in cmd[:index] if arg != '--rm'] + cmd[index:]
    index = cmd.index('--entrypoint'); cmd.insert(index + 3, '--verbose')
    owner = uuid.uuid4().hex; name = 'biopack-reference-' + owner
    cmd = cmd[:2] + ['--name', name, '--label', 'biopack.reference.owner=' + owner] + cmd[2:]
    record.update(command=cmd, container_name=name, owner_label=owner, cleanup=None,
        deadline=dict(enforced_by='GNU timeout inside container', seconds=timeout,
                      terminate_grace_seconds=15, host_fallback_seconds=timeout + 60))
    if checkpoint: checkpoint()
    result = None; primary = None; state_error = None
    try:
        result = process.run(cmd, stdout=log, stderr=process.STDOUT, timeout=timeout + 60)
        record['returncode'] = result.returncode
    except BaseException as exc:
        primary = exc
        record['transport_error'] = dict(kind=type(exc).__name__, message=str(exc))
    try:
        inspected = process.run(['docker', 'inspect', name], capture_output=True, text=True, timeout=30)
        require(inspected.returncode == 0, 'E_EXIT_EVIDENCE', 'Final state query returned nonzero')
        info = json.loads(inspected.stdout)[0]
        require(info['Config']['Labels'].get('biopack.reference.owner') == owner and info['Image'] == image,
                'E_OWNERSHIP', 'Refuse unrelated container cleanup')
        record['container_state'] = info['State']
        record['state_capture'] = dict(status='passed')
        removed = process.run(['docker', 'rm', '--force', name], capture_output=True, text=True, timeout=30)
        record['cleanup'] = dict(returncode=removed.returncode)
        require(removed.returncode == 0, 'E_CLEANUP', 'Owned container cleanup failed')
    except Exception as exc:
        state_error = exc
        record['state_capture'] = dict(status='failed', kind=type(exc).__name__,
                                       code=getattr(exc, 'code', None), message=str(exc))
        record['deferred_cleanup'] = 'Inspect the recorded immutable image/owner/output mount after runtime recovery; never remove by name alone.'
    if checkpoint: checkpoint()
    if state_error is not None:
        code = getattr(state_error, 'code', None)
        raise BioPackError(code if code in ('E_OWNERSHIP', 'E_CLEANUP') else 'E_RUNTIME_HOST',
            'Runtime exit evidence unavailable; primary return/error retained separately') from state_error
    if primary is not None:
        if isinstance(primary, process.TimeoutExpired):
            raise BioPackError('E_TIMEOUT', 'Transport deadline exceeded; final container state retained') from primary
        raise primary
    if record['container_state'].get('OOMKilled'):
        raise BioPackError('E_MEMORY', 'Docker recorded OOM; final state retained')
    if result.returncode == 124:
        raise BioPackError('E_TIMEOUT', 'Inner deadline expired; final state retained')
    if result.returncode == 137:
        raise BioPackError('E_RUNTIME_TERMINATED', 'SIGKILL without recorded OOM; do not infer a deadline from the signal alone')
    return result
