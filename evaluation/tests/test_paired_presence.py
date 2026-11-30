from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import anndata as ad
import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from biopack.common import sha256,BioPackError
from biopack.validation import validate_inputs
from test_atac_binary import example


def fixture(root):
    req,p,a=example(root);a.obs['source_cell_id']=a.obs_names;a.obs['capture_id']='capture-1';a.write_h5ad(p)
    d=req['inputs']['matrix'];d['sha256']=sha256(p)
    meta=dict(modality='rna',scale='raw_counts',unit='molecule',observation_unit='cell',species='synthetic',feature_namespace='gene_symbol',feature_version='test',normalization='none')
    r=ad.AnnData(sparse.csr_matrix(np.ones((a.n_obs,8))),obs=a.obs.copy(),var=pd.DataFrame(index=[f'g{i}' for i in range(8)]),uns={'biopack':meta});r.write_h5ad(root/'rna.h5ad')
    pairs=pd.DataFrame({'rna_id':r.obs_names,'atac_id':a.obs_names,'sample_id':a.obs.sample_id.to_numpy()});pairs.to_csv(root/'pairs.tsv',sep='\t',index=False)
    req['contract_id']='multimodal_integration/paired_rna_atac_presence@1.0.0'
    req['inputs']=dict(rna=dict(meta,path='rna.h5ad',sha256=sha256(root/'rna.h5ad'),format='h5ad',semantic_type='rna_count_matrix',axis='observations_by_features',layer='X'),atac=d,pairs=dict(path='pairs.tsv',sha256=sha256(root/'pairs.tsv'),format='tsv',semantic_type='paired_modalities',pairing='source_verified',source='Synthetic identity validation fixture; not biology evidence'))
    req['parameters']=dict(n_components=2,max_epochs=500,feature_min_cell_fraction=0.1)
    return req,p,a,pairs


def test_identity_is_explicit_not_row_assumed(tmp_path):
    req,p,a,pairs=fixture(tmp_path);a=a[::-1].copy();a.write_h5ad(p);req['inputs']['atac']['sha256']=sha256(p)
    _,loaded=validate_inputs(req,tmp_path)
    assert list(loaded['atac'][0].obs_names)!=list(loaded['rna'][0].obs_names)
    # Physical order can differ; explicit complete pairs remain valid.


@pytest.mark.parametrize('mutation',['duplicate','missing','sample','source','capture','missing_provenance','predicted'])
def test_pairing_failures(tmp_path,mutation):
    req,p,a,pairs=fixture(tmp_path)
    if mutation=='duplicate':pairs.loc[1,'atac_id']=pairs.loc[0,'atac_id']
    elif mutation=='missing':pairs=pairs.iloc[:-1]
    elif mutation=='sample':pairs.loc[0,'sample_id']='another-sample'
    elif mutation=='source':a.obs.loc[a.obs_names[0],'source_cell_id']='wrong-cell';req['inputs']['pairs']['pairing']='user_declared'
    elif mutation=='capture':a.obs['capture_id']='different-capture'
    elif mutation=='missing_provenance':a.obs.drop(columns='capture_id',inplace=True)
    elif mutation=='predicted':req['inputs']['atac']['evidence_kind']='predicted'
    a.write_h5ad(p);req['inputs']['atac']['sha256']=sha256(p);pairs.to_csv(tmp_path/'pairs.tsv',sep='\t',index=False);req['inputs']['pairs']['sha256']=sha256(tmp_path/'pairs.tsv')
    with pytest.raises(BioPackError):validate_inputs(req,tmp_path)


def test_unverifiable_user_declaration_stays_declared(tmp_path):
    req,p,a,_=fixture(tmp_path);req['inputs']['pairs']['pairing']='user_declared'
    a.obs.drop(columns=['source_cell_id','capture_id'],inplace=True);a.write_h5ad(p);req['inputs']['atac']['sha256']=sha256(p)
    validate_inputs(req,tmp_path)
    assert req['inputs']['pairs']['pairing']=='user_declared'
