import copy
import json
from pathlib import Path
import numpy as np
import pandas as pd
import anndata as ad
import pytest
from biopack.common import ROOT,BioPackError,read_json,write_json,sha256,tools_registry
from biopack.validation import validate_inputs,validate_output
from biopack.execution import execute
from biopack.integrity import check

FIX=ROOT/'examples/fixtures'
NAMES=['qc','normalize','hvg','tfidf','embedding','cluster','annotation','pseudobulk','regions','atac-qc','union','paired','ora']

def test_catalog(): assert check()['task_families']==40

@pytest.mark.parametrize('name',NAMES)
def test_valid_and_invalid(name):
    validate_inputs(read_json(FIX/f'{name}.json'),FIX)
    with pytest.raises(BioPackError,match='checksum'): validate_inputs(read_json(FIX/f'{name}.invalid.json'),FIX)

@pytest.mark.parametrize('name',NAMES)
def test_fixed_adapters(name,tmp_path):
    req=read_json(FIX/f'{name}.json')
    if not any(t['contract_id']==req['contract_id'] for t in tools_registry()):
        pytest.skip('No adapter for this contract; input validation only')
    for tool in tools_registry():
        if tool['contract_id']==req['contract_id'] and not tool.get('bundle'):
            result=execute(tool['tool_id'],FIX/f'{name}.json',tmp_path/tool['tool_id'])
            assert result['status']=='passed',result

def test_scale_not_filename():
    req=read_json(FIX/'qc.json'); req['inputs']['matrix']['scale']='log1p_normalized'
    with pytest.raises(BioPackError): validate_inputs(req,FIX)

@pytest.mark.parametrize('mutation',['duplicate','missing','sample','source'])
def test_pairing_conflicts(mutation,tmp_path):
    req=read_json(FIX/'paired.json')
    for d in req['inputs'].values(): d['path']=str(FIX/d['path'])
    df=pd.read_csv(FIX/'pairs.tsv',sep='\t')
    if mutation=='duplicate': df.loc[1,'rna_id']=df.loc[0,'rna_id']
    elif mutation=='missing': df=df.iloc[:-1]
    elif mutation=='sample': df.loc[0,'sample_id']='wrong'
    else:
        for name in ['rna','atac']:
            a=ad.read_h5ad(req['inputs'][name]['path']); a.obs['source_cell_id']=[str(i) for i in range(a.n_obs)]; a.obs['capture_id']='capture'
            if name=='atac': a.obs.iloc[0,a.obs.columns.get_loc('source_cell_id')]='wrong'
            path=tmp_path/f'{name}.h5ad'; a.write_h5ad(path); req['inputs'][name].update(path=str(path),sha256=sha256(path))
    path=tmp_path/'pairs.tsv'; df.to_csv(path,sep='\t',index=False); req['inputs']['pairs'].update(path=str(path),sha256=sha256(path))
    with pytest.raises(BioPackError): validate_inputs(req,tmp_path)

def test_claimed_verified_pairs_require_evidence():
    req=read_json(FIX/'paired.json'); req['inputs']['pairs']['pairing']='source_verified'
    with pytest.raises(BioPackError): validate_inputs(req,FIX)

def test_exact_fragment_semantics(tmp_path):
    result=execute('biopack-region-counts',FIX/'regions.json',tmp_path/'run')
    assert result['status']=='passed'
    a=ad.read_h5ad(tmp_path/'run/core.h5ad')
    np.testing.assert_array_equal(a.X.toarray(),[[1,1,1],[1,1,0]])
    execute('biopack-atac-qc',FIX/'atac-qc.json',tmp_path/'qc')
    frame=pd.read_csv(tmp_path/'qc/core.tsv',sep='\t')
    np.testing.assert_allclose(frame.frip,[1,.5])

def test_upstream_svd_reference_independent(tmp_path):
    from sklearn.decomposition import TruncatedSVD
    req=read_json(FIX/'embedding.json'); a=ad.read_h5ad(FIX/'atac-tfidf.h5ad')
    expected=TruncatedSVD(n_components=3,random_state=17).fit_transform(a.X)
    execute('sklearn-svd',FIX/'embedding.json',tmp_path/'run')
    actual=ad.read_h5ad(tmp_path/'run/core.h5ad').X
    np.testing.assert_allclose(actual,expected,rtol=1e-8,atol=1e-10)

def test_two_legal_inputs_not_fixed_output(tmp_path):
    req=read_json(FIX/'qc.json'); a=ad.read_h5ad(FIX/'rna.h5ad'); a.X=a.X*2; a.layers['counts']=a.layers['counts']*2
    path=tmp_path/'double.h5ad'; a.write_h5ad(path); req['inputs']['matrix'].update(path=str(path),sha256=sha256(path)); write_json(tmp_path/'request.json',req)
    execute('scanpy-qc',FIX/'qc.json',tmp_path/'a'); execute('scanpy-qc',tmp_path/'request.json',tmp_path/'b')
    x=pd.read_csv(tmp_path/'a/core.tsv',sep='\t'); y=pd.read_csv(tmp_path/'b/core.tsv',sep='\t')
    np.testing.assert_allclose(y.total_counts,2*x.total_counts)

def test_output_identity_tamper_rejected(tmp_path):
    req=read_json(FIX/'annotation.json'); _,data=validate_inputs(req,FIX)
    result=execute('sklearn-knn',FIX/'annotation.json',tmp_path/'run'); core=result['outputs']['core']
    path=tmp_path/'run'/core['path']; df=pd.read_csv(path,sep='\t'); df.iloc[::-1].to_csv(path,sep='\t',index=False); core['sha256']=sha256(path)
    with pytest.raises(BioPackError): validate_output(req,data,core,tmp_path/'run')

def test_same_request_substitution(tmp_path):
    for filename,tools in [('annotation',['sklearn-knn','sklearn-centroid']),('embedding',['sklearn-svd','sklearn-nmf'])]:
        request=FIX/f'{filename}.json'; before=sha256(request)
        results=[execute(t,request,tmp_path/t) for t in tools]
        assert all(r['status']=='passed' for r in results)
        assert before==sha256(request)
        assert len({read_json(tmp_path/t/'provenance.json')['request_sha256'] for t in tools})==1
