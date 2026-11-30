"""Identity and graph semantics; synthetic fixtures never count as method analysis."""
import copy
import numpy as np
import pandas as pd
import anndata as ad
from scipy import sparse
import pytest
from biopack.common import BioPackError,sha256
from biopack.paired_neighborhood import check_pairs,validate_output


def objects():
    r=ad.AnnData(sparse.eye(3,format='csr'),obs=pd.DataFrame({'sample_id':['s']*3,'capture_id':['c']*3,'source_cell_id':['b1','b2','b3']},index=['r1','r2','r3']))
    a=ad.AnnData(sparse.eye(3,format='csr'),obs=pd.DataFrame({'sample_id':['s']*3,'capture_id':['c']*3,'source_cell_id':['b3','b1','b2']},index=['a3','a1','a2']))
    pairs=pd.DataFrame({'rna_id':['r1','r2','r3'],'atac_id':['a1','a2','a3'],'sample_id':['s']*3})
    return r,a,pairs


def test_explicit_pairing_not_row_alignment():
    r,a,p=objects();assert list(check_pairs(r,a,p,'source_verified').atac_id)==['a1','a2','a3']


@pytest.mark.parametrize('kind',['missing','duplicate','sample','capture','barcode','unknown_source','duplicate_source'])
def test_pairing_conflict_rejected(kind):
    r,a,p=objects()
    if kind=='missing':p=p.iloc[:-1]
    elif kind=='duplicate':p.loc[1,'atac_id']='a1'
    elif kind=='sample':a.obs.loc['a1','sample_id']='other'
    elif kind=='capture':a.obs.loc['a1','capture_id']='other'
    elif kind=='barcode':a.obs.loc['a1','source_cell_id']='b2'
    elif kind=='unknown_source':del a.obs['capture_id']
    elif kind=='duplicate_source':r.obs.loc['r2','source_cell_id']='b1';a.obs.loc['a2','source_cell_id']='b1'
    with pytest.raises(BioPackError):check_pairs(r,a,p,'source_verified')


def test_user_declared_pairs_do_not_gain_source_verification():
    r,a,p=objects()
    for x in (r,a):del x.obs['capture_id'];del x.obs['source_cell_id']
    assert len(check_pairs(r,a,p,'user_declared'))==3
    with pytest.raises(BioPackError):check_pairs(r,a,p,'source_verified')


def result_case(tmp_path,mutate=None):
    r,a,p=objects();req={'contract_id':'multimodal_integration/paired_rna_atac_neighborhood@1.0.0','inputs':{k:{'sha256':str(i)*64} for i,k in enumerate(['rna','atac','pairs'],1)}}
    req['inputs']['pairs']['pairing']='source_verified'
    obs=pd.DataFrame({'rna_id':r.obs_names,'atac_id':['a1','a2','a3'],'sample_id':['s']*3,'cluster':['0','0','1']},index=r.obs_names)
    result=ad.AnnData(sparse.csr_matrix([[0,1,0],[1,0,1],[0,1,0]],dtype=float),obs=obs,var=pd.DataFrame(index=r.obs_names))
    result.obsm['joint_umap']=np.array([[0,0],[1,1],[2,2]],dtype=float)
    result.uns['biopack']={'semantic_type':'joint_neighborhood_graph','scale':'affinity','modality':'rna_atac','source_contract_id':req['contract_id'],'pairing':'source_verified',**{k+'_sha256':v['sha256'] for k,v in req['inputs'].items()}}
    if mutate:mutate(result)
    path=tmp_path/'joint_graph.h5ad';result.write_h5ad(path)
    return req,{'rna':(r,r.X),'atac':(a,a.X),'pairs':p},{'path':path.name,'sha256':sha256(path)}


def test_complete_sparse_graph_passes(tmp_path):
    assert validate_output(*result_case(tmp_path),tmp_path)


@pytest.mark.parametrize('kind',['dense','asymmetric','negative','zero','axis','cluster','pair','umap','meaning','source'])
def test_invalid_graph_rejected(tmp_path,kind):
    def change(a):
        if kind=='dense':a.X=a.X.toarray()
        elif kind=='asymmetric':a.X[0,1]=2
        elif kind=='negative':a.X[0,1]=-1
        elif kind=='zero':a.X=sparse.csr_matrix((3,3))
        elif kind=='axis':a.var_names=['r2','r1','r3']
        elif kind=='cluster':a.obs.loc['r1','cluster']=''
        elif kind=='pair':a.obs.loc['r1','atac_id']='a3'
        elif kind=='umap':a.obsm['joint_umap'][0,0]=np.nan
        elif kind=='meaning':a.uns['biopack']['scale']='probability'
        elif kind=='source':a.uns['biopack']['rna_sha256']='0'*64
    with pytest.raises(BioPackError):validate_output(*result_case(tmp_path,change),tmp_path)
