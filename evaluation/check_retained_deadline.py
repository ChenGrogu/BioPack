"""Real SIGTERM-resistant container fixture for retained exit-state transport."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, write_json, sha256, require
from evaluation.bounded_native_container_v2 import run
from evaluation.formal_serial_recovery_v3 import idle


def main(output, image, python):
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    row = dict(status='running', image_id=image, new_scientific_fits=0,
        started_utc=datetime.now(timezone.utc).isoformat(),
        fixture='Ignore SIGTERM and sleep 60s; timer signals at 3s and kills after 15s grace',
        files={str(p): sha256(p) for p in [Path(__file__), ROOT / 'evaluation/bounded_native_container_v2.py']})
    write_json(out / 'report.json', row)
    try:
        idle()
        cmd = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '65532:65532',
               '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--cpus', '1', '--memory', '128m',
               '--entrypoint', python, image, '-c',
               'import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(60)']
        with process.runtime_session(), (out / 'runtime.log').open('w', encoding='utf8') as log:
            try: run(cmd, log, 3, row)
            except Exception as exc:
                row.update(observed_code=getattr(exc, 'code', 'E_FIXTURE'), observed_message=str(exc))
        state = row.get('container_state', {})
        require(row.get('observed_code') == 'E_RUNTIME_TERMINATED'
                and state.get('ExitCode') == 137 and state.get('OOMKilled') is False
                and not state.get('Running') and row['retained_state_cleanup']['returncode'] == 0,
                'E_FIXTURE', 'Expected SIGKILL with retained non-OOM state and successful cleanup')
        text = (out / 'runtime.log').read_bytes()
        require(b'sending signal TERM' in text and b'sending signal KILL' in text,
                'E_FIXTURE', 'Both inner timer signals must be present')
        row.update(status='passed', runtime_log_sha256=sha256(out / 'runtime.log'))
    except Exception as exc:
        row.update(status='failed', code=getattr(exc, 'code', 'E_FIXTURE'), error=str(exc))
    row['ended_utc'] = datetime.now(timezone.utc).isoformat(); write_json(out / 'report.json', row)
    print(row['status'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--output', required=True)
    parser.add_argument('--image', required=True); parser.add_argument('--python', required=True)
    args = parser.parse_args(); main(args.output, args.image, args.python)
