import copy
import anndata as ad
import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from biopack.common import BioPackError,sha256
from biopack.validation import validate_inputs,validate_output


@pytest.fixture
def case(tmp_path):
    obs=pd.DataFrame({'sample_id':['s'+str(i) for i in range(8)],'donor_id':['d'+str(i) for i in range(8)],
        'source_subject_id':['source'+str(i) for i in range(8)],'condition':['A','B','A','B','A','B','A','B'],
        'batch':['one']*4+['two']*4}).set_index('sample_id',drop=False)
    a=ad.AnnData(X=None,obs=obs,var=pd.DataFrame(index=['g1','g2','g3']))
    a.layers['counts']=sparse.csr_matrix(np.arange(24).reshape(8,3)+1)
    a.uns['biopack']=dict(modality='rna',scale='raw_counts',unit='read',observation_unit='biological_sample',species='mouse',feature_namespace='Ensembl',feature_version='v1',normalization='none')
    path=tmp_path/'counts.h5ad';a.write_h5ad(path)
    d=dict(a.uns['biopack'],path='counts.h5ad',sha256=sha256(path),format='h5ad',semantic_type='bulk_rna_observed_counts',axis='observations_by_features',layer='counts')
    req={'protocol_version':'1.0.0','contract_id':'differential_expression/bulk_design_counts@1.0.0','inputs':{'matrix':d},'parameters':{'contrast':{'column':'condition','numerator':'B','denominator':'A'},'alpha':0.05,'categorical_covariates':['batch']},'execution':{'seed':17,'cpus':1,'memory_mb':1024,'timeout_seconds':60,'network':False}}
    return tmp_path,path,a,req


def test_full_rank_design_preserves_direction_and_count_unit(case):
    root,_,_,req=case;_,data=validate_inputs(req,root)
    assert data['design'].columns.tolist()==['intercept','cov0_1','condition_1']
    assert data['contrast_vector'].tolist()==[0,0,1]
    assert data['design']['condition_1'].tolist()==[0,1,0,1,0,1,0,1]


@pytest.mark.parametrize('mutation,code',[('paired','E_ID'),('source_reuse','E_ID'),('confounding','E_DESIGN'),('ignored_batch','E_DESIGN'),('fractional','E_SCALE'),('wrong_unit','E_SEMANTICS'),('bad_contrast','E_CONTRAST'),('identity_covariate','E_DESIGN')])
def test_rejects_invalid_scientific_design(case,mutation,code):
    root,path,a,req=case
    if mutation=='paired':a.obs.loc['s1','donor_id']='d0'
    if mutation=='source_reuse':a.obs.loc['s1','source_subject_id']='source0'
    if mutation=='confounding':a.obs['batch']=a.obs.condition
    if mutation=='ignored_batch':req['parameters']['categorical_covariates']=[]
    if mutation=='fractional':a.layers['counts']=a.layers['counts'].astype(float)*0.5
    if mutation=='wrong_unit':req['inputs']['matrix']['unit']='fragment'
    if mutation=='bad_contrast':req['parameters']['contrast']['numerator']='missing'
    if mutation=='identity_covariate':req['parameters']['categorical_covariates']=['donor_id']
    a.write_h5ad(path);req['inputs']['matrix']['sha256']=sha256(path)
    with pytest.raises(BioPackError) as caught:validate_inputs(req,root)
    assert caught.value.code==code


def test_missing_statistics_cannot_be_declared_tested(case):
    root,_,_,req=case;_,data=validate_inputs(req,root)
    frame=pd.DataFrame({'feature_id':['g1','g2','g3'],'effect':[1,2,3],'effect_kind':'log2_fold_change','statistic':[1,2,3],'pvalue':[0.1,0.2,0.3],'padj':[0.3,0.3,0.3],'test_status':'tested'})
    path=root/'result.tsv';frame.loc[1,'padj']=np.nan;frame.to_csv(path,sep='\t',index=False)
    core=dict(path='result.tsv',sha256=sha256(path),format='tsv',semantic_type='differential_features')
    with pytest.raises(BioPackError,match='lacks a statistic'):validate_output(req,data,core,root)
