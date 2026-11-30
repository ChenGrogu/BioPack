"""One bounded, read-only report stage after the existing experiment queues.

This creates tables/figures, never new fits, assisted repairs or acceptance.
Manual controls and independent review remain separate from these observations.
"""
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require

SSD = ROOT/'artifacts/formal-recovery-20261126'
TERMINAL_REPORTS = {
    'serial-recovery-batch-03/report.json': {'finished_check_individual_stage_results', 'blocked_remaining_stages_not_run'},
    'bulk-atac-full-chain-01/report.json': {'passed', 'failed', 'incomplete', 'blocked'},
    'heldout-batch-plan-03/batch.json': {'completed_eligible_attempts_and_recorded_blocked_rows', 'interrupted_incomplete', 'blocked_prerequisite_or_host'},
    'generated-arena-increment-02/report.json': {'passed', 'incomplete', 'blocked'},
    'portable-launcher-checks-01/report.json': {'passed_docker_standalone_only', 'incomplete', 'blocked'},
    'human-environment-delivery-01/report.json': {'prepared_not_issued', 'blocked'},
    'generated-scpred-seeds-01/report.json': {'passed', 'incomplete', 'blocked'},
}


def main():
    out=SSD/'automatic-terminal-snapshot-01';out.mkdir(exist_ok=False)
    record=dict(status='waiting_for_existing_finite_queues', started_utc=datetime.now(timezone.utc).isoformat(),
                driver_sha256=sha256(__file__), new_scientific_fits=0, source_mutations=False,
                publication_complete=False, human_results_consumed=False, reports=[])
    write_json(out/'report.json',record);started=time.monotonic()
    try:
        while True:
            current={name:read_json(SSD/name).get('status') if (SSD/name).is_file() else None
                     for name in TERMINAL_REPORTS}
            if all(current[name] in states for name,states in TERMINAL_REPORTS.items()):break
            require(time.monotonic()-started<5*86400, 'E_UPSTREAM_TIMEOUT', 'Bounded five-day wait expired; no results inferred')
            time.sleep(10)
        record['status']='capturing_actual_reports';write_json(out/'report.json',record)
        (out/'snapshots').mkdir()
        for number,name in enumerate(TERMINAL_REPORTS):
            source=SSD/name;copy=out/'snapshots'/f'{number:02d}.json'
            copy.write_bytes(source.read_bytes());doc=read_json(copy)
            require(doc['status'] in TERMINAL_REPORTS[name], 'E_REPORT_STATE', 'A prerequisite is no longer terminal')
            record['reports'].append(dict(source=str(source),snapshot=str(copy.relative_to(out)),
                                          sha256=sha256(copy),status=doc['status']))
        from evaluation.formal_heldout_summary import collect as summarize
        from evaluation.formal_publication_evidence import collect, plot
        policy=SSD/'heldout-feasibility-policy-01/policy.json'
        summary=SSD/'heldout-summary-automatic-terminal-01'
        groups=summarize(SSD/'heldout-batch-plan-03/batch.json',policy,summary)
        figures=SSD/'publication-evidence-automatic-terminal-01'
        evidence=collect(figures);plot(figures,evidence)
        record.update(status='captured_terminal_reports_not_final_acceptance',
            automatic_batch_completed=current['heldout-batch-plan-03/batch.json']=='completed_eligible_attempts_and_recorded_blocked_rows',
            arm_denominators=groups, formal_summary=str(summary/'report.json'),
            formal_summary_sha256=sha256(summary/'report.json'), evidence_snapshot=str(figures/'evidence.json'),
            evidence_sha256=sha256(figures/'evidence.json'),
            reporting_drivers={str(p):sha256(p) for p in [ROOT/'evaluation/formal_heldout_summary.py',ROOT/'evaluation/formal_publication_evidence.py']},
            visual_review='pending_agent_or_author_review',
            human_controls='No new operator results are synthesized or adjudicated by this reporting stage',
            interpretation='Terminal includes failed/blocked outcomes. Inspect individual rows. This is not a claim that all analyses passed or that the manuscript is ready.')
    except Exception as exc:
        record.update(status='blocked_reporting',code=getattr(exc,'code','E_REPORTING'),error=str(exc))
    record.update(ended_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds_including_wait=time.monotonic()-started)
    write_json(out/'report.json',record)
    print(record['status'],flush=True)


if __name__=='__main__':main()
