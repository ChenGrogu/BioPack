"""Read-only foreground progress stream for the finite study queues."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json

SSD = ROOT / 'artifacts/formal-recovery-20261126'
REPORTS = [
    'bulk-atac-complete-recovery-02/report.json', 'limma-host-replay-01/report.json',
    'generated-portable-checks-01/report.json', 'heldout-batch-plan-04/batch.json',
    'multivi-prefit-diagnostics-02/report.json', 'generated-arena-increment-03/report.json',
    'portable-launcher-checks-02/report.json', 'human-environment-delivery-02/report.json',
    'generated-scpred-seeds-02/report.json', 'followup-stages-02/report.json',
    'formal-trial-evidence-backup-02/report.json',
]


def main(seconds):
    previous = {}
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        records = {}
        for name in REPORTS:
            try:
                doc = read_json(SSD / name)
                rows = doc.get('attempts', doc.get('runs', doc.get('trials', doc.get('stages', []))))
                view = dict(status=doc['status'], rows=[{k: row[k] for k in (
                    'case', 'arm', 'family', 'stage', 'dataset', 'runtime', 'status', 'code') if k in row}
                    for row in rows if isinstance(row, dict)])
                records[name] = doc
                if name.startswith('heldout-'):
                    active = []
                    for row in rows:
                        if row.get('status') != 'running' or not row.get('output'):
                            continue
                        directory = Path(row['output'])
                        state = read_json(directory / 'state.json')
                        item = dict(case=row['case'], arm=row['arm'], worker_status=state['status'],
                            worker_stage=state.get('stage'),
                            repairs=[dict(index=a['index'], stage=a.get('stage'), status=a['status'],
                                code=a.get('code'), tests=[t['status'] for t in a.get('tests', [])])
                                for a in state.get('attempts', [])])
                        item['sif_results'] = [read_json(p)['status'] for p in sorted(directory.glob('sif-*/result.json'))]
                        active.append(item)
                    view['active'] = active
                if previous.get(name) != view:
                    print(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(), report=name, **view)), flush=True)
                    previous[name] = view
            except (FileNotFoundError, json.JSONDecodeError, KeyError):
                # A producer may be creating or writing the next snapshot.
                # Never infer a terminal state from a partial/missing file.
                continue
        end = records.get('followup-stages-02/report.json', {}).get('status')
        if end in ('finished_inspect_individual_results', 'blocked_remaining_stages_not_run'):
            print('RECOVERY_CHAIN_TERMINAL_REVIEW_INDIVIDUAL_REPORTS', flush=True)
            return
        time.sleep(10)
    print('WATCH_TIME_LIMIT_REACHED_NO_STATUS_INFERRED', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--seconds', type=int, default=5 * 86400)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 5 * 86400:
        parser.error('seconds must be between 1 and 432000')
    main(args.seconds)
