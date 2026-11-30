import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import anndata as ad
import numpy as np
import pandas as pd
import pytest
from contextlib import contextmanager

@contextmanager
def error_code(code):
    with pytest.raises(BioPackError) as caught:
        yield
    assert caught.value.code == code

from biopack.common import BioPackError,sha256
from biopack.validation import validate_inputs,validate_output
from atac_make_examples import make_example
from atac_compare import geometry_error

@pytest.fixture
def example(tmp_path):
    return tmp_path,make_example(tmp_path)

@pytest.mark.parametrize('key,value',[('unit','fragment'),('scale','tfidf'),('evidence_kind','predicted'),
                                     ('normalization','log1p'),('observation_unit','sample')])
def test_noninterchangeable_scientific_inputs(example,key,value):
    folder,request=example;request['inputs']['matrix'][key]=value
    with error_code('E_SCHEMA'):validate_inputs(request,folder)

@pytest.mark.parametrize('mutation,code',[('fractional','E_COORDINATES'),('wrong_assembly','E_REGION'),
                                        ('coordinate_change','E_REGION'),('duplicate_cells','E_ID'),
                                        ('zero_cell','E_ZERO_LIBRARY'),('zero_region','E_ZERO_FEATURE'),
                                        ('source_conflict','E_SEMANTICS'),('log_values','E_SCALE')])
def test_file_semantics_not_just_descriptor(example,mutation,code):
    folder,request=example;path=folder/'counts.h5ad';a=ad.read_h5ad(path)
    if mutation=='fractional':a.var['start']=a.var.start.astype(float)+0.5
    elif mutation=='wrong_assembly':
        a.uns['biopack']['assembly']='other';request['inputs']['matrix']['assembly']='other'
    elif mutation=='coordinate_change':a.var.iloc[0,a.var.columns.get_loc('start')]=1
    elif mutation=='duplicate_cells':a.obs_names=['same']*a.n_obs
    elif mutation=='zero_cell':a.X[0,:]=0;a.X.eliminate_zeros()
    elif mutation=='zero_region':a.X[:,0]=0;a.X.eliminate_zeros()
    elif mutation=='source_conflict':a.uns['biopack']['source_sha256']='1'*64
    elif mutation=='log_values':a.X.data=np.log1p(a.X.data)
    a.write_h5ad(path);request['inputs']['matrix']['sha256']=sha256(path)
    with error_code(code):validate_inputs(request,folder)

def test_valid_sparse_input_and_changed_hash(example):
    folder,request=example;_,data=validate_inputs(request,folder)
    from scipy import sparse
    assert sparse.issparse(data['matrix'][1])
    request['inputs']['matrix']['sha256']='f'*64
    with error_code('E_CHECKSUM'):validate_inputs(request,folder)

@pytest.mark.parametrize('mutation',['none','order','nonfinite','allzero','meaning','source','sample','shape'])
def test_embedding_output_checks(example,mutation):
    folder,request=example;_,data=validate_inputs(request,folder);a=data['matrix'][0]
    result=ad.AnnData(np.arange(12,dtype=float).reshape(6,2),obs=a.obs.copy(),var=pd.DataFrame(index=['dimension_1','dimension_2']))
    d=request['inputs']['matrix']
    result.uns['biopack']={'semantic_type':'embedding','modality':'atac','scale':'embedding','unit':'latent_coordinate',
        'source_contract_id':request['contract_id'],'source_matrix_sha256':d['sha256'],
        'source_region_set_sha256':d['region_set_sha256'],'method':'test'}
    if mutation=='order':result=result[::-1].copy()
    elif mutation=='nonfinite':result.X[0,0]=np.nan
    elif mutation=='allzero':result.X[:]=0
    elif mutation=='meaning':result.uns['biopack']['unit']='fragment'
    elif mutation=='source':result.uns['biopack']['source_matrix_sha256']='a'*64
    elif mutation=='sample':result.obs['sample_id']='other'
    elif mutation=='shape':result=result[:,:1].copy()
    result.write_h5ad(folder/'output.h5ad')
    desc={'path':'output.h5ad','sha256':sha256(folder/'output.h5ad'),'format':'h5ad','semantic_type':'embedding'}
    if mutation=='none':validate_output(request,data,desc,folder)
    else:
        with error_code('E_OUTPUT'):validate_output(request,data,desc,folder)

def test_geometry_accepts_sign_rotation_but_rejects_wrong_embedding():
    x=np.random.default_rng(1).normal(size=(12,3))
    rotation=np.linalg.qr(np.random.default_rng(2).normal(size=(3,3)))[0]
    assert geometry_error(x,x@rotation)<1e-12
    assert geometry_error(x,x[::-1])>1e-5
    with error_code('E_FIDELITY'):geometry_error(x,np.zeros_like(x))
