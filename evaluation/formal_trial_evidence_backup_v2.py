"""Bounded backup of terminal trial evidence; inputs and images stay separate."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require

SSD = ROOT / 'artifacts/formal-recovery-20261126'
BATCH = SSD / 'heldout-batch-plan-04/batch.json'
TERMINAL = {'completed_eligible_attempts_and_recorded_blocked_rows', 'interrupted_incomplete', 'blocked_prerequisite_or_host'}


def selected_files(trial, row):
    files = set()
    for name in ('state.json', 'capability.json', 'classification.json', 'plan.json'):
        path = trial / name
        if path.is_file():
            files.add(path)
    for path in (trial / 'model').rglob('*'):
        if path.is_file() and path.suffix in ('.json', '.jsonl', '.txt', '.log'):
            files.add(path)
    state = read_json(trial / 'state.json')
    tests = list(state.get('sif_tests', []))
    for attempt in state.get('attempts', []):
        folder = trial / f"repair-{attempt['index']:02d}"
        for name in ('tool.json', 'generation.json', 'feedback.json', 'repair.patch', 'build.log'):
            path = folder / name
            if path.is_file():
                files.add(path)
        tests.extend(attempt.get('tests', []))
    for test in tests:
        dest = Path(test['output']).resolve()
        require(dest.is_relative_to(trial.resolve()), 'E_PATH', 'Test output outside trial')
        for name in ('result.json', 'provenance.json', 'input-storage-receipt.json'):
            path = dest / name
            if path.is_file():
                files.add(path)
        for path in (dest / 'logs').glob('*.log'):
            if path.is_file():
                files.add(path)
        if (dest / 'result.json').is_file():
            result = read_json(dest / 'result.json')
            for descriptor in result.get('outputs', {}).values():
                if isinstance(descriptor, dict) and descriptor.get('path'):
                    path = (dest / descriptor['path']).resolve()
                    require(path.is_relative_to(dest), 'E_PATH', 'Result file outside output directory')
                    if path.is_file():
                        files.add(path)
    return sorted(files)


def main():
    out = SSD / 'formal-trial-evidence-backup-02'
    out.mkdir(exist_ok=False)
    record = dict(status='watching_terminal_trials', started_utc=datetime.now(timezone.utc).isoformat(),
                  driver_sha256=sha256(__file__), trials=[], new_scientific_fits=0,
                  scope='Selected terminal model/code/result evidence only; not full image, raw-data or work-directory backup')
    write_json(out / 'report.json', record)
    seen = set()
    start = time.monotonic()
    try:
        while True:
            batch = read_json(BATCH)
            for row in batch.get('attempts', []):
                key = (row['case'], row['arm'])
                if key in seen or row['status'] not in ('passed', 'failed') or not row.get('output'):
                    continue
                seen.add(key)
                trial = Path(row['output'])
                dest = out / trial.name
                dest.mkdir()
                item = dict(case=row['case'], arm=row['arm'], original_status=row['status'],
                            status='copying', files=[], skipped=[])
                record['trials'].append(item)
                try:
                    require(shutil.disk_usage(out).free > 5 * 1024**3, 'E_HOST_STORAGE', 'Keep 5 GiB free on evidence volume')
                    files = selected_files(trial, row)
                    extras = [trial.parent / (trial.name + suffix) for suffix in (
                        '.external-judge.json', '.supervisor.json', '.stdout.log', '.stderr.log')]
                    files += [p for p in extras if p.is_file()]
                    for path in files:
                        require(not path.is_symlink(), 'E_PATH', 'Do not back up an indirect evidence file')
                        if path.stat().st_size > 128 * 1024**2:
                            item['skipped'].append(dict(source=str(path), reason='File exceeds selected evidence size limit'))
                            continue
                        rel = path.relative_to(trial) if path.is_relative_to(trial) else Path('external') / path.name
                        copy = dest / rel
                        copy.parent.mkdir(parents=True, exist_ok=True)
                        expected = sha256(path)
                        shutil.copyfile(path, copy)
                        require(sha256(copy) == expected == sha256(path), 'E_CHECKSUM', 'Evidence changed during copy')
                        item['files'].append(dict(source=str(path), copy=str(copy.relative_to(out)), sha256=expected, bytes=copy.stat().st_size))
                    item['status'] = 'passed_selected_evidence_copy' if not item['skipped'] else 'partial_size_limited_copy'
                except Exception as exc:
                    item.update(status='failed', code=getattr(exc, 'code', 'E_BACKUP'), error=str(exc))
                write_json(out / 'report.json', record)
            if batch['status'] in TERMINAL:
                record['status'] = 'completed_selected_evidence_backups' if all(r['status'] == 'passed_selected_evidence_copy' for r in record['trials']) else 'incomplete_backups'
                record['terminal_batch_sha256'] = sha256(BATCH)
                break
            require(time.monotonic() - start < 5 * 86400, 'E_UPSTREAM_TIMEOUT', 'Bounded five-day watch expired')
            time.sleep(10)
    except Exception as exc:
        record.update(status='blocked', code=getattr(exc, 'code', 'E_BACKUP'), error=str(exc))
    record['ended_utc'] = datetime.now(timezone.utc).isoformat()
    write_json(out / 'report.json', record)
    print(record['status'], flush=True)


if __name__ == '__main__':
    main()
