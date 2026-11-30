"""Summarize terminal native checks separately from formal packaging outcomes."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import statistics
import sys
import xml.etree.ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.study import verify_files
from evaluation.archive_frozen_evaluation_sources import verify as verify_archive

BASE=ROOT/'artifacts/native-followup-20261128'
PRIMARY=ROOT/'artifacts/formal-recovery-20261126/heldout-batch-plan-04/batch.json'
PRIMARY_SHA='b0013a5919f72100ccbd503a3326104f6ab74b1032b6b7cf8626088565bcff1e'


def stage_summary(row):
    require(row['status']!='running','E_UPSTREAM','Native stage is still running')
    completed=row.get('completed_native_fit',False)
    expected={'multivi_unobserved':'completed_unobserved_native_repeat','pycistopic_second':'completed_second_input_native_fit'}
    require(completed==(row['status']==expected[row['id']]),'E_EVIDENCE','Native completion flag disagrees with terminal stage')
    if completed:
        require(row.get('returncode')==0 and not row.get('container_state',{}).get('OOMKilled',False),
            'E_EVIDENCE','Completed fit must have successful container exit')
    keys=('id','status','completed_native_fit','elapsed_seconds','returncode','container_state','deadline',
          'cleanup','code','error','output','native_comparisons','adapter_comparison','output_audit')
    result={k:row[k] for k in keys if k in row}
    if row['id']=='multivi_unobserved':
        result['epochs_by_metric']=row.get('epochs_by_metric') or None
        result['epoch_count_note']='Unobserved original script can return empty history when logging is disabled; no epoch count inferred.'
    result['packaging_acceptance']=False
    return result


def stage_timings(folder):
    """Read complete pairs only; never extrapolate full training from a prefix."""
    import json
    paths=list(Path(folder).glob('worker-*.jsonl'))
    if not paths:return dict(status='not_collected')
    require(len(paths)==1,'E_TRACE','Expected one native model worker')
    lines=paths[0].read_text(encoding='utf8').splitlines();events=[]
    for i,line in enumerate(lines):
        try:events.append(json.loads(line))
        except json.JSONDecodeError:
            require(i==len(lines)-1,'E_TRACE','Malformed interior trace event')
    starts={};durations={};completed=[]
    for event in events:
        if event['event']=='call':
            key=(event['function'],event['invocation']);require(key not in starts,'E_TRACE','Duplicate native stage call')
            starts[key]=event['elapsed_seconds']
        elif event['event']=='return':
            key=(event['function'],event['invocation']);require(key in starts,'E_TRACE','Stage returned without recorded call')
            seconds=event['elapsed_seconds']-starts.pop(key);require(seconds>=0,'E_TRACE','Negative native duration')
            durations.setdefault(event['function'],[]).append(seconds)
            if event['function']=='_sample_topics':completed.append(event['invocation'])
    require(completed==list(range(len(completed))),'E_TRACE','Native iteration sequence is discontinuous')
    samples=durations.get('_sample_topics',[])
    resources=Path(folder)/'observer-resources.json'
    return dict(status='terminal_trace_summary',trace_sha256=sha256(paths[0]),completed_sampling_iterations=len(samples),
        initialization_seconds=durations.get('_initialize',[]),sampling_seconds_total=sum(samples),
        sampling_seconds_median=statistics.median(samples) if samples else None,
        worker_finished=any(e['event']=='worker_finished' for e in events),
        final_cgroup=read_json(resources) if resources.exists() else None,
        limitation='Observed native call. Timings are measured stages; no extrapolation or observer-free performance claim.')


def main(output,bank):
    output=Path(output).resolve();require(not output.exists(),'E_OUTPUT_EXISTS','Keep prior summaries')
    path=BASE/'series-01/report.json';report=read_json(path);protocol_path=path.parent/'protocol.json';protocol=read_json(protocol_path)
    require(report['status'] in ('terminal_check_individual_stage_results','blocked_remaining_not_run'),
        'E_UPSTREAM','Native follow-up queue has not reached a terminal record')
    require(sha256(protocol_path)==report['protocol_sha256'],'E_CHECKSUM','Native protocol changed')
    verify_files(protocol['files']);archive=verify_archive(BASE/'frozen-source-snapshot-01')
    require(sha256(PRIMARY)==PRIMARY_SHA,'E_FROZEN','Primary formal comparison changed')
    rows=[]
    for row in report['stages']:
        verify_files(row.get('output_files',{}));rows.append(stage_summary(row))
    require(len({r['id'] for r in rows})==len(rows),'E_EVIDENCE','Repeated native stage identity')
    require(report['completed_native_fits']==sum(r['completed_native_fit'] for r in rows),'E_EVIDENCE','Native fit count disagrees')
    for stage in protocol['stages']:
        if stage['id'] not in {r['id'] for r in rows}:
            rows.append(dict(id=stage['id'],status='not_run',completed_native_fit=False,packaging_acceptance=False))
    timing=stage_timings(BASE/'series-01/pycistopic-second/output')
    previous=ROOT/'artifacts/training-recovery-20261127/pycistopic-low-overhead-05'
    first=read_json(previous/'report.json');require(first['status']=='native_fit_completed_not_packaging_acceptance','E_UPSTREAM','First native fit not completed')
    first_audit=ROOT/'artifacts/training-recovery-20261127/pycistopic-completion-audit-01.json'
    require(read_json(first_audit)['status']=='passed_native_output_audit','E_UPSTREAM','First native audit missing')
    bank=Path(bank).resolve();manifest=read_json(bank/'manifest.json');verification=read_json(bank/'installed-wheel-verification-01.json')
    require(verification['status']=='passed_portable_example_checks' and verification['manifest_sha256']==sha256(bank/'manifest.json'),
        'E_UPSTREAM','Example bank verification missing or stale')
    require(len(manifest.get('request_groups',[]))==3 and all(len(g['methods'])>=2 for g in manifest['request_groups']),
        'E_INTERCHANGEABILITY','Three complete common-request example groups required')
    for relative,digest in manifest['files'].items():
        p=(bank/relative).resolve();require(p.is_relative_to(bank) and sha256(p)==digest,'E_CHECKSUM','Example bank changed')
    selected=next(r for r in rows if r['id']=='pycistopic_second')
    second_complete=selected['completed_native_fit'] and selected.get('output_audit',{}).get('status')=='passed_native_output_audit'
    test_reports=[];unique_tests=set()
    for name in ('native-followup-tests-01.xml','profile-example-bank-tests-04.xml','summary-tests-01.xml','pycistopic-development-tests-03.xml'):
        test_path=BASE/name;document=ET.parse(test_path)
        tests=list(document.iter('testcase'))
        require(tests and all(not list(t.iter('failure')) and not list(t.iter('error')) and not list(t.iter('skipped')) for t in tests),
            'E_TEST','Targeted evaluator test did not pass')
        unique_tests.update((t.get('classname'),t.get('name')) for t in tests)
        test_reports.append(dict(path=str(test_path),sha256=sha256(test_path),passed=len(tests)))
    files={str(p):sha256(p) for p in [Path(__file__),path,protocol_path,PRIMARY,first_audit,previous/'report.json',
        bank/'manifest.json',bank/'installed-wheel-verification-01.json']}
    summary=dict(status='terminal_development_native_evidence',created_utc=datetime.now(timezone.utc).isoformat(),files=files,
        queue_status=report['status'],stages=rows,new_complete_native_fits=report['completed_native_fits'],
        new_adapter_analyses=0,new_images=0,new_sif=0,new_model_calls=0,model_monetary_cost=None,
        model_call_scope='BioPack packaging-agent calls; Codex-assisted evaluation development is not a human control',
        original_formal_results=dict(planned=12,passed=4,failed=5,blocked=3,unchanged=True,sha256=PRIMARY_SHA),
        source_archive=archive,
        evaluator_tests=dict(unique_passed=len(unique_tests),reports=test_reports,scope='Software fixtures only, not scientific analyses'),
        pycistopic=dict(first_input=dict(cells=10970,regions=111680,elapsed_seconds=first['elapsed_seconds'],audit=str(first_audit)),
            second_input=timing,both_inputs_native_feasible_under_new_budget=second_complete,
            original_budget_seconds=3600,development_budget_seconds=7200,automated_packaging='not_run',
            next_gate='Separate development automatic adaptation, both-input fidelity and runtime checks' if second_complete else 'Record native failure before any adapter generation'),
        portable_examples=dict(path=str(bank),manifest_sha256=sha256(bank/'manifest.json'),verification=verification,
            fits_added=0,method_fidelity_checks_added=0,output_negatives_are_modified_copies=True,request_groups=manifest['request_groups']),
        catalogue=dict(profiles=91,input_rules=33,validated=0,files_changed=False),
        external_hpc='not_run',human_controls='prepared_not_issued',independent_review='pending',
        claim='Development follow-up only. Complete native fitting, numerical agreement and automated packaging remain separate outcomes.')
    write_json(output,summary);print(output,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);parser.add_argument('--bank',required=True)
    args=parser.parse_args();main(args.output,args.bank)
