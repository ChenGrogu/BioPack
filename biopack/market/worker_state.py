"""Read terminal worker observations without rewriting old worker records."""
from pathlib import Path
from .oci import read_json,digest

TERMINAL={'finished','failed','passed','eligible_queue_finished','eligible_queues_finished',
          'stopped_after_current_attempt','stopped_before_build'}


def terminal(path):
    path=Path(path)
    if not path.exists():return False
    row=read_json(path)
    if row.get('status') in TERMINAL:return True
    recovery=path.with_name('recovery-observation.json')
    if not recovery.is_file():return False
    observation=read_json(recovery)
    evidence=Path(observation.get('evidence',''))
    if not evidence.is_file() or digest(evidence)!=observation.get('evidence_sha256'):return False
    processes=read_json(evidence)
    if row.get('pid') not in processes.get('recorded_pids',[]):return False
    if processes.get('recorded_pids_present')!=[] or processes.get('project_runtime_client_pids')!=[]:return False
    # Only a deliberately recorded no-submission handover can release a stale
    # waiter. A missing/reused PID alone never authorizes replay of a build.
    return (observation.get('status')=='interrupted_before_submission'
            and observation.get('worker_sha256')==digest(path)
            and observation.get('recorded_pid')==row.get('pid')
            and observation.get('process_absent') is True
            and observation.get('runtime_clients_absent') is True
            and observation.get('reviewed_no_submission') is True
            and row.get('status','').startswith('waiting_')
            and row.get('attempts',[])==[] and row.get('passes',[])==[])
