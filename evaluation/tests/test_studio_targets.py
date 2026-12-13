from types import SimpleNamespace
import sqlite3
import time
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from biopack import __version__
from biopack.common import BioPackError, sha256, write_json
from biopack.web import targets, remote, core_setup, library
from biopack.web.app import create_app


def test_console_auth_and_bad_paths(tmp_path):
    state = tmp_path/'state'
    occupied = tmp_path/'archive'
    occupied.mkdir()
    (occupied/'old').write_bytes(b'preserved')
    app = create_app(state, token='owner', start_worker=False)
    with TestClient(app) as client:
        assert client.get('/api/targets').status_code == 401
        assert client.post('/api/targets', json={}).status_code == 401
        client.headers['Authorization'] = 'Bearer owner'
        assert client.post('/api/targets', headers={'Origin':'https://invalid.test'}, json={}).status_code == 403
        for path in ('../other', 'relative', r'\\server\share\root', str(occupied),
                     str(state/'jobs'/'x'), str(state.parent), str(targets.ROOT/'biopack'/'bad')):
            assert client.post('/api/targets', json={'mode':'local','root':path}).status_code == 422
        assert client.post('/api/targets', json={'mode':'ssh','host':'-oBad', 'root':'/test'}).status_code == 422
        assert client.post('/api/targets', json={'mode':'local','root':str(state),'password':'x'}).status_code == 422
        assert client.get('/api/targets').json()['selected']['id']=='default'
        assert list(occupied.iterdir()) == [occupied/'old']
        assert not (state/'studio-targets.json').exists()


def test_live_local_workspace_isolation_and_streaming(tmp_path):
    state = tmp_path/'default'
    app = create_app(state, token='parent-token', start_worker=False)
    destination = tmp_path/'中文 workspace'
    with TestClient(app, headers={'Authorization':'Bearer parent-token'}) as client:
        result = client.post('/api/targets', json={'mode':'local','root':str(destination)})
        assert result.status_code == 200, result.text
        key = result.json()['id']
        child = '/api/targets/'+key
        service = app.state.targets.services[key]
        assert service.token not in result.text
        assert targets.Targets(state, state).selected.root == str(destination)
        assert (destination/'state'/'jobs.sqlite3').is_file()
        assert not (destination/'state'/'studio-targets.json').exists()
        assert client.get(child+'/desktop/status').status_code == 404
        assert client.post(child+'/session').status_code == 404
        assert client.get(child+'/targets').status_code == 404
        assert client.get(child+'/projects').json() == []
        data = b'x,y\n1,2\n' * 10000
        upload = client.post(child+'/uploads',files={'file':('matrix.csv',data)})
        assert upload.status_code == 201, upload.text
        row = upload.json()
        assert (destination/'state'/'uploads'/row['id']/'matrix.csv').read_bytes() == data
        assert client.get('/api/uploads/'+row['id']).status_code == 404
        assert client.post(child+'/projects',json={'title':'private'}).status_code == 201
        assert client.get('/api/projects').json() == []
        assert client.put(child+'/model-settings',json={'provider':'codex','model':'target-only'}).status_code == 200
        assert client.get('/api/model-settings').json()['model'] != 'target-only'
        # Give both stores the same ID but different contents. Downloads must
        # retain their target even after another tab has switched workspaces.
        owner = 'a'*32
        for folder, value in [(state, b'origin'), (destination/'state', b'target-data')]:
            with sqlite3.connect(folder/'jobs.sqlite3') as db:
                db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)',
                           (owner,time.time(),time.time(),'passed','{}','{}'))
            result_path=folder/'jobs'/owner/'completion.json'
            result_path.parent.mkdir(parents=True)
            result_path.write_bytes(value)
        ticket=client.post(child+'/download-ticket',params={'owner':owner,'file':'completion.json'}).json()
        assert ticket['url'].startswith(child+'/download?')
        key2 = client.post('/api/targets',json={'mode':'local','root':str(state)}).json()['id']
        assert key2 == 'default'
        download=client.get(ticket['url'],headers={'Range':'bytes=0-5'})
        assert download.status_code == 206 and download.content == b'target'
        assert download.headers['content-disposition'].startswith('attachment;')
        assert client.get(child+'/projects').json()[0]['title'] == 'private'
        assert 'token' not in (state/'studio-targets.json').read_text()
        assert client.delete('/api/targets/'+key).status_code == 200
        assert client.get(child+'/projects').status_code == 503
        assert client.get(ticket['url']).status_code == 503


def test_remote_routing_no_credentials_or_fallback(tmp_path, monkeypatch):
    app = create_app(tmp_path,token='parent',start_worker=False)
    class Tunnel:
        token = 'never-expose-to-browser'
        up = True
        def alive(self):return self.up
        def close(self):self.up=False
    service = Tunnel()
    monkeypatch.setattr(targets,'check',lambda item:item.alive())
    monkeypatch.setattr(targets,'deploy_wheel',lambda:tmp_path/'release.whl')
    calls=[]
    def connect(*args):
        calls.append(args)
        return service
    monkeypatch.setattr(remote,'connect_remote',connect)
    with TestClient(app,headers={'Authorization':'Bearer parent'}) as client:
        result = client.post('/api/targets',json={'mode':'ssh','host':'alex@lab','port':2202,'root':'/work/studio/'})
        assert result.status_code==200
        assert calls==[('alex@lab',2202,'/work/studio',tmp_path/'release.whl')]
        assert service.token not in result.text + client.get('/api/targets').text + (tmp_path/'studio-targets.json').read_text()
        assert client.post('/api/targets',json={'mode':'ssh','host':'other','root':'../../wrong'}).status_code==422
        assert client.get('/api/targets').json()['selected']['id']==result.json()['id']
        service.close()
        prefix='/api/targets/'+result.json()['id']
        assert client.post(prefix+'/projects',json={'title':'fail closed'}).status_code==503
        assert client.get('/api/projects').json()==[]


def test_password_scoped_to_request_only(tmp_path, monkeypatch):
    secret='  样例%$! " spaces  '
    body={'mode':'ssh','host':'user@lab','root':'/work/studio','port':2202,'password':secret}
    state=tmp_path/'state'
    app=create_app(state, token='test-only', start_worker=False)
    monkeypatch.setattr(targets,'deploy_wheel',lambda:tmp_path/'release.whl')
    monkeypatch.setattr(targets,'check',lambda item:item.alive())
    class Tunnel:
        up=True
        def alive(self):return self.up
        def close(self):self.up=False
    calls=[]
    def connect(host,port,root,wheel,password=None):
        calls.append(password)
        if password=='wrong':
            raise BioPackError('E_REMOTE_AUTH','Authentication failed')
        return Tunnel()
    monkeypatch.setattr(remote,'connect_remote',connect)
    with TestClient(app,headers={'Authorization':'Bearer test-only'}) as client:
        first=client.post('/api/targets',json=body)
        assert first.status_code==200 and calls==[secret]
        key=first.json()['id']
        saved=app.state.targets.selected
        assert type(saved) is targets.Selection and not hasattr(saved,'password')
        exposed=first.text+client.get('/api/targets').text+(state/'studio-targets.json').read_text()
        assert '"password"' not in exposed and '样例' not in exposed and 'spaces  ' not in exposed
        assert key==targets.Targets(state,state).key(targets.Selection(mode='ssh',host='user@lab',root='/work/studio',port=2202))
        original=app.state.targets.services[key]
        failed=client.post('/api/targets',json={**body,'password':'wrong'})
        assert failed.status_code==422 and 'wrong' not in failed.text
        assert original.alive() and app.state.targets.services[key] is original
        for bad in ('\nsecret','\x00secret','\rsecret','汉'*342,{'bad':'secret'},123):
            response=client.post('/api/targets',json={**body,'password':bad})
            assert response.status_code==422 and 'secret' not in response.text
        for bad in ([body],{**body,'port':'bad'},{**body,'other':'secret'}):
            response=client.post('/api/targets',json=bad)
            assert response.status_code==422 and secret not in response.text and 'secret' not in response.text
        assert calls==[secret,'wrong']
        original.close()
        result=client.post('/api/targets',json={**body,'password':''})
        assert result.json()['id']==key and calls==[secret,'wrong',None]
        assert '"password"' not in (state/'studio-targets.json').read_text()


def test_reject_mismatched_remote_deployment(tmp_path, monkeypatch):
    path=tmp_path/f'biopack_rna_atac-{__version__}-py3-none-any.whl'
    monkeypatch.setenv('BIOPACK_DEPLOY_WHEEL',str(path))
    with ZipFile(path,'w') as z:
        z.writestr('biopack/__init__.py',b'old')
    with pytest.raises(BioPackError):
        targets.deploy_wheel()


def test_core_only_builds_installed_resources(tmp_path,monkeypatch):
    root=tmp_path/'wheel'/'biopack'
    root.mkdir(parents=True)
    resources=root/'_resources'
    resources.mkdir()
    monkeypatch.setattr(core_setup,'__file__',str(root/'web'/'core_setup.py'))
    monkeypatch.setattr(core_setup,'ROOT',tmp_path)
    with pytest.raises(BioPackError):
        core_setup.ensure_core(tmp_path)
    monkeypatch.setattr(core_setup,'ROOT',resources)
    calls=[]
    def run(args,**kw):
        calls.append(args)
        if args[-1]=='biopack/core:0.1.0':
            return SimpleNamespace(returncode=1,stderr='no such image')
        return SimpleNamespace(returncode=0,stdout='sha256:'+'a'*64)
    monkeypatch.setattr(core_setup.process,'run',run)
    record=core_setup.ensure_core(tmp_path)
    assert record['status']=='ready'
    assert core_setup.ensure_core(tmp_path)==record
    builds=[cmd for cmd in calls if cmd[1]=='build']
    assert len(builds)==1 and builds[0][-1]==str(resources)
    assert 'biopack/core:0.1.0' not in builds[0]


def test_docker_outage_never_triggers_build(tmp_path,monkeypatch):
    monkeypatch.setattr(core_setup.process,'run',lambda *a,**k:SimpleNamespace(returncode=1,stderr='daemon down'))
    with pytest.raises(BioPackError,match='Docker image check'):
        core_setup.inspect('biopack/core:0.1.0')


def test_portable_example_requires_matching_request_and_contained_files(tmp_path):
    path = tmp_path/'delivery'/'bundle.json'
    request = path.parent/'examples/0/request.json'
    sample = request.parent/'counts.tsv'
    bundle = {'contract_id':'example/testing@1.0.0', 'validation':{}}
    data = {'contract_id':bundle['contract_id'], 'inputs':{'matrix':{'path':'counts.tsv'}}}
    write_json(request,data)
    sample.write_bytes(b'data')
    bundle['validation']['request_hashes'] = [sha256(request)]
    assert library.examples(path,bundle)[0]['files'] == [request,sample]
    request.write_bytes(request.read_bytes()+b' ')
    assert not library.examples(path,bundle)
    (tmp_path/'private.tsv').write_bytes(b'private')
    data['inputs']['matrix']['path']='../../../private.tsv'
    write_json(request,data)
    bundle['validation']['request_hashes'] = [sha256(request)]
    assert not library.examples(path,bundle)
