"""Apply explicit negative mutations to the real donor-separated inputs.

This checks data/identity safeguards, not method analysis or biological accuracy.
"""
import argparse
import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
from biopack.common import read_json,write_json,sha256,require,BioPackError
from biopack.validation import validate_inputs
from biopack.annotation_evaluation import check_split


def run(inputs,output):
    inputs=Path(inputs).resolve();output=Path(output).resolve()
    require(not output.exists(),'E_OUTPUT_EXISTS','Keep previous data checks')
    cases=[]
    for dataset in read_json(inputs/'datasets.json'):
        path=Path(dataset['request']);req=read_json(path)
        _,data=validate_inputs(req,path.parent)
        original_q=data['query'][0];original_r=data['reference'][0]
        original_t=pd.read_csv(inputs/'evaluator'/(dataset['id']+'.tsv'),sep='\t',dtype=str,keep_default_na=False)
        check_split(original_q,original_r,original_t)
        cases.append({'dataset':dataset['id'],'case':'valid','status':'passed','request_sha256':sha256(path)})
        for case,expected in [('query_label','E_EVAL_LEAK'),('hidden_uns','E_EVAL_LEAK'),('same_donor','E_EVAL_SPLIT'),('source_id','E_EVAL_SPLIT'),('duplicate_id','E_ID'),('truth_order','E_EVAL_TRUTH'),('truth_donor','E_EVAL_TRUTH'),('feature_order','E_FEATURES')]:
            q=original_q.copy();r=original_r.copy();t=original_t.copy()
            if case=='query_label':q.obs['label']=t.label.to_numpy()
            if case=='hidden_uns':q.uns['biopack']['labels']=t.label.to_numpy()
            if case=='same_donor':q.obs['donor_id']=str(r.obs.donor_id.iloc[0])
            if case=='source_id':q.obs.iloc[0,q.obs.columns.get_loc('source_cell_id')]='wrong-source-cell'
            if case=='duplicate_id':q.obs_names=[q.obs_names[0]]*len(q)
            if case=='truth_order':t=t.iloc[::-1]
            if case=='truth_donor':t.loc[0,'donor_id']='unknown-donor'
            if case=='feature_order':q=q[:,::-1].copy()
            row={'dataset':dataset['id'],'case':case,'expected_error':expected,'status':'failed'}
            try:check_split(q,r,t)
            except BioPackError as exc:
                row.update(actual_error=exc.code,message=str(exc),status='passed' if exc.code==expected else 'failed')
            cases.append(row)
        for case,updates in [('atac_disguised_as_rna',{'modality':'atac'}),('raw_count_claim',{'scale':'raw_counts','unit':'counts'}),('gene_activity_claim',{'semantic_type':'gene_activity_matrix'})]:
            bad=copy.deepcopy(req);bad['inputs']['query'].update(updates)
            row={'dataset':dataset['id'],'case':case,'expected':'reject','status':'failed'}
            try:validate_inputs(bad,path.parent)
            except BioPackError as exc:row.update(status='passed',actual_error=exc.code,message=str(exc))
            cases.append(row)
    result={'status':'passed' if all(x['status']=='passed' for x in cases) else 'failed','valid':2,'invalid':len(cases)-2,'cases':cases,'scope':'Real-input mutation checks; no scientific method executed; original files unchanged'}
    write_json(output,result)
    return {k:v for k,v in result.items() if k!='cases'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--inputs',required=True);p.add_argument('--output',required=True);a=p.parse_args();print(run(a.inputs,a.output))
