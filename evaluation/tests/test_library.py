import copy
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from biopack.common import read_json,write_json,sha256,contract
from biopack.registry import register_bundle
from biopack.web.app import create_app
from biopack.web.library import entry_id,inventory
from biopack.web.store import Store


@pytest.fixture
def library(tmp_path,monkeypatch):
    registry=tmp_path/'registry.json';write_json(registry,{'tools':[]})
    monkeypatch.setenv('BIOPACK_BUNDLE_REGISTRY',str(registry))
    app=create_app(tmp_path/'console',token='library-test-token',start_worker=False)
    with TestClient(app,headers={'Authorization':'Bearer library-test-token'}) as client:
        yield client,app,tmp_path,registry


def bundle(root,name='one',image='a',status='passed'):
    folder=root/name;folder.mkdir()
    spec=contract('spatial_mapping/cell_to_location@1.0.0')
    write_json(folder/'interface.json',spec)
    request={'contract_id':spec['contract_id'],'inputs':{'single_cell':{'path':'counts.h5ad'}}}
    inputs=folder/'validation-inputs';inputs.mkdir();(inputs/'counts.h5ad').write_bytes(b'fixture; never executed as scientific data')
    write_json(inputs/'case1.json',request)
    b={'tool':{'tool_id':'library-test-method','contract_id':spec['contract_id'],'version':'1'},'contract_id':spec['contract_id'],
       'image_id':'sha256:'+image*64,'artifacts':{'sif':{'status':'not_run'}},'validation':{'interface_and_execution':status,'docker':status,'request_hashes':[sha256(inputs/'case1.json')],'data_kind':'synthetic'},
       'generation':{'adapter_sha256':'adapter'},'interface_configuration':{'version':'1.0.0','mode':'defaults','contracts':[]}}
    write_json(folder/'bundle.json',b)
    return folder/'bundle.json'


def test_personal_organization_persists_without_mutating_frozen_bundle(library):
    client,app,root,_=library;p=bundle(root);register_bundle(p);before=sha256(p)
    row=client.get('/api/bundles').json()[0];key=row['entry_id']
    assert row['domains']==['scrna','spatial'] and row['example_available']
    value={'title':'我的空间映射','collection':'论文实验','tags':['实验','实验'],'archived':True,'favorite':True}
    assert client.put(f'/api/bundles/{key}/organization',json=value).status_code==200
    saved=Store(app.state.store.root).library_metadata()[key]
    assert saved['tags']==['实验'] and saved['archived'] and sha256(p)==before
    assert client.get('/api/bundles').json()[0]['contract_id']==row['contract_id']
    assert client.put(f'/api/bundles/{key}/organization',json={'contract_id':'changed'}).status_code==422
    assert client.put(f'/api/bundles/{key}/organization',json={**value,'archived':False}).status_code==200
    assert not client.get('/api/bundles').json()[0]['organization']['archived']


def test_rebuilds_keep_old_versions_and_exact_run_selection(library):
    client,app,root,registry=library
    old=bundle(root,'old','a');register_bundle(old);new=bundle(root,'new','b');register_bundle(new)
    rows=client.get('/api/bundles').json();assert len(rows)==2
    assert len(read_json(registry)['tools'])==1 and len(read_json(registry)['history'])==2
    key=entry_id(read_json(old));response=client.post('/api/jobs',json={'mode':'run','bundle_id':key,'validation':'builtin'})
    assert response.status_code==201,response.text
    payload=read_json(app.state.store.root/'jobs'/response.json()['id']/'job.json')
    assert payload['bundle']==str(old.resolve()) and payload['bundle_sha256']==sha256(old)
    assert payload['request']==str(old.parent/'validation-inputs/case1.json')
    display=client.get('/api/jobs/'+response.json()['id']).json()['payload']
    assert display['contract_id']==read_json(old)['contract_id'] and display['tool_title']
    assert 'bundle' not in display and 'bundle_sha256' not in display
    assert len(client.get('/api/bundles').json())==2
    assert client.post('/api/jobs',json={'mode':'run','bundle_id':key,'tool_id':'different'}).status_code==422
    assert client.post('/api/jobs',json={'mode':'run','bundle_id':key,'runtime':'apptainer'}).status_code==422


def test_unaccepted_examples_and_path_escapes_not_published(library):
    client,app,root,_=library;p=bundle(root);register_bundle(p);key=entry_id(read_json(p))
    names=[f['name'] for f in client.get('/api/artifacts',params={'owner':'entry:'+key}).json()]
    assert 'validation-inputs/case1.json' in names and 'validation-inputs/counts.h5ad' in names
    request=p.parent/'validation-inputs/case1.json'
    write_json(request,{'contract_id':read_json(p)['contract_id'],'inputs':{'matrix':{'path':'../../secret.json'}}})
    secret=root/'secret.json';write_json(secret,{'private':True})
    b=read_json(p);b['validation']['request_hashes']=[sha256(request)];write_json(p,b)
    assert client.get('/api/bundles').json()[0]['example_available'] is False
    assert client.post('/api/download-ticket',params={'owner':'entry:'+key,'file':'../secret.json'}).status_code==404


def test_delivery_evidence_is_downloadable_without_controller_state(library):
    client, app, root, _ = library
    path = bundle(root)
    expected = ('execution-plan.json', 'input-preflight.json')
    for name in expected:
        write_json(path.parent / name, {'kind': name, 'status': 'recorded'})
    for name in ('agent.yaml', 'connection.json', 'token', 'state.json'):
        (path.parent / name).write_text('private controller state', encoding='utf-8')
    register_bundle(path)
    owner = 'entry:' + entry_id(read_json(path))
    names = {row['name'] for row in client.get('/api/artifacts', params={'owner': owner}).json()}
    assert set(expected) <= names
    for name in expected:
        response = client.post('/api/download-ticket', params={'owner': owner, 'file': name})
        assert response.status_code == 200
        assert client.get(response.json()['url']).content == (path.parent / name).read_bytes()
    for name in ('agent.yaml', 'connection.json', 'token', 'state.json'):
        assert name not in names
        assert client.post('/api/download-ticket', params={'owner': owner, 'file': name}).status_code == 404


def test_supplement_requires_matching_bundle_and_unmodified_evidence(library):
    client,app,root,_=library;p=bundle(root);register_bundle(p)
    evidence=p.parent/'evidence';evidence.mkdir();write_json(evidence/'checks.json',{'status':'passed'})
    receipt={'version':'1.0.0','bundle_sha256':sha256(p),'image_id':read_json(p)['image_id'],'contract_id':read_json(p)['contract_id'],
             'checks':[{'kind':'apptainer','status':'passed','scope':'synthetic Linux helper','evidence':'evidence/checks.json','sha256':sha256(evidence/'checks.json')}]}
    write_json(evidence/'library-validation.json',receipt)
    assert client.get('/api/bundles').json()[0]['validation']['apptainer']=='passed'
    write_json(evidence/'checks.json',{'status':'failed'})
    row=client.get('/api/bundles').json()[0]
    assert row['validation'].get('apptainer','not_run')=='not_run' and 'warning' in row['validation_scope']


def test_declared_runtime_scope_is_visible_without_promoting_validation(library):
    client,app,root,_=library;p=bundle(root)
    value=read_json(p);value['runtime_scope']='SingularityCE in offline nonroot Docker helper; direct HPC not_run'
    write_json(p,value);register_bundle(p)
    row=client.get('/api/bundles').json()[0]
    assert value['runtime_scope'] in row['validation_scope'].values()
    assert row['validation'].get('singularity','not_run')=='not_run'
    value['runtime_scope']={'singularity':'passed'};write_json(p,value)
    row=client.get('/api/bundles').json()[0]
    assert not row['validation_scope']
    assert row['validation'].get('singularity','not_run')=='not_run'


def test_failed_bundle_is_not_admitted_and_duplicate_image_is_collapsed(library):
    client,app,root,registry=library
    first=bundle(root);second=bundle(root,'copy');bad=bundle(root,'failed','c','failed')
    write_json(registry,{'tools':[{'tool_id':'library-test-method','bundle':str(first)}],'history':[{'bundle':str(second)},{'bundle':str(bad)}]})
    assert len(inventory(app.state.store))==1


def test_queue_rejects_modified_selected_bundle(library,monkeypatch):
    client,app,root,_=library;p=bundle(root);register_bundle(p)
    key=entry_id(read_json(p));created=client.post('/api/jobs',json={'mode':'run','bundle_id':key}).json()
    folder=app.state.store.root/'jobs'/created['id'];p.write_text('{}')
    from biopack.web.worker import main
    assert main(folder)==1
    assert read_json(folder/'completion.json')['error']['code']=='E_CHECKSUM'


def test_validation_cases_do_not_hide_a_registered_method(library):
    from biopack.packaging.controller import test_requests as packaging_requests
    client, app, root, registry = library
    path = bundle(root)
    item = read_json(path)
    spec = contract('differential_expression/bulk_design_counts@1.0.0')
    assert any(e.get('kind') == 'executable_content_example' for e in spec['examples'])
    item['contract_id'] = item['tool']['contract_id'] = spec['contract_id']
    write_json(path.parent / 'interface.json', spec)
    write_json(path, item)
    register_bundle(path)
    row = next(r for r in client.get('/api/bundles').json() if r['entry_id'] == entry_id(item))
    assert not row['example_available']
    assert packaging_requests(spec, {}, root / 'sources.yaml') == []
    response = client.post('/api/jobs', json={'mode':'run', 'tool_id':item['tool']['tool_id'],
        'bundle_id':row['entry_id'], 'runtime':'docker', 'validation':'builtin'})
    assert response.status_code == 422
    assert 'upload a standard request' in response.text
