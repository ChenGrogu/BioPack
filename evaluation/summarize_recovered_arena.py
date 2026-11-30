"""Read terminal arena evidence; keep old results and new executions distinct."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json, write_json, sha256, require
from biopack.study import verify_files


def main(lock_path, report_path, added_reuse, output, baseline_fidelity):
    lock_path, report_path, added_reuse, output = map(Path, (lock_path, report_path, added_reuse, output))
    lock, report, added = map(read_json, (lock_path, report_path, added_reuse))
    baseline_fidelity=Path(baseline_fidelity); baseline=read_json(baseline_fidelity)
    require(baseline['status']!='running' and baseline['analysis_sha256']==sha256(report_path)
            and baseline['added_reuse_sha256']==sha256(added_reuse), 'E_FROZEN', 'Baseline fidelity evidence differs')
    external={(r['family'],r['method'],r['request_sha256'],r['runtime']):r for r in baseline['rows']}
    require(len(external)==24, 'E_PROTOCOL', 'All twenty-four baseline comparisons must be recorded')
    require(report['status'] != 'running', 'E_UPSTREAM', 'Scientific execution still running')
    require(report['lock_sha256'] == added['increment_lock_sha256'] == sha256(lock_path), 'E_FROZEN', 'Selection differs')
    verify_files(lock['files'])
    require(sha256(added['source_report']) == added['source_sha256'], 'E_FROZEN', 'Historical report changed')
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    def add(item, source, kind):
        family = next(f for f in lock['families'] if f['id'] == item['family'])
        method = item['method']; runtime = 'singularity' if item['runtime'] == 'singularity-helper' else item['runtime']
        request_hash = item.get('request_sha256') or item['request']['sha256']
        inputs = [r for r in family['requests'] if r['sha256'] == request_hash]
        require(len(inputs) == 1, 'E_REQUEST', 'Unexpected request in arena output')
        path = Path(item['output']) if item.get('output') else None
        passed = item.get('status') in ('passed', 'passed_read_only_reuse') or kind == 'reused_recovered'
        result_hash = None
        if passed:
            require(path is not None, 'E_EVIDENCE', 'Passed output is absent')
            result = read_json(path / 'result.json'); result_hash = sha256(path / 'result.json')
            require(result['status'] == 'passed' and result_hash == item.get('result_sha256', result_hash), 'E_CHECKSUM', 'Changed output')
            for desc in result['outputs'].values():
                core = (path / desc['path']).resolve()
                require(core.is_relative_to(path.resolve()) and sha256(core) == desc['sha256'], 'E_CHECKSUM', 'Changed/escaped core result')
        comparison = item.get('comparison') or item.get('original_fidelity') or {}
        check=external.get((family['id'],method,request_hash,runtime))
        if check:
            if check['status']=='passed':
                require(check['result_sha256']==result_hash, 'E_FROZEN', 'Fidelity judged a different output')
            comparison=dict(status=check['status'] if check.get('code')!='E_UPSTREAM' else 'not_run')
        metrics = item.get('metrics', {})
        rows.append(dict(contract_id=family['contract_id'], family=family['id'], method=method,
            request_sha256=request_hash, request=inputs[0]['path'], runtime=runtime,
            status='passed' if passed else item['status'], origin=kind, new_execution=kind=='new_execution',
            result_path=str(path) if path else None, result_sha256=result_hash,
            independent_fidelity=comparison.get('status', 'not_rechecked_in_this_increment'),
            metrics=metrics, evidence_report=str(source), evidence_sha256=sha256(source)))
    for row in report['runs']: add(row, report_path, 'new_execution')
    for row in report.get('reused_results', []): add(row, report_path, 'reused_recovered')
    for row in added['rows']:
        verify_files(row['files']); add(row, added_reuse, 'reused_baseline_added_data')
    key = lambda row: (row['family'], row['method'], row['request_sha256'], row['runtime'])
    require(len({key(row) for row in rows}) == len(rows), 'E_DUPLICATE_EVIDENCE', 'Same arena cell counted twice')
    expected = {(family['id'], method, request['sha256'], runtime)
        for family in lock['families'] for method in [*[m['id'] for m in family['baselines']], family['tool']['tool_id']]
        for request in family['requests'] for runtime in ('docker', 'singularity')}
    # Missing reused rows after a pre-execution reader failure remain missing;
    # never fill them with an invented successful status.
    require({key(row) for row in rows} <= expected, 'E_PROTOCOL', 'Unexpected arena cell')
    summary = dict(status='terminal_arena_evidence', execution_status=report['status'], rows=rows,
        expected_runtime_cells=len(expected), recorded_runtime_cells=len(rows),
        missing_cells=[list(k) for k in sorted(expected - {key(r) for r in rows})],
        observed_status_counts=dict(Counter(r['status'] for r in rows)),
        new_execution_status_counts=dict(Counter(r['status'] for r in rows if r['new_execution'])),
        reused_runtime_results=sum(not r['new_execution'] for r in rows),
        unique_method_request_pairs=len({(r['family'],r['method'],r['request_sha256']) for r in rows}),
        independent_new_native_fits=dict(planned=2, completed=sum(r['status']=='passed' for r in report['references']),
                                        statuses=dict(Counter(r['status'] for r in report['references']))),
        new_generated_third_data_comparisons=dict(Counter(r.get('comparison',{}).get('status','not_run')
            for r in report['runs'] if r['kind']=='generated_third_data')),
        independent_fidelity_status_counts=dict(Counter(r['independent_fidelity'] for r in rows)),
        all_cells_passed_independent_fidelity=len(rows)==len(expected) and all(r['independent_fidelity']=='passed' for r in rows),
        reused_independent_native_fits=baseline['reused_independent_fits']+len({(r['method'],r['request_sha256']) for r in report['reused_results']}),
        new_model_calls=report['new_model_calls'], manual_adapter_edits=report['manual_adapter_edits'],
        monetary_cost=None, human_control_measurements=0, heldout=False, primary_outcomes_changed=False,
        algorithm_ranking=False,
        interpretation='Reused results are not new fits. Runtime cells are technical executions, not independent studies. '
            'Published annotation agreement is descriptive; differential discovery counts are not accuracy. '
            'Baseline comparisons reuse twelve independently fitted native outputs; these are not new fits.',
        sources={str(p):sha256(p) for p in (lock_path, report_path, added_reuse, baseline_fidelity, Path(__file__))})
    write_json(output / 'acceptance.json', summary)
    columns = ['contract_id','family','method','request_sha256','runtime','status','origin','new_execution',
               'independent_fidelity','accuracy_all_labeled','assignment_coverage','macro_f1','feature_count',
               'significant','result_path','result_sha256','evidence_report','evidence_sha256']
    with (output / 'matrix.tsv').open('w', encoding='utf8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, delimiter='\t', extrasaction='ignore'); writer.writeheader()
        for row in rows: writer.writerow(dict(row, **{k:row['metrics'].get(k) for k in columns if k in row['metrics']}))
    write_json(output / 'checksums.json', {p.name:sha256(p) for p in output.iterdir() if p.is_file()})
    print({k:summary[k] for k in ('execution_status','expected_runtime_cells','recorded_runtime_cells','new_execution_status_counts','reused_runtime_results')})


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    for option in ('lock','report','added-reuse','output','baseline-fidelity'): parser.add_argument('--'+option, required=True)
    args=parser.parse_args(); main(args.lock,args.report,args.added_reuse,args.output,args.baseline_fidelity)
