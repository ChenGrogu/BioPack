"""Document and stop this specific failed-storage development worker, not WSL.

The scientific container has already exited. Windows venv launchers and their
real Python child can share the same command; establish their ancestry before
stopping either. This is a manual runtime intervention, never a passing trial.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require


def main():
    out = ROOT / 'artifacts/gpb-implementation-20261129/storage-stop-02'
    out.mkdir(exist_ok=False)
    trial = Path('D:/BioPack/pycistopic-development-20261129-02')
    worker_dir = trial / 'pycistopic__full_development'
    supervisor = read_json(trial / 'pycistopic__full_development.supervisor.json')
    expected = [str(a).replace('\\', '/').lower() for a in supervisor['command']]
    # Permit only the venv executable vs its interpreter child; all arguments
    # (including the exact lock and output) must be identical.
    candidates = []
    for p in psutil.process_iter(['cmdline']):
        args = [str(a).replace('\\', '/').lower() for a in p.info['cmdline'] or []]
        if args[1:] == expected[1:] and args:
            candidates.append(p)
    record = dict(status='checking_worker_identity', manual_runtime_intervention=True,
                  scientific_success_claimed=False, adapter_modified=False,
                  created_utc=datetime.now(timezone.utc).isoformat(),
                  reason='Native analysis exited; output ENODEV and next launch/build storage failures. Stop futile repairs.',
                  previous_guard='storage-stop-01 rejected ambiguous launcher/interpreter identity; no process stopped',
                  native_preservation='failed: workspace removed before expected files were available',
                  worker_candidates=[dict(pid=p.pid, parent=p.ppid(), created=p.create_time()) for p in candidates])
    save = lambda: write_json(out / 'report.json', record)
    save()
    try:
        require(candidates, 'E_OWNERSHIP', 'No exact trial worker remains')
        ids = {p.pid for p in candidates}
        roots = [p for p in candidates if p.ppid() not in ids]
        require(len(roots) == 1, 'E_OWNERSHIP', 'Matching workers do not form one process tree')
        root = roots[0]
        require(root.parent() and 'pycistopic_development_20261129_v4.py' in ' '.join(root.parent().cmdline()),
                'E_OWNERSHIP', 'Unexpected supervisor')
        descendants = root.children(recursive=True)
        require(ids <= {root.pid, *(p.pid for p in descendants)}, 'E_OWNERSHIP', 'Unrelated matching worker')
        active = process.check_output(['docker', 'ps', '-q', '--filter',
            'label=biopack.console.job=' + supervisor['label']], text=True, timeout=30).strip()
        require(not active, 'E_ACTIVE_ANALYSIS', 'Do not interrupt a running scientific container')
        log = ROOT / 'artifacts/pycistopic-development-20261129/selection-02/runtime-jobs/c7a9bc8d31b04ce780ed86aad3ff4e01/runtime.log'
        require("No such device: '/outputs'" in log.read_text(encoding='utf-8', errors='replace'),
                'E_EVIDENCE', 'Missing confirmed storage error')
        record['failure_log_sha256'] = sha256(log)
        for name in ('state.json', 'model/usage.json'):
            src = worker_dir / name
            dest = out / Path(name).name
            dest.write_bytes(src.read_bytes())
        record['status'] = 'stopping_failed_storage_worker'
        record['stopped_processes'] = []
        save()
        for p in reversed(descendants):
            try:
                meta = dict(pid=p.pid, name=p.name(), created=p.create_time())
                p.terminate(); record['stopped_processes'].append(meta)
            except psutil.NoSuchProcess:
                pass
        try:
            root.terminate()
            record['stopped_processes'].append(dict(pid=root.pid, name=root.name()))
        except psutil.NoSuchProcess:
            pass
        _, alive = psutil.wait_procs([root, *descendants], timeout=30)
        require(not alive, 'E_PROCESS', 'Worker descendants still running')
        record['status'] = 'stopped_failed_storage_worker'
    except Exception as exc:
        record.update(status='intervention_failed', error=repr(exc))
    record['ended_utc'] = datetime.now(timezone.utc).isoformat()
    save()
    print(json.dumps(record, ensure_ascii=False))


if __name__ == '__main__':
    main()
