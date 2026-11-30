"""Preserve nested observed failures separately from the terminal verdict."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json, write_json, sha256, require


def collect(batch_path, output):
    output = Path(output)
    output.mkdir(exist_ok=False)
    snapshots = output / 'snapshots'
    snapshots.mkdir()
    sources = []

    def capture(path):
        path = Path(path)
        if not path.is_file():
            return {}
        target = snapshots / f'{len(sources):03d}.json'
        target.write_bytes(path.read_bytes())
        sources.append(dict(source=str(path), snapshot=str(target.relative_to(output)), sha256=sha256(target)))
        return read_json(target)

    batch = capture(batch_path)
    rows = []
    for trial in batch.get('attempts', []):
        failures = []
        state = {}
        judge = {}
        if trial.get('output'):
            state = capture(Path(trial['output']) / 'state.json')
            require(not state or (state['case'], state['arm']) == (trial['case'], trial['arm']),
                    'E_ID', 'Trial identity differs from state')
            for attempt in state.get('attempts', []):
                if attempt.get('status') == 'failed':
                    failures.append(dict(level='repair_attempt', index=attempt['index'],
                        stage=attempt.get('stage'), code=attempt.get('code'), message=attempt.get('error')))
                for index, test in enumerate(attempt.get('tests', [])):
                    if test.get('status') != 'failed':
                        continue
                    for error in test.get('errors', []):
                        failures.append(dict(level='analysis_test', index=attempt['index'], test_index=index,
                            stage='analysis', code=error.get('code'), message=error.get('message'),
                            output=test.get('output'), request_sha256=test.get('request_sha256')))
            for index, test in enumerate(state.get('sif_tests', [])):
                if test.get('status') == 'failed':
                    for error in test.get('errors', []):
                        failures.append(dict(level='sif_test', index=index, stage='singularity',
                            code=error.get('code'), message=error.get('message'), output=test.get('output')))
        verdict = trial.get('external_judge')
        if verdict and verdict != 'not_completed':
            judge = capture(verdict)
            require((judge['case'], judge['arm']) == (trial['case'], trial['arm']),
                    'E_ID', 'External verdict identity differs')
            for index, run in enumerate(judge.get('runs', [])):
                if run.get('status') == 'failed':
                    failures.append(dict(level='external_check', index=index, stage='external_evaluation',
                        code=run.get('code'), message=run.get('error'), output=run.get('output')))
        codes = dict(Counter(f['code'] for f in failures if f.get('code')))
        rows.append(dict(case=trial['case'], arm=trial['arm'], recorded_status=trial['status'],
            worker_terminal_code=state.get('code'), external_terminal_code=judge.get('code'),
            nested_failure_records=failures, recorded_code_counts=codes,
            observed_host_launch_failure='E_RUNTIME_HOST' in codes,
            model_usage=state.get('model_observed'), verdict_changed=False))
    report = dict(status='observed_failure_ledger_not_new_judgment',
        captured_utc=datetime.now(timezone.utc).isoformat(), batch_status=batch['status'],
        driver_sha256=sha256(__file__), sources=sources, rows=rows, new_scientific_fits=0,
        interpretation='Nested failure counts describe recorded events, not independent methods, scientific failures or proven causes. Multiple codes may belong to one trial. The final external verdict and original denominators are unchanged. Running rows remain incomplete.')
    write_json(output / 'report.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    report = collect(args.batch, args.output)
    print(report['status'])
    for row in report['rows']:
        if row['nested_failure_records']:
            print(row['case'], row['arm'], row['recorded_code_counts'])
