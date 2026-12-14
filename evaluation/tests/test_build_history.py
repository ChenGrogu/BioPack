"""Synthetic records exercise navigation and downloads, never scientific claims."""
import uuid

import pytest
from fastapi.testclient import TestClient

from biopack.common import contract, write_json
from biopack.web.app import create_app
from biopack.web.library import entry_id


def add_build(service, project, status, goal, tool='packaging_submit'):
    records = service.records
    session = records.create_session(project, 'Packaging')['id']
    call, _ = records.reserve(project, session, uuid.uuid4().hex, tool, {'goal': goal}, long=True)
    key = call['job_id']
    service.jobs.update_payload(key, dict(project_id=project, goal=goal,
                                mode='environment' if tool == 'environment_build' else 'package'))
    output = service.jobs.root / 'jobs' / key / 'output'
    output.mkdir(parents=True)
    (output/'events.jsonl').write_text('{"stage":"start","time":1}\n{"stage":"build","attempt":1,"returncode":0,"time":2,"prompt":"private"}\n',encoding='utf8')
    (output.parent/'worker.log').write_text('secret worker line', encoding='utf8')
    service.jobs.update(key, status, {'error':{'message':'API_KEY=private'}} if status=='failed' else {})
    return key, output


def add_delivery(output, version):
    folder = output / 'methods' / 'analysis'
    folder.mkdir(parents=True)
    spec = contract('spatial_mapping/cell_to_location@1.0.0')
    write_json(folder/'interface.json',spec)
    bundle = dict(tool=dict(tool_id='example-mapping',contract_id=spec['contract_id'],version=version),
                  contract_id=spec['contract_id'], image_id='sha256:'+version*64,
                  validation=dict(interface_and_execution='passed',docker='passed'))
    write_json(folder/'bundle.json',bundle)
    (folder/'image.docker.tar').write_bytes(('test fixture '+version).encode())
    return entry_id(bundle)


@pytest.fixture
def setup(tmp_path,monkeypatch):
    monkeypatch.setenv('BIOPACK_BUNDLE_REGISTRY',str(tmp_path/'empty.json'))
    app = create_app(tmp_path/'state', token='fixture', start_worker=False)
    service = app.state.workbench
    with TestClient(app,headers={'Authorization':'Bearer fixture'}) as client:
        yield client, service, service.records.create_project('A')['id'], service.records.create_project('B')['id']


def test_projects_cross_sessions_drafts_and_scope(setup):
    client,s,p,q = setup
    rec = s.records.add_record(p,'repository','user','first',{})
    s.records.add_record(p,'repository','user','updated',{},previous=rec)
    old,_ = add_build(s,p,'failed','older')
    current,_ = add_build(s,p,'running','newer','environment_build')
    other,_ = add_build(s,p,'queued','hidden','method_run')
    rows = client.get('/api/projects/overview').json()
    assert rows[0]['sources'] == ['updated']
    assert [b['id'] for b in rows[0]['builds']] == [current,old]
    assert rows[1]['builds'] == []
    for url in (f'/api/projects/{q}/builds/{old}',f'/api/projects/{p}/builds/{other}'):
        assert client.get(url).json()['code'] == 'E_PROJECT_SCOPE'
    resp = client.get(f'/api/projects/{p}/builds/{old}')
    assert resp.json()['status']=='failed' and resp.json()['events'][1]['attempt']==1
    assert 'private' not in resp.text and 'secret worker' not in resp.text
    assert client.put(f'/api/projects/{p}',json={'title':'  New name  '}).json()['title']=='New name'
    assert client.put(f'/api/projects/{p}',json={'title':'  '}).status_code==422
    assert client.get(f'/api/projects/{p}/builds/{old}').json()==resp.json()
    with s.jobs.connect() as db:
        assert db.execute('SELECT count(*) FROM wb_observations').fetchone()[0]==0


def test_history_not_limited_by_context_window(setup):
    client,s,p,_=setup
    first,_=add_build(s,p,'cancelled','keep this')
    session=s.records.sessions(p)[0]['id']
    with s.jobs.connect() as db:
        for i in range(101):
            key=uuid.uuid4().hex
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)',(key,10,10,'queued','{}','{}'))
            db.execute('INSERT INTO wb_calls VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                       (key,p,session,key,'','packaging_submit','{}','submitted',key,'{}',2000000000+i,10))
    builds=client.get('/api/projects/overview').json()[0]['builds']
    assert len(builds)==102 and builds[-1]['id']==first


def test_exact_library_version_and_download(setup):
    client,s,p,q=setup
    for n in ('1','2'):
        job,out=add_build(s,p,'passed','build '+n)
        entry=add_delivery(out,n)
        if n=='1':
            old,original=job,entry
    groups=client.get(f'/api/projects/{p}/builds/{old}').json()['deliveries']
    assert len(groups)==1 and groups[0]['owner']=='entry:'+original
    name='image.docker.tar'
    src=next(f for f in groups[0]['files'] if f['name']==name)
    assert src in client.get('/api/artifacts',params={'owner':'entry:'+original}).json()
    ticket=client.post('/api/download-ticket',params={'owner':groups[0]['owner'],'file':name}).json()
    assert client.get(ticket['url']).content==b'test fixture 1'
    assert client.get(f'/api/projects/{q}/builds/{old}').status_code==422
    assert client.post('/api/download-ticket',params={'owner':groups[0]['owner'],'file':'../worker.log'}).status_code==404


def test_environment_and_missing_files(setup):
    client,s,p,_=setup
    key,out=add_build(s,p,'partial','native','environment_build')
    native=out/'tool'
    native.mkdir()
    write_json(native/'environment-receipt.json',{'status':'passed'})
    image=native/'image.sif'
    image.write_bytes(b'fixture')
    url=f'/api/projects/{p}/builds/{key}'
    group,=client.get(url).json()['deliveries']
    assert group['owner']==key and any(f['name']=='output/tool/image.sif' for f in group['files'])
    image.unlink()
    assert 'image.sif' not in client.get(url).text


def test_damaged_delivery_preserves_history(setup):
    client,s,p,_=setup
    key,out=add_build(s,p,'passed','history')
    add_delivery(out,'3')
    (out/'methods/analysis/bundle.json').write_text('{')
    result=client.get(f'/api/projects/{p}/builds/{key}').json()
    assert result['files_unavailable'] and result['status']=='passed'
    assert result['events'] and result['deliveries']==[]
