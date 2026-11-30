import anndata as ad
import pandas as pd
import pytest
from biopack.common import ROOT,read_json,sha256,BioPackError
from biopack.execution import execute
from biopack.validation import validate_inputs,validate_output

def test_registered_extension_without_scheduler_branch(tmp_path):
    result=execute('biopack-gene-map',ROOT/'examples/fixtures/gene-map.json',tmp_path/'output')
    assert result['status']=='passed',result
    out=ad.read_h5ad(tmp_path/'output/core.h5ad'); assert out.var_names.str.startswith('mapped_').all()

@pytest.mark.parametrize('mutation',['duplicate','missing','namespace','change_counts'])
def test_mapping_rejects_semantic_errors(mutation,tmp_path):
    req=read_json(ROOT/'examples/fixtures/gene-map.json')
    for d in req['inputs'].values(): d['path']=str(ROOT/'examples/fixtures'/d['path'])
    frame=pd.read_csv(req['inputs']['mapping']['path'],sep='\t')
    if mutation=='duplicate': frame.loc[1,'target_id']=frame.loc[0,'target_id']
    elif mutation=='missing': frame=frame.iloc[1:]
    elif mutation=='namespace': req['inputs']['mapping']['source_namespace']='wrong'
    else:
        result=execute('biopack-gene-map',ROOT/'examples/fixtures/gene-map.json',tmp_path/'out'); p=tmp_path/'out/core.h5ad'
        a=ad.read_h5ad(p); a.X=a.X*2; a.write_h5ad(p); result['outputs']['core']['sha256']=sha256(p)
        _,loaded=validate_inputs(req,tmp_path)
        with pytest.raises(BioPackError): validate_output(req,loaded,result['outputs']['core'],tmp_path/'out')
        return
    p=tmp_path/'map.tsv'; frame.to_csv(p,sep='\t',index=False); req['inputs']['mapping'].update(path=str(p),sha256=sha256(p))
    with pytest.raises(BioPackError): validate_inputs(req,tmp_path)
