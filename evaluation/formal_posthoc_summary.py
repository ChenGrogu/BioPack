"""Summarize the completed exposed-method diagnostic, never primary success."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require


def summarize(output):
    root=ROOT/'artifacts/formal-recovery-20261126'
    source=root/'posthoc-prompt-parity-02/report.json';report=read_json(source)
    require(report['status']=='completed_posthoc_attempts_inspect_outcomes','E_ACTIVE_STUDY','Diagnostic not terminal')
    require([r['case'] for r in report['attempts']]==['scpred','limma_voom','macs3'],'E_EVIDENCE','Changed diagnostic selection')
    output=Path(output);output.mkdir(parents=True,exist_ok=False);rows=[];sources={str(source):sha256(source)}
    for row in report['attempts']:
        folder=Path(row['output']);state_path=folder/'state.json';state=read_json(state_path)
        judge_path=Path(row['external_judge']);judge=read_json(judge_path)
        require(sha256(judge_path)==row['external_judge_sha256'] and sha256(state_path)==judge['attempt_state_sha256']
            and row['status']==judge['status'],'E_EVIDENCE','Diagnostic state or judgment changed')
        sources.update({str(state_path):sha256(state_path),str(judge_path):sha256(judge_path)})
        runtimes=[]
        for run in judge['runs']:
            prov_path=Path(run['output'])/'provenance.json';prov=read_json(prov_path)
            runtimes.append(dict(runtime=run['runtime'],status=run['status'],comparison=run.get('comparison'),
                request_sha256=run['request_sha256'],runtime_scope=prov.get('runtime_scope'),
                runtime_version=prov.get('runtime_version'),provenance_sha256=sha256(prov_path)))
        rows.append(dict(method=row['case'],status=judge['status'],fidelity=judge['fidelity'],
            budget_compliant=judge['budget_compliant'],observed_model_usage=state['model_observed'],
            requested_model='gpt-6-astra',actual_provider_model=state.get('actual_provider_model'),monetary_cost=state.get('monetary_cost'),
            image_id=state['image_id'],artifacts=state['artifacts'],winning_attempt=state['winning_attempt'],
            earlier_attempts=[a for a in state['attempts'] if a['index']!=state['winning_attempt']],
            successful_runtime_comparisons=runtimes,elapsed_seconds=state['elapsed_seconds'],
            elapsed_seconds_including_external_judge=row['elapsed_seconds_including_external_judge']))
    result=dict(status='completed_readonly_posthoc_summary',created_utc=datetime.now(timezone.utc).isoformat(),
        sources=sources,driver_sha256=sha256(__file__),methods=rows,planned=3,passed=sum(r['status']=='passed' for r in rows),
        successful_container_analyses=sum(x['status']=='passed' for r in rows for x in r['successful_runtime_comparisons']),
        model_calls=sum(r['observed_model_usage']['calls'] for r in rows),
        input_tokens=sum(r['observed_model_usage']['input_tokens'] for r in rows),
        output_tokens=sum(r['observed_model_usage']['output_tokens'] for r in rows),
        new_independent_original_fits=0,new_unseen_methods=0,new_datasets=0,new_analyses_in_this_summary=0,
        primary_results_changed=False,monetary_cost=None,human_measurements=0,
        design='Post-hoc generic-prompt clarification on three exposed families with an explicit pre-run storage change to E. '
               'Not a fresh heldout study, pure one-sentence causal comparison or controlled speed experiment. '
               'Generated adapters were not manually edited. Experimental generic entrypoints are not production registrations.')
    write_json(output/'report.json',result)
    print({k:result[k] for k in ('status','planned','passed','successful_container_analyses','model_calls','input_tokens','output_tokens')})


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args();summarize(a.output)
