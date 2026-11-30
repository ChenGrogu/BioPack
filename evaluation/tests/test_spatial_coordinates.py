import itertools
import json
import anndata as ad
import numpy as np
import pandas as pd
import pytest
from biopack.common import ROOT, BioPackError, sha256
from biopack.validation import validate_inputs
from biopack.spatial_neighborhood import validate_output


def case(tmp_path):
    schema=json.loads((ROOT/'data_types/spatial_coordinates.schema.json').read_text())
    d={k:v['const'] for k,v in schema['properties'].items() if 'const' in v}
    d.update(path='locations.h5ad',species='Mus musculus',coordinate_system='full_resolution_image_xy',source_id='structural_test_only',label_source='structural_test_labels')
    a=ad.AnnData(np.array([[0.,0.],[1.,0.],[0.,1.],[1.,1.]]),obs=pd.DataFrame({'sample_id':['s']*4,'region':['a','a','b','b']},index=['one','two','three','four']),var=pd.DataFrame(index=['x','y']))
    a.uns['biopack']={k:v for k,v in d.items() if k not in ('path','format','layer')}
    a.write_h5ad(tmp_path/d['path']);d['sha256']=sha256(tmp_path/d['path'])
    req=dict(protocol_version='1.0.0',contract_id='spatial_neighborhood_enrichment/grid_label_permutation@1.0.0',inputs={'locations':d},parameters=dict(cluster_key='region',n_neighbors=2,n_rings=1,n_perms=100),execution=dict(seed=17,cpus=1,memory_mb=1024,timeout_seconds=60,network=False))
    return req,a


def test_coordinate_type_keeps_measured_locations_and_labels(tmp_path):
    req,a=case(tmp_path);spec,loaded=validate_inputs(req,tmp_path)
    assert list(loaded['locations'][0].obs_names)==list(a.obs_names)
    assert spec['lifecycle']=='draft'


@pytest.mark.parametrize('mutation,code',[('duplicate_id','E_ID'),('duplicate_point','E_COORDINATES'),('nonfinite','E_COORDINATES'),('negative','E_COORDINATES'),('axis','E_COORDINATES'),('two_sections','E_SAMPLE'),('missing_label','E_LABELS'),('frame','E_SEMANTICS'),('wrong_scale','E_SCHEMA')])
def test_reject_misleading_spatial_inputs(tmp_path,mutation,code):
    req,a=case(tmp_path)
    if mutation=='duplicate_id':a.obs_names=['one']*4
    elif mutation=='duplicate_point':a.X[1]=a.X[0]
    elif mutation=='nonfinite':a.X[0,0]=np.nan
    elif mutation=='negative':a.X[0,0]=-1
    elif mutation=='axis':a.var_names=['y','x']
    elif mutation=='two_sections':a.obs['sample_id']=['other','s','s','s']
    elif mutation=='missing_label':a.obs.loc['one','region']=None
    elif mutation=='frame':a.uns['biopack']['coordinate_system']='different'
    elif mutation=='wrong_scale':req['inputs']['locations']['scale']='embedding'
    a.write_h5ad(tmp_path/'locations.h5ad');req['inputs']['locations']['sha256']=sha256(tmp_path/'locations.h5ad')
    with pytest.raises(BioPackError) as exc:validate_inputs(req,tmp_path)
    assert exc.value.code==code


@pytest.mark.parametrize('mutation',[None,'missing_pair','nan_score','fake_null','asymmetric','fraction_count'])
def test_pair_results_and_undefined_scores(tmp_path,mutation):
    req,_=case(tmp_path);_,loaded=validate_inputs(req,tmp_path)
    df=pd.DataFrame([dict(source_label=x,target_label=y,count=2,zscore=0.5,test_status='tested') for x,y in itertools.product(['a','b'],repeat=2)])
    df=df.astype({'count':float,'zscore':object})
    df.loc[0,['zscore','test_status']]=['','zero_null_variance']
    if mutation=='missing_pair':df=df.iloc[:-1]
    elif mutation=='nan_score':df.loc[1,'zscore']='NaN'
    elif mutation=='fake_null':df.loc[0,'zscore']=0
    elif mutation=='asymmetric':df.loc[1,'count']=3
    elif mutation=='fraction_count':df.loc[1,'count']=2.5
    p=tmp_path/'enrichment.tsv';df.to_csv(p,index=False,sep='\t');out=dict(path=p.name,format='tsv',semantic_type='spatial_label_enrichment',sha256=sha256(p))
    if mutation:
        with pytest.raises(BioPackError):validate_output(req,loaded,out,tmp_path)
    else:assert validate_output(req,loaded,out,tmp_path)


def test_pip_target_ignores_inherited_user_install_settings():
    from biopack.packaging.dependencies import docker_install_lines
    command=json.loads(docker_install_lines({'steps':[{'index_url':'https://pypi.org/simple','requirements':['igraph==0.11.9']} ]})[0].removeprefix('RUN '))
    assert command[:6]==['python','-m','pip','--isolated','install','--no-user']
