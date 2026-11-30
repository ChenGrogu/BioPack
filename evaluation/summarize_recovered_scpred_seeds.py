"""Descriptive seed checks from actual outputs; no fitting and no pooled inference."""
import argparse
import itertools
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from evaluation.recovered_arena_baseline_fidelity import path_independent_request
from evaluation.summarize_training_recovery_20261127 import seed_checks


def pairwise_observation(a, b):
    """Retain missing probabilities; compare scores only where both exist."""
    import numpy as np
    import pandas as pd
    require(a.object_id.tolist()==b.object_id.tolist(), 'E_ID', 'Seed comparison identity/order differs')
    equal_label = a.label.eq(b.label) & a.assignment_status.eq(b.assignment_status)
    numeric = []
    for table in (a, b):
        present = table.score.ne('')
        values = pd.to_numeric(table.score.replace('', np.nan), errors='coerce')
        require(values.notna().equals(present) and np.isfinite(values.dropna()).all(),
                'E_SCORE', 'Invalid seed probability text')
        numeric.append(values)
    joint = numeric[0].notna() & numeric[1].notna()
    require(a.loc[joint, 'score_kind'].equals(b.loc[joint, 'score_kind']),
            'E_SCORE', 'Seed score meanings differ')
    return dict(query_count=len(a), identical_label_and_assignment_count=int(equal_label.sum()),
        identical_label_and_assignment_fraction=float(equal_label.mean()),
        jointly_available_score_count=int(joint.sum()),
        left_missing_score_count=int(numeric[0].isna().sum()),
        right_missing_score_count=int(numeric[1].isna().sum()),
        maximum_absolute_native_score_difference=float((numeric[0][joint]-numeric[1][joint]).abs().max()) if joint.any() else None)


def main(output, study=None):
    import pandas as pd
    base=ROOT/'artifacts/training-recovery-20261127'
    study=Path(study).resolve() if study else base/'recovered-scpred-seeds-01'
    verified=seed_checks(study)
    require(verified['status']=='passed_development_seed_checks' and verified['passed_comparisons']==6,
            'E_UPSTREAM','All six selected comparisons must finish successfully before a complete seed summary')
    report_path=study/'report.json';report=read_json(report_path);lock=read_json(report['lock'])
    arena_path=base/'recovered-arena-summary-01/acceptance.json';arena=read_json(arena_path)
    originals=[r for r in arena['rows'] if r['method']==lock['tool']['tool_id'] and r['runtime']=='docker']
    require(len(originals)==3 and all(r['status']==r['independent_fidelity']=='passed' for r in originals),
            'E_UPSTREAM','Three accepted original-seed outputs required')
    out=Path(output).resolve();out.mkdir(parents=True,exist_ok=False)
    files={str(p):sha256(p) for p in (Path(__file__),report_path,Path(report['lock']),arena_path)}
    if verified.get('recovery'):
        protocol_path=study/'protocol.json'
        files[str(protocol_path)]=sha256(protocol_path)
        files.update(read_json(protocol_path)['files'])
    tables={};rows=[];pairs=[]

    def record(dataset,seed,directory,metrics,origin):
        directory=Path(directory);result_path=directory/'result.json';result=read_json(result_path)
        require(result['status']=='passed','E_EVIDENCE','Seed result must be passed')
        desc=result['outputs']['core'];core=(directory/desc['path']).resolve()
        require(core.is_relative_to(directory.resolve()) and sha256(core)==desc['sha256'],'E_CHECKSUM','Seed result content changed')
        for p in (result_path,core):files[str(p)]=sha256(p)
        table=pd.read_csv(core,sep='\t',dtype=str,keep_default_na=False)
        tables[dataset,seed]=table
        row=dict(dataset=dataset,seed=seed,origin=origin,core_sha256=desc['sha256'])
        row.update({k:metrics[k] for k in ('query_count','labeled_query_count','unlabeled_query_count',
            'assigned_count','assignment_coverage','accuracy_all_labeled','macro_f1','balanced_accuracy')})
        rows.append(row)

    datasets=list(dict.fromkeys(r['dataset'] for r in lock['requests']))
    for dataset in datasets:
        selected=next(r for r in lock['requests'] if r['dataset']==dataset)
        source=read_json(selected['source_request'])
        matches=[r for r in originals if path_independent_request(read_json(r['request']))==path_independent_request(source)]
        require(len(matches)==1 and source['execution']['seed']==17,'E_REQUEST','Unique seed-17 input binding required')
        original=matches[0]
        require(sha256(Path(original['result_path'])/'result.json')==original['result_sha256'],'E_CHECKSUM','Reused original result changed')
        record(dataset,17,original['result_path'],original['metrics'],'reused_seed_17')
        for seed in (29,43):
            match=next(r for r in report['runs'] if r['dataset']==dataset and r['seed']==seed)
            record(dataset,seed,match['generated_output'],match['metrics'],'new_seed_analysis')
        for left,right in itertools.combinations((17,29,43),2):
            a,b=tables[dataset,left],tables[dataset,right]
            pairs.append(dict(dataset=dataset,left_seed=left,right_seed=right,**pairwise_observation(a,b)))
    pd.DataFrame(rows).to_csv(out/'seed-metrics.tsv',sep='\t',index=False)
    pd.DataFrame(pairs).to_csv(out/'pairwise-seed-agreement.tsv',sep='\t',index=False)
    write_json(out/'report.json',dict(status='completed_descriptive_seed_summary',source_files=files,
        new_fits_in_summary=0,new_adapter_analyses_represented=6,new_independent_reference_fits_represented=6,
        reused_adapter_results=3,reused_seed=17,added_seeds=[29,43],datasets=datasets,
        execution_recovery=verified.get('recovery'),
        rows=rows,pairwise=pairs,
        limits=['Developer recovery experiment, not primary automatic-onboarding success.',
            'Seeds are technical repeats, not additional independent cohorts.',
            'Accuracy uses queries with published labels; assignment coverage uses all queries.',
            'Unassigned labeled queries remain incorrect; unlabeled queries remain separately counted.',
            'Scores retain native scPred probability semantics; no calibration claim.',
            'Missing scores are not imputed. Score differences use jointly available values and report their denominator.',
            'Descriptive observations only; no pooled hypothesis test or biological superiority claim.'],
        outputs={p.name:sha256(p) for p in out.iterdir() if p.is_file()}))
    print(out,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);parser.add_argument('--study')
    args=parser.parse_args();main(args.output,args.study)
