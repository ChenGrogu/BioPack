"""Verify an inner deadline on one pinned image; no scientific workload."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, write_json, require, sha256
from evaluation.bounded_native_container import guarded_command
from evaluation.formal_serial_recovery_v3 import idle


def main(output, image, python):
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    owner = uuid.uuid4().hex; name = 'biopack-deadline-' + owner
    row = dict(status='running', image_id=image, started_utc=datetime.now(timezone.utc).isoformat(),
        new_scientific_fits=0, fixture='Python sleeps 60 seconds; inner timeout 3 seconds',
        scope='Detached Docker client exits first. Only this image and diagnostic wrapper are verified.',
        driver_sha256=sha256(__file__), wrapper_sha256=sha256(ROOT / 'evaluation/bounded_native_container.py'))
    write_json(out / 'report.json', row)
    with process.runtime_session():
        try:
            idle()
            cmd = guarded_command(['docker', 'run', '--detach', '--name', name,
                '--label', 'biopack.deadline.owner=' + owner, '--network', 'none',
                '--read-only', '--user', '65532:65532', '--cpus', '1', '--memory', '128m',
                '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--entrypoint', python,
                image, '-c', 'import time; time.sleep(60)'], 3)
            result = process.run(cmd, capture_output=True, text=True, timeout=30)
            require(result.returncode == 0, 'E_LAUNCH', 'Detached fixture failed')
            cid = result.stdout.strip()
            row.update(command=cmd, container_id=cid, client_returncode=result.returncode)
            write_json(out / 'report.json', row)
            time.sleep(5)
            result = process.run(['docker', 'inspect', cid], capture_output=True, text=True, timeout=30)
            require(result.returncode == 0, 'E_INSPECT', 'Cannot inspect fixture')
            info = json.loads(result.stdout)[0]
            require(info['Config']['Labels'].get('biopack.deadline.owner') == owner,
                    'E_OWNERSHIP', 'Fixture ownership changed')
            row['container_state'] = info['State']
            require(not info['State']['Running'] and info['State']['ExitCode'] == 124
                    and not info['State']['OOMKilled'], 'E_DEADLINE', 'Deadline did not work')
            row['status'] = 'passed'
        except Exception as exc:
            row.update(status='failed', code=getattr(exc, 'code', 'E_DEADLINE'), error=str(exc))
        finally:
            result = process.run(['docker', 'inspect', name], capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                info = json.loads(result.stdout)[0]
                require(info['Config']['Labels'].get('biopack.deadline.owner') == owner,
                        'E_OWNERSHIP', 'Refuse unrelated cleanup')
                removed = process.run(['docker', 'rm', '--force', name], capture_output=True, text=True, timeout=30)
                row['cleanup_returncode'] = removed.returncode
            row['ended_utc'] = datetime.now(timezone.utc).isoformat()
            write_json(out / 'report.json', row)
    print(row['status'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--output', required=True)
    parser.add_argument('--image', required=True); parser.add_argument('--python', default='python')
    args = parser.parse_args(); main(args.output, args.image, args.python)
