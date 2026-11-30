"""Read-only stage tables; missing observations never become zero or success."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require


def summarize(case, arm, attempt, state=None, judge=None, supervisor=None):
    state = state or {}; judge = judge or {}; supervisor = supervisor or {}
    attempts = state.get('attempts', [])
    winner_index = state.get('winning_attempt')
    winner = attempts[winner_index] if isinstance(winner_index, int) and 0 <= winner_index < len(attempts) else {}
    observation = state.get('model_observed') or {}
    runs = judge.get('runs', [])
    identities = all(not d or (d.get('case') == case and d.get('arm') == arm) for d in (state, judge))
    binding = bool(state.get('lock_sha256') and state.get('lock_sha256') == judge.get('lock_sha256') == supervisor.get('lock_sha256'))
    human_edits = state.get('human_interventions')
    artifact = state.get('artifacts') or {}
    complete_artifacts = all(artifact.get(k, {}).get('status') == 'passed' for k in ('docker_archive', 'sif'))
    internal_runs = winner.get('tests', []) + state.get('sif_tests', [])
    versions = judge.get('software_versions', [])
    passed = bool(attempt.get('status') == 'passed' and judge.get('status') == 'passed'
                  and judge.get('fidelity') == 'passed' and judge.get('budget_compliant') is True
                  and state.get('status') == 'delivered_pending_external_judge'
                  and human_edits == [] and judge.get('human_interventions') == []
                  and supervisor.get('status') == 'worker_finished' and supervisor.get('returncode') == 0
                  and len(runs) == 4 and all(r.get('status') == 'passed' for r in runs)
                  and complete_artifacts and len(internal_runs) == 4 and all(r.get('status') == 'passed' for r in internal_runs)
                  and versions and all(r.get('status') == 'passed' for r in versions)
                  and observation.get('calls') is not None and observation.get('usage_missing_calls') == []
                  and identities and binding)
    return dict(case=case, arm=arm, recorded_status=attempt.get('status', 'not_run'),
                worker_status=state.get('status'), supervisor_status=supervisor.get('status'),
                code_generation_attempts=len(attempts) if state else None,
                build_successes=sum(a.get('build', {}).get('returncode') == 0 for a in attempts) if state else None,
                winning_internal_docker_passes=sum(t.get('status') == 'passed' for t in winner.get('tests', [])) if winner else None,
                oci_export_status=artifact.get('docker_archive', {}).get('status'),
                sif_build_status=artifact.get('sif', {}).get('status'),
                internal_sif_passes=sum(t.get('status') == 'passed' for t in state.get('sif_tests', [])) if 'sif_tests' in state else None,
                external_passes=sum(r.get('status') == 'passed' for r in runs) if judge else None,
                external_planned=judge.get('planned'), fidelity=judge.get('fidelity'),
                external_budget_compliant=judge.get('budget_compliant'),
                calls=observation.get('calls'), input_tokens=observation.get('input_tokens'),
                output_tokens=observation.get('output_tokens'), usage_missing_calls=observation.get('usage_missing_calls'),
                actual_provider_model=state.get('actual_provider_model'), monetary_cost=state.get('monetary_cost'),
                elapsed_generation_seconds=state.get('elapsed_seconds'),
                elapsed_with_external_judge_seconds=attempt.get('elapsed_seconds_including_external_judging'),
                human_intervention_count=len(human_edits) if isinstance(human_edits, list) else None,
                recorded_identity_consistent=identities, lock_binding_complete=binding,
                complete_automatic_delivery=passed, external_failure_code=judge.get('code', attempt.get('code')))


def collect(batch_path, policy_path, output):
    output=Path(output); output.mkdir(parents=True, exist_ok=False)
    snapshots=output/'snapshots'; snapshots.mkdir(); sources=[]
    def capture(path):
        path=Path(path)
        if not path.is_file():return {}
        data=path.read_bytes(); destination=snapshots/f'{len(sources):03d}.json';destination.write_bytes(data)
        sources.append(dict(source=str(path),snapshot=str(destination.relative_to(output)),sha256=sha256(destination)))
        return json.loads(data)
    batch=capture(batch_path); policy=capture(policy_path)
    families=policy['planned_families'];arms=policy['planned_arms']
    require(len(families)*len(arms)==policy['planned_rows']==12,'E_PROTOCOL','Unexpected prospective denominator')
    recorded=batch.get('attempts',[]);selected={(r['case'],r['arm']):r for r in recorded}
    require(len(selected)==len(recorded),'E_DUPLICATE','Duplicate attempt row')
    require(all(c in families and a in arms for c,a in selected),'E_PROTOCOL','Unexpected case/arm')
    rows=[]
    for case in families:
        for arm in arms:
            attempt=selected.get((case,arm),{});state=judge=supervisor={}
            if attempt.get('output'):
                directory=Path(attempt['output']);state=capture(directory/'state.json')
                supervisor=capture(directory.parent/(directory.name+'.supervisor.json'))
            if attempt.get('external_judge') and attempt['external_judge']!='not_completed':judge=capture(attempt['external_judge'])
            row=summarize(case,arm,attempt,state,judge,supervisor)
            require(row['recorded_status']!='passed' or row['complete_automatic_delivery'],
                    'E_EVIDENCE','A reported pass lacks complete bound external evidence')
            rows.append(row)
    with (output/'all-12-stage-rows.tsv').open('w',encoding='utf8',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(rows[0]),delimiter='\t');writer.writeheader();writer.writerows(rows)
    groups=[]
    for arm in arms:
        subset=[r for r in rows if r['arm']==arm]
        groups.append(dict(arm=arm,planned_candidates=len(families),
            launched_attempts=sum(bool(selected.get((r['case'],arm),{}).get('started_utc')) for r in subset),
            blocked_prerequisites=sum(r['recorded_status']=='blocked_prerequisite' for r in subset),
            complete_deliveries=sum(r['complete_automatic_delivery'] for r in subset),
            rows_with_model_usage=sum(r['calls'] is not None for r in subset),
            observed_calls=sum(r['calls'] for r in subset if r['calls'] is not None)))
    write_json(output/'report.json',dict(status='observed_stage_snapshot_not_new_acceptance',
        captured_utc=datetime.now(timezone.utc).isoformat(),batch_status=batch['status'],
        script_sha256=sha256(__file__),sources=sources,rows=rows,arm_denominators=groups,
        formal_generation_attempts_recorded=batch.get('actual_generation_attempts'),
        human_control='not_run_waiting_real_operators',independent_label_review='pending_real_reviewer',
        no_scientific_runs_created=True,
        interpretation='Stage observations are not independent samples. Null usage is uncollected, not zero. Native prerequisite blocks remain in each four-family denominator. Export/build status is not runtime or fidelity acceptance.'))
    return groups


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);parser.add_argument('--policy',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();print(collect(args.batch,args.policy,args.output))
