import copy
import numpy as np
import pandas as pd
import anndata as ad
import pytest
from biopack.annotation_evaluation import check_split,score,SEMANTIC_FIELDS,annotation_agreement
from biopack.common import BioPackError,write_json,sha256


def split():
    def data(prefix,donor):
        ids=[prefix+'1',prefix+'2']
        a=ad.AnnData(np.ones((2,2)),obs=pd.DataFrame({'sample_id':[donor]*2,'donor_id':[donor]*2,'source_cell_id':ids},index=ids),var=pd.DataFrame({'gene_symbol':['A','B']},index=['a','b']))
        a.uns['biopack']={key:'fixture' for key in SEMANTIC_FIELDS}
        return a
    q=data('q','D2');r=data('r','D1');r.obs['label']=['A','B']
    truth=pd.DataFrame({'object_id':q.obs_names,'donor_id':['D2']*2,'label':['A','B'],'label_status':['available']*2})
    return q,r,truth


def test_valid_split_and_scoring_with_abstention():
    q,r,t=split();assert check_split(q,r,t)
    # Hand-computed: one correct, one abstention. Missing source annotation is
    # excluded from agreement but remains in assignment-coverage denominator.
    t=pd.concat([t,pd.DataFrame([{'object_id':'q3','donor_id':'D2','label':'','label_status':'unavailable'}])],ignore_index=True)
    pred=pd.DataFrame({'object_id':['q1','q2','q3'],'label':['A','','B'],'assignment_status':['assigned','unassigned','assigned'],'score':['']*3,'score_kind':['not_available']*3})
    pred.index=[9,10,11]  # Index labels must not change positional ID-aligned metrics.
    metrics=score(pred,t,{'A','B'})
    assert metrics['accuracy_all_labeled']==metrics['balanced_accuracy']==metrics['macro_f1']==.5
    assert metrics['assignment_coverage']==pytest.approx(2/3)
    assert metrics['accuracy_on_assigned_labeled']==1
    assert metrics['labeled_query_count']==2 and metrics['unlabeled_query_count']==1


@pytest.mark.parametrize('case,code',[
    ('obs_label','E_EVAL_LEAK'),('hidden_uns','E_EVAL_LEAK'),('raw','E_EVAL_LEAK'),
    ('varm','E_EVAL_LEAK'),('same_donor','E_EVAL_SPLIT'),('same_cell','E_EVAL_SPLIT'),
    ('source_id','E_EVAL_SPLIT'),('empty_donor','E_EVAL_SPLIT'),('duplicate','E_ID'),
    ('truth_order','E_EVAL_TRUTH'),('truth_donor','E_EVAL_TRUTH'),('null_label','E_EVAL_TRUTH'),
    ('feature_order','E_FEATURES')])
def test_rejects_leakage_and_identity_conflicts(case,code):
    q,r,t=split()
    if case=='obs_label':q.obs['label']=t.label.to_numpy()
    if case=='hidden_uns':q.uns['biopack']['labels']=['A','B']
    if case=='raw':q.raw=q.copy()
    if case=='varm':q.varm['hidden']=np.ones((2,2))
    if case=='same_donor':q.obs['donor_id']='D1'
    if case=='same_cell':q.obs_names=r.obs_names
    if case=='source_id':q.obs.iloc[0,q.obs.columns.get_loc('source_cell_id')]='r1'
    if case=='empty_donor':q.obs['donor_id']=''
    if case=='duplicate':q.obs_names=['q1','q1']
    if case=='truth_order':t=t.iloc[::-1]
    if case=='truth_donor':t['donor_id']='D3'
    if case=='null_label':t.loc[0,'label']=np.nan
    if case=='feature_order':q=q[:,::-1].copy()
    with pytest.raises(BioPackError) as exc:check_split(q,r,t)
    assert exc.value.code==code


@pytest.mark.parametrize('case',['order','duplicate','invented','unassigned_label','nonfinite','textscore','unavailable_score','missing_kind'])
def test_invalid_prediction_rejected(case):
    _,_,t=split()
    p=pd.DataFrame({'object_id':['q1','q2'],'label':['A','B'],'assignment_status':['assigned']*2,'score':['']*2,'score_kind':['not_available']*2})
    if case=='order':p=p.iloc[::-1]
    if case=='duplicate':p['object_id']='q1'
    if case=='invented':p.loc[0,'label']='Z'
    if case=='unassigned_label':p.loc[0,'assignment_status']='unassigned'
    if case in ('nonfinite','textscore','unavailable_score'):p.loc[0,'score']={'nonfinite':'inf','textscore':'invalid','unavailable_score':'0.8'}[case]
    if case=='missing_kind':p.loc[0,'score_kind']=np.nan
    with pytest.raises(BioPackError):score(p,t,{'A','B'})


def test_metric_requires_exact_frozen_query_and_truth(tmp_path):
    q,r,t=split();truth=tmp_path/'truth.tsv';t.to_csv(truth,sep='\t',index=False)
    index=tmp_path/'index.json';write_json(index,{'q-hash':{'asset':'truth'}})
    assets={'index':{'path':str(index),'sha256':sha256(index)},'truth':{'path':str(truth),'sha256':sha256(truth)}}
    pred=pd.DataFrame({'object_id':['q1','q2'],'label':['A','B'],'assignment_status':['assigned']*2,'score':['']*2,'score_kind':['not_available']*2})
    pred.to_csv(tmp_path/'pred.tsv',sep='\t',index=False)
    result={'outputs':{'core':{'path':'pred.tsv','sha256':sha256(tmp_path/'pred.tsv'),'semantic_type':'annotations'}}}
    request={'inputs':{'query':{'sha256':'q-hash'}}};data={'query':(q,None),'reference':(r,None)}
    assert annotation_agreement(request,data,result,tmp_path,{'truth_asset':'index'},assets=assets)['accuracy_all_labeled']==1
    request['inputs']['query']['sha256']='another-query'
    with pytest.raises(BioPackError,match='exact query'):annotation_agreement(request,data,result,tmp_path,{'truth_asset':'index'},assets=assets)
    request['inputs']['query']['sha256']='q-hash';truth.write_text('changed',encoding='utf-8')
    with pytest.raises(BioPackError,match='changed'):annotation_agreement(request,data,result,tmp_path,{'truth_asset':'index'},assets=assets)
