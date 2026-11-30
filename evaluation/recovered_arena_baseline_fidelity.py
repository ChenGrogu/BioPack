"""Bind and reuse already-frozen native outputs; no new native fits or tolerance changes."""
import argparse
import copy
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from evaluation.experiment_judge import native_bulk
from evaluation.scmap_compare import compare as scmap_compare
from evaluation.singler_compare import compare as singler_compare

STUDY = Path('D:/BioPack/formal-study-20261125')


def path_independent_request(request):
    """Only transport filenames may differ; retain every scientific/resource field."""
    result = copy.deepcopy(request)
    for desc in result['inputs'].values():
        require(desc.get('sha256'), 'E_CHECKSUM', 'Content receipt is required')
        desc['path'] = 'sha256:' + desc['sha256']
    return result


def freeze(increment_lock, output):
    increment_lock, output = Path(increment_lock), Path(output)
    require(not output.exists(), 'E_OUTPUT_EXISTS', 'Do not replace a fidelity binding')
    increment = read_json(increment_lock)
    files = {str(p.resolve()):sha256(p) for p in [Path(__file__), increment_lock,
        ROOT/'evaluation/scmap_compare.py', ROOT/'evaluation/singler_compare.py', ROOT/'evaluation/experiment_judge.py']}
    def pin(path):
        path=Path(path); files[str(path)] = sha256(path); return read_json(path)
    added = pin(STUDY/'arena-added-selection-01/lock.json')
    added_refs = pin(STUDY/'arena-added-references-01/report.json')
    require(added_refs['status']=='passed', 'E_REFERENCE', 'Added-data references were not accepted')
    protocol = pin(STUDY/'arena-added-selection-01/protocol.json')
    verify_files(protocol['reference_files'])
    for path, expected in protocol['reference_files'].items():
        if Path(path).name in ('scmap_compare.py','singler_compare.py'):
            require(sha256(ROOT/'evaluation'/Path(path).name)==expected, 'E_FROZEN', 'Annotation comparator changed')
    bindings = []
    for family in increment['families']:
        group = 'bulk' if family['id']=='limma_voom' else 'annotation'
        selection = pin(STUDY/f'{group}-selection-02/lock.json')
        original_refs = pin(STUDY/('bulk-references-01' if group=='bulk' else 'annotation-references-02')/'report.json')
        require(original_refs['status']=='passed', 'E_REFERENCE', 'Initial references were not accepted')
        replay_protocol = pin(STUDY/f'{group}-sif-selection-01/protocol.json')
        verify_files(replay_protocol['reference_files_for_replay'])
        files.update(replay_protocol['reference_files_for_replay'])
        for index, request in enumerate(family['requests']):
            current = pin(request['path'])
            candidates = [d for d in (selection['datasets'] if index<2 else added['datasets'])
                          if path_independent_request(read_json(d['request'])) == path_independent_request(current)]
            require(len(candidates)==1, 'E_REQUEST', 'No unique exact scientific request binding')
            dataset = candidates[0]; old = pin(dataset['request'])
            for req, base in [(current, Path(request['path']).parent),(old,Path(dataset['request']).parent)]:
                for desc in req['inputs'].values():
                    path=(base/desc['path']).resolve(); require(sha256(path)==desc['sha256'], 'E_CHECKSUM', 'Reference input changed')
                    files[str(path)]=desc['sha256']
            for method in family['baselines']:
                refs = original_refs if index<2 else added_refs
                matched = [r for r in refs['runs'] if r['dataset']==dataset['id'] and r['method']==method['id']]
                require(len(matched)==1 and matched[0]['status']=='passed', 'E_REFERENCE', 'No unique accepted native output')
                native = matched[0]; folder=Path(native['output'])
                if index==2:
                    comparison = next(c['comparison'] for c in refs['comparisons'] if c['dataset']==dataset['id'] and c['method']==method['id'] and c['status']=='passed')
                    hashes = comparison.get('reference_sha256') or native['reference_sha256']
                    if isinstance(hashes,dict): files.update({str(folder/name):digest for name,digest in hashes.items()})
                    else: files[native['reference_file']]=hashes
                bindings.append(dict(family=family['id'], method=method['id'], dataset=dataset['id'],
                    request_sha256=request['sha256'], reference=str(folder), original_request=dataset['request'],
                    request_equality='All fields identical except input transport filenames; bytes independently verified',
                    comparison=('scmap' if method['id']=='scmap-reference' else 'singler' if method['id']=='singler-reference'
                                else 'pydeseq2' if method['id']=='pydeseq2-rna-design' else 'edger')))
    verify_files(files)
    require(len(bindings)==12, 'E_PROTOCOL', 'Expected twelve existing method/input native fits')
    write_json(output,dict(status='bound_not_compared', increment_lock_sha256=sha256(increment_lock), files=files,
        bindings=bindings, planned_runtime_comparisons=24, new_independent_fits=0, reused_independent_fits=12,
        primary_results_changed=False, heldout=False, tolerance_policy='Existing comparators unchanged; annotation 1e-10/1e-12, bulk 1e-6/1e-8'))
    print(output)


def execute(binding_path, analysis_path, added_reuse, output):
    binding_path, analysis_path, added_reuse, output = map(Path,(binding_path,analysis_path,added_reuse,output))
    require(not output.exists(), 'E_OUTPUT_EXISTS', 'Do not overwrite an external comparison')
    binding, analysis, prior = map(read_json,(binding_path,analysis_path,added_reuse))
    require(analysis['status']!='running', 'E_UPSTREAM', 'Wait for terminal scientific runs')
    require(binding['increment_lock_sha256']==analysis['lock_sha256']==prior['increment_lock_sha256'], 'E_FROZEN', 'Selection differs')
    verify_files(binding['files'])
    candidates=[dict(row,request_sha256=row['request']['sha256']) for row in analysis['runs'] if row['kind']=='baseline_common_request']+prior['rows']
    report=dict(status='running', rows=[],new_independent_fits=0,reused_independent_fits=12,
        binding_sha256=sha256(binding_path),analysis_sha256=sha256(analysis_path),added_reuse_sha256=sha256(added_reuse))
    write_json(output,report)
    for item in binding['bindings']:
        for runtime in ('docker','singularity'):
            row=dict(item,runtime=runtime,status='not_run'); report['rows'].append(row)
            try:
                found=[r for r in candidates if r['method']==item['method'] and r['request_sha256']==item['request_sha256']
                       and r['runtime'].replace('singularity-helper','singularity')==runtime]
                require(len(found)==1 and found[0]['status'] in ('passed','passed_read_only_reuse'), 'E_UPSTREAM', 'Runtime output unavailable')
                actual=Path(found[0]['output']); result=read_json(actual/'result.json')
                expected_result = found[0].get('result_sha256') or found[0].get('files',{}).get(str(actual/'result.json'))
                require(expected_result and sha256(actual/'result.json')==expected_result and result['status']=='passed',
                        'E_CHECKSUM', 'Runtime result no longer matches its accepted receipt')
                for desc in result['outputs'].values():
                    path=(actual/desc['path']).resolve()
                    require(path.is_relative_to(actual.resolve()) and sha256(path)==desc['sha256'], 'E_CHECKSUM', 'Core output changed')
                if item['comparison'] in ('scmap','singler'):
                    compared=(scmap_compare if item['comparison']=='scmap' else singler_compare)(actual,item['reference'])
                else:
                    columns=dict(effect='log2FoldChange',statistic='stat',pvalue='pvalue',padj='padj') if item['comparison']=='pydeseq2' else dict(effect='logFC',statistic='F',pvalue='PValue',padj='FDR')
                    compared=native_bulk(actual,item['reference'],columns)
                row.update(status='passed',comparison_result=compared,output=str(actual),result_sha256=sha256(actual/'result.json'))
            except Exception as exc: row.update(status='failed',code=getattr(exc,'code','E_FIDELITY'),error=str(exc))
            write_json(output,report)
    verify_files(binding['files'])
    report['status']='passed' if len(report['rows'])==24 and all(r['status']=='passed' for r in report['rows']) else 'incomplete'
    write_json(output,report);print(report['status'])


if __name__=='__main__':
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='action',required=True)
    freeze_parser=sub.add_parser('freeze');freeze_parser.add_argument('--increment-lock',required=True);freeze_parser.add_argument('--output',required=True)
    run_parser=sub.add_parser('run')
    for key in ('binding','analysis','added-reuse','output'):run_parser.add_argument('--'+key,required=True)
    args=parser.parse_args()
    if args.action=='freeze':freeze(args.increment_lock,args.output)
    else:execute(args.binding,args.analysis,args.added_reuse,args.output)
