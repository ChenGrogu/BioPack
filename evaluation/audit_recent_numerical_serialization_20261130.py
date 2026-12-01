"""Additional audit of the predeclared mapping; frozen scientific verdicts unchanged."""
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]


def digest(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def check(output):
    raw=pd.read_csv(output/'native_statistics.tsv',sep='\t').set_index('feature_id')
    core=pd.read_csv(output/'differential.tsv',sep='\t').set_index('feature_id').loc[raw.index]
    receipt=json.loads((output/'numerical_receipt.json').read_text())
    assert receipt['boundary']==1e-8
    negative=raw.LR<0;assert (raw.LR>=-1e-8).all() and np.isfinite(raw.LR).all()
    np.testing.assert_array_equal(core.likelihood_ratio.to_numpy(),raw.LR.clip(lower=0).to_numpy())
    for native,public in [('logFC','log2_fold_change'),('logCPM','log_cpm'),('PValue','p_value'),('FDR','p_adjusted')]:
        np.testing.assert_array_equal(raw[native].to_numpy(),core[public].to_numpy())
    affected=receipt['affected']
    assert {r['feature_id'] for r in affected}==set(raw.index[negative])
    for r in affected:
        assert r['raw_LR']==raw.loc[r['feature_id'],'LR'] and r['emitted_LR']==0 and r['boundary']==1e-8
    return dict(status='passed',raw_statistics_sha256=digest(output/'native_statistics.tsv'),receipt_sha256=digest(output/'numerical_receipt.json'),affected_features=list(raw.index[negative]),negative_count=int(negative.sum()),raw_minimum=float(raw.LR.min()),core_equals_declared_mapping=True,other_statistics_unchanged=True)


def main():
    source=Path('D:/BioPack/gpb-capability-study-20261130/recent-paper-attempt-05')
    result=json.loads((source/'report.json').read_text());assert result['status']=='passed_selected_paper_route'
    state=json.loads((source/'package/state.json').read_text());cap=next(iter(state['capabilities'].values()));attempt=next(r for r in reversed(cap['attempts']) if r['status']=='passed')
    outputs=[source/'package'/t['output'] for t in attempt['tests']]+[source/f'singularity-{i}' for i in range(2)]
    out=ROOT/'artifacts/gpb-capability-execution-20261130/recent-numerical-serialization-01';out.mkdir(exist_ok=False)
    records=[]
    for p in outputs:
        try:record=check(p)
        except Exception as exc:record=dict(status='failed',error=str(exc))
        records.append(dict(output=str(p),**record))
    report=dict(status='passed' if all(r['status']=='passed' for r in records) else 'failed',parent_report_sha256=digest(source/'report.json'),scope='Additional post-execution audit of the numerical mapping declared before attempt05; does not change frozen original comparisons',new_scientific_fits=0,checks=records)
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8');print(report['status'])


if __name__=='__main__':main()
