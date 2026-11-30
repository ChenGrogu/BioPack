import copy
import shutil
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
import pytest
from biopack.common import ROOT,BioPackError,read_json,write_json,sha256
from biopack.validation import validate_inputs
from biopack.classifier import classify
from biopack.execution import runtime_command

FIX=ROOT/'examples/fixtures'

@pytest.mark.parametrize('kind',['gene_activity','prediction','fractional','duplicate','sample_conflict','negative'])
def test_same_h5ad_does_not_imply_same_semantics(kind,tmp_path):
    req=read_json(FIX/'qc.json'); a=ad.read_h5ad(FIX/'rna.h5ad')
    if kind=='gene_activity': a.uns['biopack']['modality']='atac_gene_activity'
    elif kind=='prediction': a.uns['biopack']['scale']='predicted_rna'
    elif kind=='fractional': a.layers['counts']=a.layers['counts'].astype(float)*0.1
    elif kind=='duplicate': a.obs_names=['duplicate']*a.n_obs
    elif kind=='sample_conflict': a.obs['sample_id']=pd.Categorical([None]*a.n_obs)
    else: a.layers['counts']=-a.layers['counts']
    path=tmp_path/'same-extension.h5ad'; a.write_h5ad(path); req['inputs']['matrix'].update(path=str(path),sha256=sha256(path))
    with pytest.raises(BioPackError): validate_inputs(req,tmp_path)

@pytest.mark.parametrize('case',['repeat_donor','one_replicate','confounded_batch','wrong_contrast'])
def test_sample_inference_rejects_invalid_design(case,tmp_path):
    # Build explicit biological sample matrix; no reliance on downloaded real data.
    a=ad.read_h5ad(FIX/'rna.h5ad')[:6].copy()
    a.obs=pd.DataFrame({'sample_id':[f's{i}' for i in range(6)],'donor_id':[f'd{i}' for i in range(6)],'condition':['A']*3+['B']*3},index=a.obs_names)
    a.uns['biopack'].update(observation_unit='biological_sample',unit='fragment')
    if case=='repeat_donor': a.obs.iloc[1,a.obs.columns.get_loc('donor_id')]='d0'
    if case=='one_replicate': a.obs['condition']=['A']+['B']*5
    if case=='confounded_batch': a.obs['batch']=a.obs.condition
    path=tmp_path/'bulk.h5ad'; a.write_h5ad(path)
    d=read_json(FIX/'qc.json')['inputs']['matrix']; d.update(path=str(path),sha256=sha256(path),semantic_type='bulk_rna_counts',observation_unit='biological_sample',unit='fragment')
    from evaluation.make_fixtures import request
    req=request('differential_expression/bulk_counts',{'matrix':d},{'contrast':{'column':'condition','numerator':'A','denominator':'C' if case=='wrong_contrast' else 'B'},'alpha':.05})
    with pytest.raises(BioPackError): validate_inputs(req,tmp_path)

def test_missing_reference_asset():
    req=read_json(FIX/'annotation.json'); req['inputs']['reference']['path']='no-reference.h5ad'
    with pytest.raises(BioPackError,match='Missing input'): validate_inputs(req,FIX)

def test_classifier_never_executes_source(tmp_path):
    source=tmp_path/'evil.py'
    source.write_text('from pathlib import Path\nPath("SHOULD_NOT_EXIST").write_text("bad")\nimport scanpy as sc\nsc.pp.calculate_qc_metrics(data)\n',encoding='utf-8')
    manifest=tmp_path/'sources.yaml'; manifest.write_text('sources:\n  - id: test\n    path: evil.py\n')
    result=classify(manifest,tmp_path/'classification')
    assert result['sources'][0]['capabilities'][0]['status']=='ambiguous_profile'
    assert not (ROOT/'SHOULD_NOT_EXIST').exists() and not (tmp_path/'SHOULD_NOT_EXIST').exists()

@pytest.mark.parametrize('runtime',['apptainer','singularity'])
def test_sif_command_is_not_runtime_validation(runtime,tmp_path):
    req=read_json(FIX/'qc.json'); sif=tmp_path/'only-command-fixture.sif'; sif.write_text('command assembly fixture; never invoked')
    cmd=runtime_command(runtime,str(sif),tmp_path,tmp_path/'out',tmp_path/'work',tmp_path/'cache',req,'scanpy-qc','checksum','request-hash')
    assert cmd[:2]==[runtime,'exec']
    assert '--cleanenv' in cmd and '--no-home' in cmd and '--net' in cmd
    assert '--cpus' in cmd and '--memory' in cmd
