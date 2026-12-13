import copy
import json
from pathlib import Path
import anndata as ad
import numpy as np
from scipy import sparse
import pytest
from biopack.common import contract,read_json,write_json,sha256
from biopack.interfaces.fixtures import create_requests
from biopack.method_docs import public_api,write_manual
from biopack.registry import register_bundle
from evaluation.tests.test_library import library,bundle


def upload(client,path):
    with path.open('rb') as f:r=client.post('/api/uploads',files={'file':(path.name,f)})
    assert r.status_code==201 or r.status_code==200,r.text
    return r.json()['id']


def test_method_groups_versions_and_preference_is_separate(library):
    client,app,root,_=library
    paths=[bundle(root,'one','a'),bundle(root,'two','b')]
    for p in paths:
        b=read_json(p);b['tool']['source']={'url':'https://github.com/example/Method.git'};write_json(p,b);register_bundle(p)
    before=[sha256(p) for p in paths]
    methods=client.get('/api/methods').json();assert len(methods)==1 and len(methods[0]['capabilities'])==2
    key=methods[0]['method_id']
    assert client.put(f'/api/methods/{key}/organization',json={'title':'My method','preferred_tool':'library-test-method'}).status_code==200
    assert client.get('/api/methods').json()[0]['organization']['title']=='My method'
    assert client.put(f'/api/methods/{key}/organization',json={'preferred_tool':'unrelated'}).status_code==422
    assert [sha256(p) for p in paths]==before
    guide = client.get(f'/api/methods/{key}/guide').json()['markdown']
    assert 'run.py --request' in guide
    # Group identity is case-normalized; display the package, not an adapter ID.
    assert methods[0]['default_title'].lower() == 'method'
    assert methods[0]['default_title'] in guide.splitlines()[0]
    assert 'library-test-method' in guide and '版本 `1`' in guide
    assert all('sha256:' + c * 64 in guide for c in 'ab')


def test_api_documentation_reads_but_never_executes_source(tmp_path):
    source=tmp_path/'source';package=source/'method';package.mkdir(parents=True)
    (package/'__init__.py').write_text('from .api import *\n',encoding='utf-8')
    (package/'api.py').write_text('raise RuntimeError("Must not import")\ndef map_cells(data, mode="cells"):\n    """Map cells.\n\nParameters\n----------\ndata: AnnData\n"""\n    pass\ndef _private():pass\n',encoding='utf-8')
    report=public_api(source)
    assert [f['name'] for f in report['functions']]==['map_cells']
    assert 'mode=' in report['functions'][0]['signature'] and 'AnnData' in report['functions'][0]['documentation']
    out=tmp_path/'output';out.mkdir()
    manual=write_manual(out,{'capabilities':[]},{'sources':[{'status':'resolved','kind':'repository','source_dir':str(source),'source_id':'repo','original':'https://github.com/test/method','commit':'abc'}]},'prioritize mapping')
    assert manual['methods'][0]['api']['discovered_count']==0 and (out/'METHODS.md').is_file()
    assert 'map_cells(data' not in (out/'METHODS.md').read_text(encoding='utf8')


def test_mainstream_usage_preference_and_guide_hide_helper_functions(library):
    client,app,root,_=library;p=bundle(root);b=read_json(p)
    b['tool']['source']={'url':'https://github.com/example/mainstream'};write_json(p,b);register_bundle(p)
    m=client.get('/api/methods').json()[0];key=m['method_id']
    record={'method_id':key,'identity':m['identity'],'name':'Example','commit':'fixture','capabilities':[],
        'api':{'functions':[{'entrypoint':'internal_helper','signature':'internal_helper(x)','documentation':'technical detail','status':'not_run','source_file':'x.py','line':1}],'truncated':False},
        'usages':[{'usage_id':'main_workflow','name':'Main workflow','goal':'End-user analysis goal','input_summary':'RNA counts','output_summary':'Spatial map','capability_ids':['library-test-method'],'steps':['Prepare data','Run analysis','Inspect results'],'modes':['cell','cluster']}]}
    write_json(app.state.store.root/'method-manuals'/(key+'.json'),record)
    assert client.put(f'/api/methods/{key}/organization',json={'preferred_usage':'main_workflow'}).status_code==200
    assert client.put(f'/api/methods/{key}/organization',json={'preferred_usage':'unknown'}).status_code==422
    loaded=client.get('/api/methods').json()[0]
    assert loaded['organization']['preferred_usage']=='main_workflow' and len(loaded['usages'])==1
    guide=client.get(f'/api/methods/{key}/guide').json()['markdown']
    assert 'Main workflow' in guide and 'Prepare data' in guide and 'internal_helper' not in guide


def fixtures(root):
    folder=root/'data';create_requests(contract('spatial_mapping/cell_to_location@1.0.0'),folder)
    req=read_json(folder/'case1.json');return folder,req


def test_prepare_match_validate_request_with_two_real_files(library):
    client,app,root,_=library;p=bundle(root);register_bundle(p)
    folder,request=fixtures(root)
    inputs=[folder/v['path'] for v in request['inputs'].values()];before=[sha256(p) for p in inputs]
    ids=[upload(client,p) for p in inputs]
    assert client.get('/api/data/inspect/'+ids[0]).json()['layers'][0]['sparse']
    response=client.post('/api/data/prepare',json={'datasets':[{'upload_id':key} for key in ids],'goal':'空间映射'})
    assert response.status_code==200,response.text
    prepared=response.json();assert len(prepared['matches'])==1
    match=prepared['matches'][0];assert not match['missing_inputs']
    assert all(d['sparse'] for d in prepared['datasets']) and [sha256(p) for p in inputs]==before
    bindings={r['role']:r['candidates'][0] for r in match['roles']}
    r=client.post('/api/data/request',json={'prepared_id':prepared['prepared_id'],'entry_id':match['entry_id'],'bindings':bindings,'parameters':request['parameters']})
    assert r.status_code==200,r.text
    result=r.json();assert len(result['data_ids'])==2 and result['request_id']
    assert client.post('/api/jobs',json={'mode':'run','bundle_id':match['entry_id'],'validation':'uploaded','request_ids':[result['request_id']],'data_ids':result['data_ids']}).status_code==201
    single=client.post('/api/data/prepare',json={'datasets':[{'upload_id':ids[0]}]}).json()
    assert single['matches'][0]['missing_inputs']==['spatial']


@pytest.mark.parametrize('mutation',['fraction','rename_scale','duplicate','sample_conflict','layer_without_declaration'])
def test_prepare_rejects_lossy_or_semantically_invalid_data(library,mutation):
    client,app,root,_=library;folder,request=fixtures(root);path=folder/request['inputs']['single_cell']['path'];a=ad.read_h5ad(path)
    payload={}
    if mutation=='fraction':a.X.data[0]=0.5
    if mutation=='rename_scale':payload['semantics']={'scale':'log1p'}
    if mutation=='duplicate':a.obs_names=['same']*a.n_obs
    if mutation=='sample_conflict':payload['sample_id']='wrong_sample'
    if mutation=='layer_without_declaration':a.layers['normalized']=a.X.copy();payload['layer']='normalized'
    a.write_h5ad(path);key=upload(client,path)
    response=client.post('/api/data/prepare',json={'datasets':[{'upload_id':key,**payload}]})
    assert response.status_code==422,response.text


def test_csv_transpose_and_metadata_ids(library):
    client,app,root,_=library;data=root/'counts.csv';data.write_text('gene,c1,c2\ng1,1,2\ng2,3,4\n')
    metadata=root/'obs.tsv';metadata.write_text('cell\tsample_id\nc2\ts2\nc1\ts1\n')
    semantics={'modality':'rna','scale':'raw_counts','observation_unit':'cell','unit':'molecule','normalization':'none','species':'Homo sapiens','feature_namespace':'gene_symbol','feature_version':'v1'}
    response=client.post('/api/data/prepare',json={'datasets':[{'upload_id':upload(client,data),'axis':'features_by_observations','semantics':semantics,'obs_upload_id':upload(client,metadata)}]})
    assert response.status_code==200,response.text
    r=response.json();a=ad.read_h5ad(app.state.store.root/'prepared'/r['prepared_id']/r['datasets'][0]['descriptor']['path'])
    assert list(a.obs_names)==['c1','c2'] and list(a.obs.sample_id)==['s1','s2']
    np.testing.assert_array_equal(a.X.toarray(),[[1,3],[2,4]])
    data.write_text('gene,c1,c1\ng1,1,2\n')
    assert client.get('/api/data/inspect/'+upload(client,data)).status_code==422
    history=client.get('/api/data/preparations').json()
    assert history[0]['prepared_id']==r['prepared_id']
    assert client.get('/api/data/preparations/'+r['prepared_id']).json()['status']=='passed'


def test_csv_leading_zero_ids_remain_exact(tmp_path):
    from biopack.web.data_prep import _matrix
    p=tmp_path/'ids.csv';p.write_text(',0007,0008\n001,2,3\n002,4,5\n')
    a=_matrix(p)
    assert list(a.obs_names)==['001','002'] and list(a.var_names)==['0007','0008']


def test_layer_only_h5ad_inspection_preserves_explicit_counts(library):
    client,app,root,_=library
    folder,request=fixtures(root)
    path=folder/request['inputs']['single_cell']['path']
    a=ad.read_h5ad(path);a.layers['counts']=a.X.copy();a.X=None
    a.write_h5ad(path);before=sha256(path);key=upload(client,path)
    result=client.get('/api/data/inspect/'+key)
    assert result.status_code==200,result.text
    report=result.json()
    assert [layer['name'] for layer in report['layers']]==['counts']
    assert report['layers'][0]['sparse'] and report['semantics']['scale']=='raw_counts'
    prepared=client.post('/api/data/prepare',json={'datasets':[{
        'upload_id':key,'layer':'counts','semantics':report['semantics']
    }]})
    assert prepared.status_code==200,prepared.text
    assert prepared.json()['datasets'][0]['sparse']
    assert sha256(path)==before
    # Absence of X never makes an explicitly selected X a valid matrix.
    rejected=client.post('/api/data/prepare',json={'datasets':[{'upload_id':key}]})
    assert rejected.status_code==422


def test_h5ad_with_no_matrix_is_rejected_by_inspection(library):
    client,app,root,_=library
    folder,request=fixtures(root);path=folder/request['inputs']['single_cell']['path']
    a=ad.read_h5ad(path);a.X=None;a.layers.clear();a.write_h5ad(path)
    key=upload(client,path);response=client.get('/api/data/inspect/'+key)
    assert response.status_code==422 and 'No matrix found' in response.text
