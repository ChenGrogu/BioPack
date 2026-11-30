"""Serial delivery/increment checks after the explicit host continuation."""
from datetime import datetime, timezone
import importlib
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256
from biopack.study import verify_files

SSD = ROOT / 'artifacts/formal-recovery-20261126'


def main():
    out = SSD / 'followup-stages-02'
    out.mkdir(exist_ok=False)
    stages = [
        ('generated_arena_increment', 'formal_generated_arena_increment_v3', 'generated-arena-increment-03'),
        ('unchanged_standalone_launchers', 'formal_portable_launcher_checks_v2', 'portable-launcher-checks-02'),
        ('human_shared_environments', 'formal_human_environment_delivery_v2', 'human-environment-delivery-02'),
        ('prospective_scpred_seeds', 'formal_scpred_seed_study_v2', 'generated-scpred-seeds-02'),
    ]
    files = {str(ROOT / 'evaluation' / (module + '.py')): sha256(ROOT / 'evaluation' / (module + '.py'))
             for _, module, _ in stages}
    files[str(Path(__file__))] = sha256(__file__)
    record = dict(status='running_serial_followups', started_utc=datetime.now(timezone.utc).isoformat(),
        files=files, stages=[], manual_operator_results='not_run', primary_trial_outcomes_changed=False,
        scope='New serial reports after the host interruption; original scientific scripts, seed selections and tolerances retained')

    def save():
        write_json(out / 'report.json', record)

    save()
    try:
        for name, module, relative in stages:
            verify_files(files)
            row = dict(stage=name, status='running_or_waiting', report=str(SSD / relative / 'report.json'))
            record['stages'].append(row)
            save()
            tick = time.monotonic()
            try:
                importlib.import_module('evaluation.' + module).main()
                actual = read_json(row['report'])
                row.update(status=actual['status'], report_sha256=sha256(row['report']))
            except Exception as exc:
                row.update(status='failed_driver', code=getattr(exc, 'code', 'E_STAGE'), error=str(exc))
            row['elapsed_seconds_including_wait'] = time.monotonic() - tick
            save()
            print(name, row['status'], flush=True)
            if row['status'] == 'failed_driver':
                raise RuntimeError('Stage driver did not produce a terminal report; later stages were not started')
        record['status'] = 'finished_inspect_individual_results'
    except Exception as exc:
        record.update(status='blocked_remaining_stages_not_run', code=getattr(exc, 'code', 'E_STAGE'), error=str(exc))
    record['ended_utc'] = datetime.now(timezone.utc).isoformat()
    save()


if __name__ == '__main__':
    main()
