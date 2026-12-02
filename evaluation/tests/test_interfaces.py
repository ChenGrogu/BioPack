import copy
import json
from pathlib import Path
import numpy as np
import pandas as pd
import anndata as ad
import pytest
import yaml
from fastapi.testclient import TestClient
from biopack.common import ROOT, BioPackError, contract, read_json, sha256
from biopack.interfaces.registry import compile_definition, default_pack, validate_config, interface_scope
from biopack.interfaces.fixtures import create_requests
from biopack.validation import validate_inputs, validate_output

MAPPING='spatial_mapping/cell_to_location@1.0.0'

def mapping_fixture(tmp_path):
    requests=create_requests(contract(MAPPING),tmp_path)
    req=read_json(requests[0]);_,loaded=validate_inputs(req,tmp_path)
    return req,loaded

def test_default_pack_references_and_scope():
    pack=default_pack()
    assert set(pack['scope']['enabled'])=={'scrna','scatac','bulk_rna','bulk_atac','spatial','rna_atac'}
    assert len(pack['inherited_profiles'])==63 and len(pack['survey_profiles'])==16
    for p in pack['inherited_profiles']:
        assert read_json(ROOT/p['spec'])['contract_id']==p['contract_id']
    assert all(x['inputs'] and x['core_output'] and x['profile_boundary'] and x['basis'] for x in pack['survey_profiles'])

def test_two_inputs_and_wrong_biology_rejected(tmp_path):
    req,loaded=mapping_fixture(tmp_path)
    other=read_json(tmp_path/'case2.json')
    assert req['inputs']['single_cell']['sha256']!=other['inputs']['single_cell']['sha256']
    role='spatial'; path=tmp_path/req['inputs'][role]['path'];a=ad.read_h5ad(path)
    a.uns['biopack']['tissue']='different_tissue';a.write_h5ad(path)
    req['inputs'][role].update(tissue='different_tissue',sha256=sha256(path))
    with pytest.raises(BioPackError,match='conflict: tissue'):validate_inputs(req,tmp_path)

@pytest.mark.parametrize('mutation',['duplicate','fractional_counts','wrong_scale','no_shared_genes'])
def test_semantic_input_negatives(tmp_path,mutation):
    req,_=mapping_fixture(tmp_path);d=req['inputs']['single_cell'];p=tmp_path/d['path'];a=ad.read_h5ad(p)
    if mutation=='duplicate':a.obs_names=['same']*a.n_obs
    elif mutation=='fractional_counts':a.X.data[0]=.5
    elif mutation=='wrong_scale':a.uns['biopack']['scale']='log1p'
    else:a.var_names=['other'+str(i) for i in range(a.n_vars)]
    a.write_h5ad(p);d['sha256']=sha256(p)
    with pytest.raises(BioPackError):validate_inputs(req,tmp_path)

@pytest.mark.parametrize('mutation',['good','bad_probability','reordered','wrong_meaning'])
def test_spatial_output_content(tmp_path,mutation):
    req,loaded=mapping_fixture(tmp_path);cells=loaded['single_cell'][0];spots=loaded['spatial'][0]
    out=ad.AnnData(np.full((cells.n_obs,spots.n_obs),1/spots.n_obs),obs=pd.DataFrame(index=cells.obs_names),var=pd.DataFrame(index=spots.obs_names))
    out.uns['biopack']={'semantic_type':'cell_location_probabilities','unit':'probability'}
    if mutation=='bad_probability':out.X[0,0]=3
    elif mutation=='reordered':out=out[::-1].copy()
    elif mutation=='wrong_meaning':out.uns['biopack']['semantic_type']='measured_rna'
    p=tmp_path/'mapping.h5ad';out.write_h5ad(p)
    descriptor={'path':p.name,'format':'h5ad','semantic_type':'cell_location_probabilities','sha256':sha256(p)}
    if mutation=='good':assert validate_output(req,loaded,descriptor,tmp_path)
    else:
        with pytest.raises(BioPackError):validate_output(req,loaded,descriptor,tmp_path)

def test_custom_interface_actual_reader_and_scope_isolation(tmp_path):
    config=yaml.safe_load((ROOT/'examples/interfaces/custom-annotation.yaml').read_text(encoding='utf-8'))
    cid=config['contracts'][0]['contract_id']
    with interface_scope(config):
        spec=contract(cid);req=read_json(create_requests(spec,tmp_path)[0]);_,loaded=validate_inputs(req,tmp_path)
        ids=list(loaded['query'][0].obs_names)
        frame=pd.DataFrame({'cell_id':ids,'cell_type':['T']*len(ids),'confidence':[.8]*len(ids),'assignment_status':['assigned']*len(ids)})
        p=tmp_path/'labels.tsv';frame.to_csv(p,sep='\t',index=False)
        output={'path':'labels.tsv','format':'tsv','semantic_type':'cell_annotation','sha256':sha256(p)}
        assert validate_output(req,loaded,output,tmp_path)
        frame.loc[0,'confidence']=4;frame.to_csv(p,sep='\t',index=False);output['sha256']=sha256(p)
        with pytest.raises(BioPackError):validate_output(req,loaded,output,tmp_path)
    with pytest.raises(BioPackError):contract(cid)

@pytest.mark.parametrize('mutation',['overwrite','path_escape','unknown_type','remote_schema','unknown_rule','unknown_axis','malformed_schema','missing_dimension'])
def test_user_definition_cannot_weaken_trusted_rules(mutation):
    d=copy.deepcopy(default_pack()['executable_definitions'][0]);d['contract_id']='spatial_mapping/user_example@1.0.0'
    if mutation=='overwrite':d['contract_id']=MAPPING
    elif mutation=='path_escape':d['output']['filename']='../result.h5ad'
    elif mutation=='unknown_type':d['inputs'][0]['type']='arbitrary_file'
    elif mutation=='remote_schema':d['parameters']['$ref']='https://untrusted.example/schema'
    elif mutation=='unknown_rule':d['checks'][0]['kind']='execute_python'
    elif mutation=='malformed_schema':d['parameters']['properties']=[]
    elif mutation=='missing_dimension':d['parameters']={'type':'object','additionalProperties':False};d['output']['var']='parameter.dimensions'
    else:d['output']['obs']='missing.obs'
    with pytest.raises(BioPackError):validate_config({'version':'1.0.0','mode':'custom','contracts':[d]})

def test_llm_proposal_compiles_without_scheduler_changes(tmp_path):
    from biopack.interfaces.resolution import resolve_interfaces
    d=copy.deepcopy(default_pack()['executable_definitions'][0]);d['contract_id']='spatial_mapping/inferred_cells_to_spots@1.0.0'
    evidence={'source_id':'repo','file':'api.py','quote':'def map_cells(cells, spots):','supports':'actual signature'}
    class Provider:
        folder=tmp_path/'model'
        def ask(self,*args):return {'decision':'propose','definition_json':json.dumps(d),'reason':'Same data semantics with new public specification','evidence':[evidence]}
    sources={'sources':[{'source_id':'repo','evidence':[{'file':'api.py','text':evidence['quote']}]}]}
    result={'capabilities':[{'capability_id':'map_cells','status':'needs_contract_extension','rationale':'Interface absent','contract_id':None,'evidence':[evidence]}]}
    with interface_scope({'version':'1.0.0','mode':'auto','contracts':[]}):
        r=resolve_interfaces(Provider(),result,sources)
        assert r['capabilities'][0]['status']=='matched'
        assert contract(d['contract_id'])['interface_sha256']==compile_definition(d)['interface_sha256']
        assert create_requests(contract(d['contract_id']),tmp_path/'fixtures')
    assert (tmp_path/'interface-resolution.json').exists()

def test_web_configuration_snapshot_and_no_global_override(tmp_path):
    from biopack.web.app import create_app
    config=yaml.safe_load((ROOT/'examples/interfaces/custom-annotation.yaml').read_text(encoding='utf-8'))
    app=create_app(tmp_path,token='local-test',start_worker=False)
    with TestClient(app,headers={'Authorization':'Bearer local-test'}) as client:
        checked=client.post('/api/interfaces/check',json={'text':yaml.safe_dump(config),'mode':'custom'})
        assert checked.status_code==200
        assert client.get('/api/interfaces/defaults').status_code==200
        r=client.post('/api/jobs',json={'mode':'classify','goal':'Use my interface','repositories':[{'url':'https://github.com/example/method'}],'interfaces':config})
        assert r.status_code==201
        snapshot=yaml.safe_load((tmp_path/'jobs'/r.json()['id']/'agent.yaml').read_text())
        assert snapshot['interfaces']==config
        assert list(snapshot['interfaces']['contracts'][0]['output']['columns'])==list(config['contracts'][0]['output']['columns'])
        assert config['contracts'][0]['contract_id'] not in [s['contract_id'] for s in client.get('/api/catalog').json()]
        for text in ('[]','null','plain scalar'):
            assert client.post('/api/interfaces/check',json={'text':text}).status_code==422


def test_probability_rules_cannot_accept_signed_values(tmp_path):
    d=copy.deepcopy(default_pack()['executable_definitions'][0]);d['contract_id']='spatial_mapping/probability_rule_check@1.0.0'
    d['output']['nonnegative']=False
    with interface_scope({'version':'1.0.0','mode':'custom','contracts':[d]}):
        req=read_json(create_requests(contract(d['contract_id']),tmp_path)[0]);_,loaded=validate_inputs(req,tmp_path)
        cells=loaded['single_cell'][0];spots=loaded['spatial'][0]
        x=np.zeros((cells.n_obs,spots.n_obs));x[:,0]=1;x[0,:3]=[-.5,.5,1]
        out=ad.AnnData(x,obs=pd.DataFrame(index=cells.obs_names),var=pd.DataFrame(index=spots.obs_names))
        out.uns['biopack']={'semantic_type':'cell_location_probabilities','unit':'probability'}
        p=tmp_path/'mapping.h5ad';out.write_h5ad(p)
        with pytest.raises(BioPackError,match='probabilities must be in'):
            validate_output(req,loaded,{'path':p.name,'format':'h5ad','semantic_type':'cell_location_probabilities','sha256':sha256(p)},tmp_path)
