import anndata as ad
import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from biopack.common import BioPackError,sha256
from biopack.validation import validate_inputs,validate_output


@pytest.fixture
def case(tmp_path):
    inputs={}
    for role,ids in [('query',['q1','q2']),('reference',['r1','r2'])]:
        obs=pd.DataFrame({'sample_id':['s1','s2']},index=ids)
        if role=='reference':obs['label']=['A','B']
        a=ad.AnnData(sparse.csr_matrix([[0.,1.],[2.,0.]]),obs=obs,var=pd.DataFrame(index=['g1','g2']))
        a.uns['biopack']=dict(modality='rna',scale='log1p_normalized',unit='log_expression',observation_unit='cell',species='human',feature_namespace='gene_symbol',feature_version='v1',normalization='library_10000_log1p')
        path=tmp_path/(role+'.h5ad');a.write_h5ad(path)
        inputs[role]=dict(a.uns['biopack'],path=path.name,sha256=sha256(path),format='h5ad',semantic_type='rna_log_matrix',axis='observations_by_features',layer='X')
    req=dict(protocol_version='1.0.0',contract_id='cell_annotation/reference_transfer@2.0.0',inputs=inputs,parameters={},execution=dict(seed=17,cpus=1,memory_mb=1024,timeout_seconds=60,network=False))
    _,data=validate_inputs(req,tmp_path)
    table=pd.DataFrame({'object_id':['q1','q2'],'label':['A',''],'assignment_status':['assigned','unassigned'],'score':['0.9','0.4'],'score_kind':['native_similarity']*2})
    return tmp_path,req,data,table


def output(root,table):
    p=root/'annotations.tsv';table.to_csv(p,sep='\t',index=False)
    return dict(path=p.name,sha256=sha256(p),format='tsv',semantic_type='annotations')


def test_native_abstention_is_valid_only_in_new_version(case):
    root,req,data,table=case;core=output(root,table)
    assert validate_output(req,data,core,root)
    req['contract_id']='cell_annotation/reference_transfer@1.0.0'
    with pytest.raises(BioPackError,match='Invented annotation label'):validate_output(req,data,core,root)


def test_absent_score_has_explicit_meaning(case):
    root,req,data,table=case;table.loc[1,['score','score_kind']]=['','not_available']
    assert validate_output(req,data,output(root,table),root)


@pytest.mark.parametrize('mutation',['invented','empty_assigned','nonempty_unassigned','duplicate','reordered','missing_row','nan','inf','numeric_unavailable','empty_kind','unavailable_without_kind'])
def test_rejects_corrupt_annotations(case,mutation):
    root,req,data,t=case
    if mutation=='invented':t.loc[0,'label']='invented'
    if mutation=='empty_assigned':t.loc[0,'label']=''
    if mutation=='nonempty_unassigned':t.loc[1,'label']='B'
    if mutation=='duplicate':t.loc[1,'object_id']='q1'
    if mutation=='reordered':t=t.iloc[::-1]
    if mutation=='missing_row':t=t.iloc[:1]
    if mutation=='nan':t.loc[0,'score']='NaN'
    if mutation=='inf':t.loc[0,'score']='inf'
    if mutation=='numeric_unavailable':t.loc[0,'score_kind']='not_available'
    if mutation=='empty_kind':t.loc[0,'score_kind']=''
    if mutation=='unavailable_without_kind':t.loc[0,'score']=''
    with pytest.raises(BioPackError):validate_output(req,data,output(root,t),root)
