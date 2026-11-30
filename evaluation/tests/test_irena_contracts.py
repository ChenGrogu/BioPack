import copy
from pathlib import Path
import anndata as ad
import pandas as pd
import pytest
from biopack.common import ROOT,read_json,sha256,BioPackError
from biopack.validation import validate_inputs
from biopack import irena

BASE=ROOT/'examples/irena'

def test_extension_profiles_do_not_change_initial_priority_counts():
    from biopack.integrity import check
    result=check()
    assert result['task_families']==40 and result['P0']==20 and result['P1']==20

@pytest.mark.parametrize('name',['trajectory','modules','grn','refinement','module_network'])
def test_real_development_requests_have_executable_input_checks(name):
    spec,loaded=validate_inputs(read_json(BASE/(name+'.json')),BASE)
    assert spec['lifecycle']=='draft' and loaded

def test_pseudotime_identity_order_mismatch_rejected(tmp_path):
    request=read_json(BASE/'modules.json')
    for d in request['inputs'].values():d['path']=str(BASE/d['path'])
    a=ad.read_h5ad(BASE/'pseudotime-fixture.h5ad');a=a[::-1].copy();path=tmp_path/'changed.h5ad';a.write_h5ad(path)
    request['inputs']['pseudotime'].update(path=str(path),sha256=sha256(path))
    with pytest.raises(BioPackError,match='axes differ'):validate_inputs(request,tmp_path)

def test_grn_candidate_tfs_cannot_silently_add_unknown_genes(tmp_path):
    request=read_json(BASE/'grn.json')
    for d in request['inputs'].values():d['path']=str(BASE/d['path'])
    path=tmp_path/'tfs.tsv';path.write_text('feature_id\nnonexistent_gene\n')
    request['inputs']['tfs'].update(path=str(path),sha256=sha256(path))
    with pytest.raises(BioPackError,match='Unknown candidate TF'):validate_inputs(request,tmp_path)

def test_wrong_reference_is_a_real_asset_failure_before_original_method(tmp_path,monkeypatch):
    request=read_json(BASE/'refinement.json');request['inputs']['regions']['assembly']='GRCm39'
    _,loaded=validate_inputs(request,BASE)
    monkeypatch.setattr(irena,'_call',lambda *args:pytest.fail('Original method must not run on wrong reference'))
    with pytest.raises(BioPackError,match='GRCh38'):irena.run(request,loaded,tmp_path)

def test_refinement_cannot_change_upstream_scores(tmp_path):
    request=read_json(BASE/'refinement.json');_,loaded=validate_inputs(request,BASE)
    output=loaded['network'].iloc[:3].copy();output['rank']=[1,2,3];output.loc[output.index[0],'score']+=0.1
    path=tmp_path/'bad.tsv';output.to_csv(path,sep='\t',index=False)
    with pytest.raises(BioPackError,match='changed original edge meaning'):
        irena.outputs(request,loaded,{'path':'bad.tsv','sha256':sha256(path)},tmp_path)

def test_binned_profiles_are_not_biological_pseudobulk(tmp_path):
    a=ad.read_h5ad(BASE/'profiles-fixture.h5ad');a.uns['semantic_type']='pseudobulk_counts';path=tmp_path/'wrong.h5ad';a.write_h5ad(path)
    with pytest.raises(BioPackError,match='not biological pseudobulk'):irena.profiles(path)


@pytest.mark.parametrize('name,code',[('trajectory','E_SCHEMA'),('modules','E_PARAMETER'),('grn','E_ID'),('refinement','E_COORDINATES'),('module_network','E_SEMANTICS')])
def test_recorded_counterexamples_reject_real_semantic_mismatch(name,code):
    with pytest.raises(BioPackError) as exc:validate_inputs(read_json(BASE/('invalid-'+name+'.json')),BASE)
    assert exc.value.code==code
