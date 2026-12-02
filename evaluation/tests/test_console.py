import io
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from biopack.common import ROOT, read_json
from biopack.web.app import create_app


@pytest.fixture
def console(tmp_path):
    app = create_app(tmp_path, token='test-token-which-is-not-a-real-secret', start_worker=False)
    with TestClient(app, headers={'Authorization': 'Bearer test-token-which-is-not-a-real-secret'}) as client:
        yield client, app


def test_auth_origin_and_host(console):
    client, app = console
    assert client.get('/').status_code == 200
    assert client.get('/api/jobs', headers={'Authorization': ''}).status_code == 401
    assert client.get('/api/jobs', headers={'Origin': 'https://evil.example'}).status_code == 403
    assert client.get('/api/jobs', headers={'Host': 'evil.example'}).status_code == 400
    assert client.get('/api/jobs').json() == []


def test_browser_session_requires_login_and_keeps_api_protected(console):
    client, _ = console
    assert client.post('/api/session',headers={'Authorization':''}).status_code==401
    response=client.post('/api/session')
    assert response.status_code==200
    cookie=response.headers['set-cookie']
    assert 'HttpOnly' in cookie and 'SameSite=strict' in cookie and 'Path=/api' in cookie
    assert 'test-token-which-is-not-a-real-secret' not in cookie
    assert client.get('/api/jobs',headers={'Authorization':''}).status_code==200
    assert client.post('/api/session',headers={'Authorization':'','Origin':'https://evil.example'}).status_code==403
    assert client.get('/api/jobs',headers={'Authorization':'','Sec-Fetch-Site':'cross-site'}).status_code==403
    client.cookies.clear()
    client.cookies.set('biopack_browser_session','bad.cookie',path='/api')
    assert client.get('/api/jobs',headers={'Authorization':''}).status_code==401


def test_expired_or_other_server_browser_session_is_rejected(console):
    import hmac,hashlib,time
    client,_=console
    def cookie(secret,expiry):
        return str(expiry)+'.'+hmac.new(secret.encode(),f'biopack-browser-session-v1:{expiry}'.encode(),hashlib.sha256).hexdigest()
    for value in (cookie('test-token-which-is-not-a-real-secret',int(time.time())-1),cookie('another-server-token',int(time.time())+100)):
        client.cookies.clear();client.cookies.set('biopack_browser_session',value,path='/api')
        assert client.get('/api/jobs',headers={'Authorization':''}).status_code==401


def test_registered_workflow_cannot_be_arbitrary_host_path(console, tmp_path, monkeypatch):
    from biopack.common import write_json, sha256
    client, app = console
    manifest = tmp_path / 'trusted.json'
    write_json(manifest, {'nodes': []})
    archive = tmp_path / 'delivery.tar'; archive.write_bytes(b'delivery fixture')
    registry = tmp_path / 'workflows.json'
    write_json(registry, {'workflows': [{'id': 'test-flow', 'name': 'Test', 'scope': 'Test data',
               'nodes': [], 'validation': {'docker': 'not_run'}, 'manifest': str(manifest), 'manifest_sha256': sha256(manifest), 'delivery_files': [str(archive)]}]})
    monkeypatch.setenv('BIOPACK_WORKFLOW_REGISTRY', str(registry))
    assert 'manifest' not in client.get('/api/workflows').json()[0]
    assert client.get('/api/artifacts', params={'owner':'workflow:test-flow'}).json()==[{'name':'delivery.tar','size':16}]
    assert client.get('/api/artifacts', params={'owner':'workflow:../../trusted.json'}).status_code==404
    assert client.post('/api/download-ticket',params={'owner':'workflow:test-flow','file':'trusted.json'}).status_code==404
    assert client.post('/api/jobs', json={'mode': 'workflow', 'workflow_id': 'missing'}).status_code == 422
    assert client.post('/api/jobs', json={'mode': 'workflow', 'workflow_id': 'test-flow', 'manifest': '/etc/passwd'}).status_code == 422
    assert client.post('/api/jobs', json={'mode': 'workflow', 'workflow_id': 'test-flow', 'validation': 'uploaded'}).status_code == 422
    response = client.post('/api/jobs', json={'mode': 'workflow', 'workflow_id': 'test-flow'})
    assert response.status_code == 201
    job = read_json(app.state.store.root / 'jobs' / response.json()['id'] / 'job.json')
    assert job['manifest'] == str(manifest) and job['manifest_sha256'] == sha256(manifest)
    manifest.write_text('{"nodes":[1]}')
    assert client.get('/api/workflows').status_code == 422


def test_source_submission_is_durable_and_cancellable(console):
    client, app = console
    pdf = client.post('/api/uploads', files={'file': ('paper.pdf', b'%PDF-1.4\nsmall upload fixture')}).json()
    assert client.get('/api/uploads/'+pdf['id']).json()['name']=='paper.pdf'
    assert client.get('/api/uploads/'+pdf['id'],headers={'Authorization':''}).status_code==401
    result = client.post('/api/jobs', json={'mode': 'classify', 'goal': 'Identify annotation functionality', 'pdf_ids': [pdf['id']], 'repositories': [{'url': 'https://github.com/scverse/scanpy', 'revision': '1.11.2'}]})
    assert result.status_code == 201, result.text
    job = result.json()
    manifest = app.state.store.root / 'jobs' / job['id'] / 'sources.yaml'
    assert manifest.is_file()
    assert job['status'] == 'queued'
    assert client.post(f"/api/jobs/{job['id']}/cancel").json()['status'] == 'cancelled'
    from biopack.web.store import Store
    assert Store(app.state.store.root).get(job['id'])['status'] == 'cancelled'


@pytest.mark.parametrize('filename', ['../escape.pdf', 'C:\\secret.pdf', '/etc/passwd.pdf', 'bad.exe', 'fake.pdf'])
def test_reject_bad_upload(console, filename):
    client, _ = console
    assert client.post('/api/uploads', files={'file': (filename, b'not a PDF')}).status_code == 422


@pytest.mark.parametrize('url', ['file:///etc/passwd','http://127.0.0.1/private','https://github.com/a/b/../other','https://user:secret@github.com/a/b'])
def test_reject_non_repository_url(console, url):
    client, _ = console
    assert client.post('/api/jobs', json={'goal': 'classify', 'repositories': [{'url': url}]}).status_code == 422


def upload_fixture(client, name, content=None):
    path = ROOT / 'examples/fixtures' / name
    return client.post('/api/uploads', files={'file': (name, path.read_bytes() if content is None else content)}).json()['id']


def test_custom_h5ad_request_content_and_semantics(console):
    client, app = console
    request_id = upload_fixture(client, 'cluster.json')
    data_id = upload_fixture(client, 'embedding.h5ad')
    payload = {'mode': 'classify', 'goal': 'Cluster existing embedding', 'repositories': [{'url': 'https://github.com/scikit-learn/scikit-learn'}], 'validation': 'uploaded', 'request_ids': [request_id], 'data_ids': [data_id]}
    response = client.post('/api/jobs', json=payload)
    assert response.status_code == 201, response.text
    req = read_json(ROOT / 'examples/fixtures/cluster.json')
    req['inputs']['matrix']['scale'] = 'raw_counts'
    payload['request_ids'] = [upload_fixture(client, 'bad.json', json.dumps(req).encode())]
    assert client.post('/api/jobs', json=payload).status_code == 422
    req['inputs']['matrix']['path'] = '../embedding.h5ad'
    payload['request_ids'] = [upload_fixture(client, 'escape.json', json.dumps(req).encode())]
    assert client.post('/api/jobs', json=payload).status_code == 422


def test_no_silent_ignoring_uploaded_data(console):
    client, _ = console
    response = client.post('/api/jobs', json={'mode': 'classify', 'goal': 'Inspect', 'repositories': [{'url': 'https://github.com/a/b'}], 'validation': 'builtin', 'data_ids': ['abc']})
    assert response.status_code == 422


@pytest.mark.parametrize('seconds,expected', [(3600,201),(3601,422),(0,422)])
def test_uploaded_analysis_timeout_boundary_preserves_request(console, seconds, expected):
    client,app=console
    req=read_json(ROOT/'examples/fixtures/cluster.json')
    req['execution']['timeout_seconds']=seconds
    raw=json.dumps(req).encode()
    request_id=upload_fixture(client,'request.json',raw)
    data_id=upload_fixture(client,'embedding.h5ad')
    response=client.post('/api/jobs',json={'mode':'classify','goal':'Classify only',
        'repositories':[{'url':'https://github.com/scikit-learn/scikit-learn'}],
        'validation':'uploaded','request_ids':[request_id],'data_ids':[data_id]})
    assert response.status_code==expected,response.text
    if expected==201:
        folder=app.state.store.root/'jobs'/response.json()['id']
        assert (folder/'inputs/request.json').read_bytes()==raw
        assert response.json()['status']=='queued'  # No scientific execution in this test.


def test_download_ticket_is_scoped_and_cannot_expose_config(console):
    client, app = console
    job = app.state.store.create({'mode': 'run'})
    folder = app.state.store.root / 'jobs' / job['id']
    folder.mkdir(parents=True)
    (folder / 'completion.json').write_text('{"status":"failed"}')
    (folder / 'agent.yaml').write_text('private: never-download')
    ticket = client.post('/api/download-ticket', params={'owner': job['id'], 'file': 'completion.json'}).json()['url']
    assert client.get(ticket, headers={'Authorization': ''}).json()['status'] == 'failed'
    assert client.get(ticket.replace('completion.json', 'agent.yaml'), headers={'Authorization': ''}).status_code == 401
    assert client.post('/api/download-ticket', params={'owner': job['id'], 'file': 'agent.yaml'}).status_code == 404
    assert client.get('/api/download', params={'owner': job['id'], 'file': '../token'}).status_code == 404


def test_catalog_is_live_and_no_methods_are_invented(console):
    client, _ = console
    specs = client.get('/api/catalog').json()
    assert len(specs) >= 58
    assert all(s['lifecycle'] in ('draft', 'validated', 'deprecated') for s in specs)
    assert client.post('/api/jobs', json={'mode':'run','tool_id':'nonexistent-method'}).status_code == 422


def test_labelled_runtime_cleanup_is_scoped(monkeypatch, tmp_path):
    from biopack.execution import runtime_command
    monkeypatch.setenv('BIOPACK_CONSOLE_JOB_ID','test-owned-job')
    req = {'execution': {'cpus': 1, 'memory_mb': 1024}}
    cmd = runtime_command('docker','test-image',tmp_path,tmp_path,tmp_path,tmp_path,req,'tool','image','hash')
    assert cmd[cmd.index('--label')+1] == 'biopack.console.job=test-owned-job'
    assert '--network' in cmd and cmd[cmd.index('--network')+1] == 'none'


def test_restart_does_not_rerun_interrupted_work(tmp_path, monkeypatch):
    from biopack.web.store import Store
    from biopack.web.queue import JobQueue
    from biopack.web import queue as queue_module
    cleaned = []
    monkeypatch.setattr(queue_module, 'cleanup_containers', cleaned.append)
    store = Store(tmp_path)
    job = store.create({'mode': 'package'})
    store.update(job['id'], 'running')
    queue = JobQueue(store)
    queue.start()
    try:
        assert store.get(job['id'])['status'] == 'interrupted'
        assert store.get(job['id'])['summary']['error']['code'] == 'E_INTERRUPTED'
        assert cleaned == [job['id']]
    finally:
        queue.close()


def test_empty_model_output_is_not_counted_as_completed_response(console):
    client, app = console
    job = app.state.store.create({'mode': 'package'})
    folder = app.state.store.root / 'jobs' / job['id'] / 'output/model/000-discovery'
    folder.mkdir(parents=True)
    (folder / 'response.json').write_text('')
    (folder.parent / 'usage.json').write_text('{"calls":[{"status":"started"}]}')
    assert client.get('/api/jobs/' + job['id']).json()['model_responses'] == 0


@pytest.mark.parametrize('statuses,expected',[(['matched','needs_contract_extension'],'partial'),(['matched'],'passed'),(['needs_contract_extension'],'blocked'),([],'blocked')])
def test_classification_completion_reports_partial_scope(tmp_path,monkeypatch,statuses,expected):
    from biopack.common import write_json
    from biopack.web.worker import main
    from biopack.packaging import controller
    write_json(tmp_path/'job.json',{'mode':'classify','goal':'Complete method'})
    monkeypatch.setattr(controller,'classify_only',lambda *args:{'capabilities':[{'status':s} for s in statuses]})
    assert main(tmp_path)==0
    completed=read_json(tmp_path/'completion.json')
    assert completed['status']==expected
    assert completed['success_scope']=='Classification only; no image built or tested'


def test_recovery_refuses_unrelated_pid(tmp_path):
    import os
    from biopack.web.queue import record_worker, stop_orphan
    record_worker(tmp_path, os.getpid())
    assert stop_orphan(tmp_path) == 'identity_mismatch_not_killed'


def test_pending_jobs_are_not_lost_after_ui_list_limit(tmp_path):
    from biopack.web.store import Store
    store = Store(tmp_path)
    first = store.create({'mode': 'run'})
    store.update(first['id'], 'running')
    for _ in range(201):
        newer = store.create({'mode': 'run'})
        store.update(newer['id'], 'cancelled')
    assert len(store.list()) == 200
    assert store.pending()[0]['id'] == first['id']
