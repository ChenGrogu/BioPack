"""Additional audit of the predeclared mapping; frozen scientific verdicts unchanged."""
from pathlib import Path
import json,hashlib
from decimal import Decimal
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]


def digest(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def check(output):
    raw=pd.read_csv(output/'native_statistics.tsv',sep='\t',dtype=str).set_index('feature_id')
    core=pd.read_csv(output/'differential.tsv',sep='\t',dtype=str).set_index('feature_id').loc[raw.index]
    receipt=json.loads((output/'numerical_receipt.json').read_text(),parse_float=Decimal)
    mapping=pd.read_csv(output/'numerical_mapping.tsv',sep='\t',dtype=str).set_index('feature_id')
    assert receipt['boundary']==Decimal('1e-8')
    lr=raw.LR.map(Decimal);negative=lr<0
    assert all(v.is_finite() and v>=Decimal('-1e-8') for v in lr)
    assert all(Decimal(c)==max(Decimal(0),r) for c,r in zip(core.likelihood_ratio,lr))
    for native,public in [('logFC','log2_fold_change'),('logCPM','log_cpm'),('PValue','p_value'),('FDR','p_adjusted')]:
        assert all(Decimal(r)==Decimal(c) for r,c in zip(raw[native],core[public]))
    affected=receipt['affected']
    assert {r['feature_id'] for r in affected}==set(raw.index[negative])==set(mapping.index)
    for r in affected:
        key=r['feature_id'];raw_lr=lr.loc[key]
        # The supplied R writer serializes raw TSV values at17significant digits,
        # while jsonlite(digits=NA) writes this receipt at15. The TSV is the exact
        # mapping record; decimal normalization here never changes an output.
        assert Decimal(mapping.loc[key,'raw_LR'])==raw_lr
        assert Decimal(mapping.loc[key,'emitted_LR'])==0 and Decimal(mapping.loc[key,'boundary'])==Decimal('1e-8')
        assert r['raw_LR']==Decimal(format(float(raw_lr),'.15g')) and r['emitted_LR']==0 and r['boundary']==Decimal('1e-8')
    return dict(status='passed',raw_statistics_sha256=digest(output/'native_statistics.tsv'),receipt_sha256=digest(output/'numerical_receipt.json'),affected_features=list(raw.index[negative]),negative_count=int(negative.sum()),raw_minimum=float(min(lr)),core_equals_declared_mapping=True,other_statistics_unchanged=True)


def main():
    source=Path('D:/BioPack/gpb-capability-study-20261130/recent-paper-attempt-05')
    result=json.loads((source/'report.json').read_text());assert result['status']=='passed_selected_paper_route'
    state=json.loads((source/'package/state.json').read_text());cap=next(iter(state['capabilities'].values()));attempt=next(r for r in reversed(cap['attempts']) if r['status']=='passed')
    outputs=[source/'package'/t['output'] for t in attempt['tests']]+[source/f'singularity-{i}' for i in range(2)]
    out=ROOT/'artifacts/gpb-capability-execution-20261130/recent-numerical-serialization-02';out.mkdir(exist_ok=False)
    records=[]
    for p in outputs:
        try:record=check(p)
        except Exception as exc:record=dict(status='failed',error=str(exc))
        records.append(dict(output=str(p),**record))
    report=dict(status='passed' if all(r['status']=='passed' for r in records) else 'failed',parent_report_sha256=digest(source/'report.json'),scope='Additional post-execution audit of the numerical mapping declared before attempt05; does not change frozen original comparisons',new_scientific_fits=0,prior_audit='recent-numerical-serialization-01 failed by requiring bit equality between17digit TSV and15digit JSON receipt; preserved',change='Verify exact decimal equality of raw/core/mapping TSV statistics and the JSON receipt at its observed declared serialization precision; no scientific tolerance/reference/adapter/output changed',checks=records)
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8');print(report['status'])


if __name__=='__main__':main()
