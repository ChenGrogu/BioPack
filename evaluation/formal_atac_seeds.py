"""Prospective seed29/43 runs on complete inputs, same fixed ATAC methods."""
import argparse
import copy
from pathlib import Path
import os
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.study import freeze,execute,verify_files
from evaluation.embedding_seed_stability import compare

STUDY=Path('D:/BioPack/formal-study-20261125');SELECT=STUDY/'atac-seed-selection-01'


def prepare():
    SELECT.mkdir(exist_ok=False);old=read_json(STUDY/'atac-binary-selection-01/manifest.json')
    added=read_json(STUDY/'arena-added-selection-01/manifest.json')
    base=old['datasets']+[d for d in added['datasets'] if d['contract_id']=='dimensionality_reduction/atac_binary_embedding@1.0.0']
    datasets=[];source=[]
    for ds in base:
        original=Path(ds['request']);req=read_json(original)
        source.append(dict(dataset=ds['id'],request=str(original),sha256=sha256(original)))
        for seed in (29,43):
            path=original.parent/('atac_seed_sensitivity_'+str(seed)+'.json')
            new=copy.deepcopy(req);new['execution']['seed']=seed
            check=copy.deepcopy(new);check['execution']['seed']=req['execution']['seed'];require(check==req,'E_PROTOCOL','Only seed may change')
            if path.exists():require(read_json(path)==new,'E_FROZEN','Existing prospective seed request differs')
            else:write_json(path,new)
            row=copy.deepcopy(ds);row.update(id=ds['id']+'_seed'+str(seed),request=str(path))
            datasets.append(row)
    policy=dict(selection_fixed_before_run=True,metrics_fixed_before_run=True,data_kind='published_real_data',
        limits=read_json(old['protocol'])['limits'],
        limitations=['Descriptive stochastic sensitivity only; no independent cell-type truth or biological accuracy claim.',
                     'Complete source-filtered captures with predeclared common-region preprocessing; no new random data subset.',
                     'Seed17 baselines reuse previous actual results; technical reruns are not independent biological replicates.'],
        seeds=[17,29,43],new_seeds=[29,43],whole_datasets=True,source_requests=source,
        comparator=str(ROOT/'evaluation/embedding_seed_stability.py'),comparator_sha256=sha256(ROOT/'evaluation/embedding_seed_stability.py'),
        inference='Within-method normalized Gram distance, no biological accuracy/ARI or across-task rank.',
        deterministic_workflows_not_repeated=['scmap native cluster projection','SingleR without reference aggregation, serial exact marker calculation','PyDESeq2 and edgeR fixed-design fitting'],
        native_methods='Signac1.14.0 TFIDF/irlba and SnapATAC2.8.0 full spectral, identical implementation and preprocessing across seeds; no forced requirement that output differ by seed.',
        note='Heldout scPred/pycisTopic seed runs depend on actual successful automatic delivery and are not counted here. Existing seed17 results reused only as comparison baselines, not new analyses.')
    write_json(SELECT/'protocol.json',policy)
    plan=copy.deepcopy(old);plan.update(study_id='atac_full_seed_sensitivity_01',protocol=str(SELECT/'protocol.json'),datasets=datasets,
        runtimes=[dict(id='docker',backend='docker',helper_image=None)])
    write_json(SELECT/'manifest.json',plan);print(freeze(SELECT/'manifest.json',SELECT/'lock.json'),flush=True)


def summarize():
    policy=read_json(SELECT/'protocol.json');require(sha256(policy['comparator'])==policy['comparator_sha256'],'E_FROZEN','Metric changed')
    report=read_json(STUDY/'atac-seed-analysis-01/report.json');require(report['status']!='running','E_UPSTREAM','Wait for all seeds')
    bases=read_json(STUDY/'atac-binary-analysis-01/report.json')['runs']+read_json(STUDY/'arena-added-analysis-01/report.json')['runs']
    rows=[]
    for ds in policy['source_requests']:
        for method in read_json(SELECT/'manifest.json')['methods']:
            name=method['id'];row=dict(dataset=ds['dataset'],method=name,status='not_run')
            try:
                original=next(r for r in bases if r['dataset']==ds['dataset'] and r['method']==name and r['runtime']=='docker')
                selected=[original]+[next(r for r in report['runs'] if r['dataset']==ds['dataset']+'_seed'+str(seed) and r['method']==name) for seed in (29,43)]
                require(all(r['status']=='passed' for r in selected),'E_EXECUTION','Missing successful seed run')
                row.update(status='passed',comparisons=compare([dict(seed=seed,output=r['output']) for seed,r in zip((17,29,43),selected)]))
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_STABILITY'),error=str(exc))
            rows.append(row)
    dest=STUDY/'atac-seed-analysis-01/stability.json';require(not dest.exists(),'E_OUTPUT_EXISTS','Keep previous stability report')
    write_json(dest,dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,
        biological_accuracy=None,new_independent_studies=0,new_analysis_runs=len(report['runs'])))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run','summarize']);p.add_argument('--selection-attempt',type=int,default=1);a=p.parse_args()
    SELECT=STUDY/f'atac-seed-selection-{a.selection_attempt:02d}'
    if a.stage=='prepare':prepare()
    elif a.stage=='run':
        os.environ['BIOPACK_JOB_ROOT']=str(STUDY/'runtime-jobs');execute(SELECT/'lock.json',STUDY/'atac-seed-analysis-01')
    else:summarize()
