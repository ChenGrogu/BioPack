import json
import anndata as ad
import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from biopack.common import ROOT,sha256,BioPackError
from biopack.validation import validate_inputs,validate_output


def fixture(tmp_path):
    schema=json.loads((ROOT/'data_types/rna_count_matrix.schema.json').read_text())
    d={k:v['const'] for k,v in schema['properties'].items() if 'const' in v}
    d.update(path='counts.h5ad',layer='X',species='Homo sapiens',feature_namespace='gene_symbol',feature_version='test_declared',normalization='none')
    a=ad.AnnData(sparse.csr_matrix([[1,0,3],[2,4,1]]),obs=pd.DataFrame({'sample_id':['s1','s2']},index=['a','b']),var=pd.DataFrame(index=['G1','G2','G3']))
    a.uns['biopack']={k:v for k,v in d.items() if k not in ('path','sha256','format','layer')};a.uns['biopack']['evidence_kind']='measured'
    a.write_h5ad(tmp_path/'counts.h5ad');d['sha256']=sha256(tmp_path/'counts.h5ad')
    req=dict(protocol_version='1.0.0',contract_id='dimensionality_reduction/pretrained_rna_representation@1.0.0',inputs={'matrix':d},parameters={'batch_size':8},execution=dict(seed=17,cpus=2,memory_mb=2048,timeout_seconds=60,network=False))
    return req,a


def output(req,a,width=3):
    b=ad.AnnData(np.ones((a.n_obs,width)),obs=a.obs.copy(),var=pd.DataFrame(index=[f'dimension_{i+1}' for i in range(width)]))
    b.uns['biopack']=dict(semantic_type='pretrained_cell_embedding',modality='rna',scale='embedding',observation_unit='cell',unit='model_coordinate',evidence_kind='model_estimate',axis='observations_by_dimensions',dimensions=width,input_sha256=req['inputs']['matrix']['sha256'],model_name='fixture',model_version='test',pooling='mean',preprocessing_summary='Fixture only, no inference claim',asset_sha256={'checkpoint':'1'*64,'vocabulary':'2'*64})
    b.uns['input_feature_used']=pd.DataFrame({'feature_id':list(a.var_names),'used':[True,True,False],'mapped_id':['G1','G2',''],'reason':['in vocabulary','in vocabulary','outside vocabulary']})
    return b


def save(b,tmp_path):
    p=tmp_path/'embedding.h5ad';b.write_h5ad(p)
    return dict(path=p.name,format='h5ad',semantic_type='pretrained_cell_embedding',sha256=sha256(p))


@pytest.mark.parametrize('width',[3,17])
def test_native_dimensions_can_differ_under_same_request(tmp_path,width):
    req,a=fixture(tmp_path);_,loaded=validate_inputs(req,tmp_path)
    validate_output(req,loaded,save(output(req,a,width),tmp_path),tmp_path)


@pytest.mark.parametrize('bad',['wrong_species','predicted','negative','fraction','zero_cell','duplicate_cell','duplicate_gene','normalized','gene_namespace'])
def test_actual_input_content_and_meaning_are_checked(tmp_path,bad):
    req,a=fixture(tmp_path);d=req['inputs']['matrix']
    if bad=='wrong_species':d['species']='Mus musculus';a.uns['biopack']['species']=d['species']
    elif bad=='predicted':a.uns['biopack']['evidence_kind']='prediction'
    elif bad=='negative':a.X[0,0]=-1
    elif bad=='fraction':a.X=a.X.astype(float);a.X[0,0]=0.5
    elif bad=='zero_cell':a.X[0,:]=0
    elif bad=='duplicate_cell':a.obs_names=['a','a']
    elif bad=='duplicate_gene':a.var_names=['G1','G1','G3']
    elif bad=='normalized':d['normalization']='log1p';a.uns['biopack']['normalization']='log1p'
    elif bad=='gene_namespace':d['feature_namespace']='ensembl';a.uns['biopack']['feature_namespace']='ensembl'
    a.write_h5ad(tmp_path/'counts.h5ad');d['sha256']=sha256(tmp_path/'counts.h5ad')
    with pytest.raises(BioPackError):validate_inputs(req,tmp_path)


@pytest.mark.parametrize('bad',['cell_order','sample_order','nan','dimension','wrong_evidence','missing_checkpoint','malformed_hash','wrong_input','empty_model','dropped_gene','no_used_genes','empty_reason'])
def test_actual_output_identity_assets_and_feature_audit_are_checked(tmp_path,bad):
    req,a=fixture(tmp_path);_,loaded=validate_inputs(req,tmp_path);b=output(req,a);m=b.uns['biopack']
    if bad=='cell_order':b.obs_names=['b','a']
    elif bad=='sample_order':b.obs['sample_id']=['s2','s1']
    elif bad=='nan':b.X[0,0]=np.nan
    elif bad=='dimension':b.var_names=['x','y','z']
    elif bad=='wrong_evidence':m['evidence_kind']='measured'
    elif bad=='missing_checkpoint':m['asset_sha256'].pop('checkpoint')
    elif bad=='malformed_hash':m['asset_sha256']['checkpoint']='unverified'
    elif bad=='wrong_input':m['input_sha256']='f'*64
    elif bad=='empty_model':m['model_name']=''
    elif bad=='dropped_gene':b.uns['input_feature_used']=b.uns['input_feature_used'].iloc[:2].copy()
    elif bad=='no_used_genes':b.uns['input_feature_used']['used']=False
    elif bad=='empty_reason':b.uns['input_feature_used'].loc[0,'reason']=''
    with pytest.raises(BioPackError):validate_output(req,loaded,save(b,tmp_path),tmp_path)
