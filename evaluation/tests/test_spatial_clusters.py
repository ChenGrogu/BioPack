import copy
import anndata as ad
import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from biopack.common import BioPackError, sha256
from biopack.validation import validate_inputs
from biopack.spatial_clusters import validate_output


def fixture(root):
    inputs={}
    for role in ('reference','spatial'):
        n=4 if role=='reference' else 3
        obs=pd.DataFrame({'sample_id':'S'},index=[role+str(i) for i in range(n)])
        if role=='reference':obs['label']=['a','a','b','b']
        else:obs['x']=range(n);obs['y']=range(n)
        m=dict(modality='rna',scale='raw_counts',unit='molecule',observation_unit='cell' if role=='reference' else 'spatial_location',species='mouse',feature_namespace='gene_symbol',feature_version='v1',normalization='none')
        if role=='spatial':m.update(coordinate_frame='source',coordinate_units='image_pixel')
        a=ad.AnnData(sparse.csr_matrix(np.arange(1,n*3+1).reshape(n,3)),obs=obs,var=pd.DataFrame(index=['g1','g2','g3']),uns={'biopack':m});a.write_h5ad(root/(role+'.h5ad'))
        inputs[role]=dict(m,path=role+'.h5ad',sha256=sha256(root/(role+'.h5ad')),format='h5ad',semantic_type='rna_count_matrix' if role=='reference' else 'spatial_rna_counts',axis='observations_by_features',layer='X')
    (root/'genes.tsv').write_text('feature_id\ng1\ng2\n')
    inputs['training_features']=dict(path='genes.tsv',sha256=sha256(root/'genes.tsv'),format='tsv',semantic_type='training_gene_set',species='mouse',feature_namespace='gene_symbol',source='external published reference',version='v1',selection_scope='external_reference_not_evaluation_targets')
    return dict(protocol_version='1.0.0',contract_id='spatial_mapping/reference_populations@1.0.0',inputs=inputs,parameters=dict(max_epochs=1000,learning_rate=0.1,density_prior='rna_count_based'),execution=dict(seed=17,cpus=2,memory_mb=2048,timeout_seconds=60,network=False))


def test_valid_mapping_identity(tmp_path):
    req=fixture(tmp_path);_,loaded=validate_inputs(req,tmp_path)
    out=ad.AnnData(np.full((2,3),1/3),obs=pd.DataFrame({'n_reference_cells':[2,2]},index=['a','b']),var=pd.DataFrame(index=loaded['spatial'][0].obs_names))
    out.uns['biopack']=dict(semantic_type='population_location_probability',normalization_axis='locations_per_population',source_contract_id=req['contract_id'],**{r+'_sha256':req['inputs'][r]['sha256'] for r in req['inputs']})
    p=tmp_path/'out.h5ad';out.write_h5ad(p);desc=dict(path=p.name,sha256=sha256(p))
    assert validate_output(req,loaded,desc,tmp_path)
    # Composition columns may sum to one while rows do not: not interchangeable.
    out.X=np.full((2,3),0.5);out.write_h5ad(p);desc['sha256']=sha256(p)
    with pytest.raises(BioPackError,match='Each population'):validate_output(req,loaded,desc,tmp_path)


@pytest.mark.parametrize('mutation,code',[('labels','E_LABELS'),('scale','E_SCHEMA'),('species','E_SEMANTICS'),('coordinates','E_COORDINATES'),('features','E_FEATURES'),('duplicate_features','E_ID')])
def test_input_scientific_errors(tmp_path,mutation,code):
    req=fixture(tmp_path)
    if mutation in ('labels','coordinates','species'):
        role='reference' if mutation=='labels' else 'spatial';p=tmp_path/req['inputs'][role]['path'];a=ad.read_h5ad(p)
        if mutation=='labels':a.obs['label']=['','a','b','b']
        elif mutation=='coordinates':a.obs.loc[a.obs_names[0],'x']=np.nan
        else:a.uns['biopack']['species']='human';req['inputs'][role]['species']='human'
        a.write_h5ad(p);req['inputs'][role]['sha256']=sha256(p)
    elif mutation=='scale':req['inputs']['reference']['scale']='log1p'
    else:
        p=tmp_path/'genes.tsv';p.write_text('feature_id\ng1\n'+('missing' if mutation=='features' else 'g1')+'\n');req['inputs']['training_features']['sha256']=sha256(p)
    with pytest.raises(BioPackError) as exc:validate_inputs(req,tmp_path)
    assert exc.value.code==code
