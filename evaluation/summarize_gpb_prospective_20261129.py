"""Generate a terminal evidence table, without merging original and replay denominators."""
from pathlib import Path
from datetime import datetime, timezone
import csv
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files


def main():
    base=ROOT/'artifacts/gpb-prospective-20261129';out=base/'terminal-summary-01';out.mkdir(exist_ok=False)
    rows=[];files={str(Path(__file__)):sha256(__file__)};groups=[]
    for label,folder,expected in [('original','batch-01','completed_four_frozen_attempts'),('development_replay','inherited-replay-batch-01','completed_two_development_attempts')]:
        path=base/folder/'batch.json';batch=read_json(path)
        require(batch['status']==expected,'E_PREREQUISITE','Incomplete experiment group')
        files[str(path)]=sha256(path);lock=Path(batch['lock']);verify_files(read_json(lock)['files']);files[str(lock)]=sha256(lock)
        group=dict(group=label,planned=len(batch['attempts']),passed=0,failed=0,planned_runtime_cells=4*len(batch['attempts']),runtime_fidelity={})
        for trial in batch['attempts']:
            source=Path(trial['output']);state=read_json(source/'state.json');judge_path=Path(trial['external_judge']);judge=read_json(judge_path)
            require(sha256(judge_path)==trial['external_judge_sha256'],'E_CHECKSUM','Judge changed')
            require(sha256(source/'state.json')==judge['attempt_state_sha256'],'E_CHECKSUM','State changed')
            files[str(judge_path)]=sha256(judge_path);files[str(source/'state.json')]=sha256(source/'state.json')
            selected=read_json(source/'selected-interface.json') if (source/'selected-interface.json').exists() else {}
            if selected: files[str(source/'selected-interface.json')]=sha256(source/'selected-interface.json')
            obs=state['model_observed'];artifacts=state.get('artifacts',{})
            row=dict(group=label,case=trial['case'],arm=trial['arm'],pipeline=trial['status'],target_id_supplied=selected.get('target_interface_was_supplied'),
                selected_interface=selected.get('selection',{}).get('contract_id'),
                generated_attempts=len(state['attempts']),image_builds_passed=sum(a.get('build',{}).get('returncode')==0 for a in state['attempts']),
                docker_archive=artifacts.get('docker_archive',{}).get('status','not_run'),sif=artifacts.get('sif',{}).get('status','not_run'),
                internal_execution_checks_passed=sum(t['status']=='passed' for a in state['attempts'] for t in a.get('tests',[])),
                internal_execution_checks_failed=sum(t['status']=='failed' for a in state['attempts'] for t in a.get('tests',[])),
                fidelity=judge['fidelity'],budget_compliant=judge['budget_compliant'],model_calls=obs['calls'],input_tokens=obs['input_tokens'],output_tokens=obs['output_tokens'],
                elapsed_seconds=trial['elapsed_seconds'],monetary_cost=None,manual_adapter_changes=len(state['human_interventions']),
                independent_runtime_comparisons_passed=sum(r['status']=='passed' for r in judge['runs']),
                independent_runtime_comparisons_failed=sum(r['status']=='failed' for r in judge['runs']),
                independent_runtime_comparisons_not_run=sum(r['status']=='not_run' for r in judge['runs']))
            for run in judge['runs']:
                group['runtime_fidelity'][run['status']]=group['runtime_fidelity'].get(run['status'],0)+1
            group[trial['status']]+=1;rows.append(row)
        groups.append(group)
    with (out/'attempts.tsv').open('w',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),delimiter='\t');writer.writeheader();writer.writerows(rows)
    for name in ('comparison-limitation-01.json','comparison-limitation-02.json','comparison-limitation-03.json',
                 'harness-tests-01.xml','comparator-tests-01.xml','portable-delivery-01/report.json','portable-delivery-02/report.json',
                 'portable-finalization-01/report.json','archive-restore-01/report.json','glmgampoi-numeric-diagnostic-01/report.json','glmgampoi-numeric-diagnostic-02/report.json'):
        path=base/name;require(path.is_file(),'E_EVIDENCE','Required final evidence absent: '+name);files[str(path)]=sha256(path)
    old=ROOT/'artifacts/formal-recovery-20261126/heldout-batch-plan-04/batch.json'
    require(sha256(old)=='b0013a5919f72100ccbd503a3326104f6ab74b1032b6b7cf8626088565bcff1e','E_FROZEN','Original formal results changed')
    oldlock=ROOT/'artifacts/pycistopic-development-20261129/selection-02/lock.json'
    verify_files(read_json(oldlock)['files']);files[str(old)]=sha256(old);files[str(oldlock)]=sha256(oldlock)
    report=dict(status='terminal_evidence_indexed',created_utc=datetime.now(timezone.utc).isoformat(),groups=groups,attempts=rows,
        original_formal_results=dict(passed=4,failed=5,prerequisite_blocked=3,unchanged=True),
        interpretation='Descriptive warm-environment packaging only. Initial prompt asymmetry and numerical thread mismatch are disclosed. Development replay cannot replace original outcomes or count as new unseen methods.',
        lifecycle_validated_profiles=0,production_controller='0.8.3',experimental_controller='isolated 0.8.4rc3',
        human_control='not_run_pending_real_operators',independent_source_review='not_run',direct_hpc='not_run',monetary_cost=None,
        delivery=read_json(base/'portable-finalization-01/report.json'),delivery_analysis=read_json(base/'portable-delivery-02/report.json'),
        numeric_diagnostic=read_json(base/'glmgampoi-numeric-diagnostic-01/report.json'),
        numeric_followup=read_json(base/'glmgampoi-numeric-diagnostic-02/report.json'),files=files)
    files[str(out/'attempts.tsv')]=sha256(out/'attempts.tsv');write_json(out/'acceptance.json',report)
    print(json.dumps(groups,indent=2),flush=True)


if __name__=='__main__':main()
