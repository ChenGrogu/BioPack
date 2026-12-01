"""The project workbench extends the existing service; these are software checks."""
import time

from fastapi.testclient import TestClient

from biopack.common import read_json, sha256
from biopack.registry import register_bundle
from biopack.web.app import create_app
from biopack.web.library import entry_id
from biopack.web.store import Store


HEADERS = {'Authorization': 'Bearer legacy-compatibility-test'}


def project(client):
    p = client.post('/api/projects', json={'title': 'Existing analysis'}).json()['id']
    s = client.post(f'/api/projects/{p}/sessions', json={'title': 'Continue'}).json()['id']
    return p, s


def test_existing_database_records_survive_project_creation_and_reopen(tmp_path):
    state = tmp_path / 'state'
    old = Store(state)
    failed = old.create({'mode': 'package', 'goal': 'Preserve original attempt'})
    old.update(failed['id'], 'failed', {'error': {'code': 'E_BUILD', 'message': 'Original failure'}})
    old.organize('a' * 24, {'title': 'Previous collection', 'tags': ['study']})
    with old.connect() as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='wb_projects'").fetchall()
        before = [tuple(r) for r in db.execute('SELECT * FROM jobs ORDER BY id')]
    metadata = old.library_metadata()

    for restart in range(2):
        app = create_app(state, token='legacy-compatibility-test', start_worker=False)
        with TestClient(app, headers=HEADERS) as c:
            assert c.get('/').status_code == 200
            assert c.get('/workbench.html').status_code == 200
            for url in ('/api/catalog', '/api/advisor/catalog', '/api/interfaces/defaults',
                        '/api/methods', '/api/bundles', '/api/jobs', '/api/workbench/tools'):
                assert c.get(url).status_code == 200, url
            if restart == 0:
                p, s = project(c)
            context = c.get(f'/api/projects/{p}/sessions/{s}/context').json()
            assert context['calls'] == []
            assert c.get('/api/jobs').json()[0]['id'] == failed['id']
            assert old.get(failed['id'])['summary']['error']['message'] == 'Original failure'
        with old.connect() as db:
            assert [tuple(r) for r in db.execute('SELECT * FROM jobs ORDER BY id')] == before
        assert old.library_metadata() == metadata


def test_legacy_and_project_submissions_share_the_existing_queue(tmp_path):
    app = create_app(tmp_path / 'state', token='legacy-compatibility-test', start_worker=False)
    source = {'url': 'https://github.com/scverse/scanpy', 'revision': '1.11.2'}
    with TestClient(app, headers=HEADERS) as c:
        legacy = c.post('/api/jobs', json={'mode': 'classify', 'goal': 'QC', 'repositories': [source]})
        assert legacy.status_code == 201, legacy.text
        p, s = project(c)
        material = c.post(f'/api/projects/{p}/materials', json={
            'kind': 'repository', 'title': 'Scanpy', **source,
        }).json()
        call = c.post(f'/api/projects/{p}/calls', json={
            'session_id': s, 'request_id': 'compatibility-discover-01', 'tool': 'source_discover',
            'arguments': {'source_refs': [{'id': material['id'], 'version': 1}], 'goal': 'QC'},
        })
        assert call.status_code == 202, call.text
        jid = call.json()['job_id']
        for _ in range(100):
            queued = app.state.store.get(jid)
            if queued['status'] != 'preparing':
                break
            time.sleep(.02)
        assert queued['status'] == 'queued', queued
        assert app.state.workbench.queue is app.state.queue
        assert {r['id'] for r in c.get('/api/jobs').json()} == {jid, legacy.json()['id']}
        assert c.post(f'/api/jobs/{jid}/cancel').status_code == 200
        assert c.get(f'/api/projects/{p}/jobs/{jid}').json()['status'] == 'cancelled'
        assert app.state.store.get(legacy.json()['id'])['status'] == 'queued'


def test_old_method_versions_and_organization_are_available_to_workbench(tmp_path):
    from test_library import bundle
    old_bundle = bundle(tmp_path, 'old', 'a')
    new_bundle = bundle(tmp_path, 'new', 'b')
    register_bundle(old_bundle)
    register_bundle(new_bundle)
    hashes = [sha256(old_bundle), sha256(new_bundle)]
    app = create_app(tmp_path / 'state', token='legacy-compatibility-test', start_worker=False)
    with TestClient(app, headers=HEADERS) as c:
        rows = c.get('/api/bundles').json()
        assert len(rows) == 2
        old_id = entry_id(read_json(old_bundle))
        assert c.put(f'/api/bundles/{old_id}/organization', json={
            'title': 'Previous version', 'collection': 'Preserved', 'tags': ['old'],
            'archived': False, 'favorite': True,
        }).status_code == 200
        p, s = project(c)
        selected = c.post(f'/api/projects/{p}/calls', json={
            'session_id': s, 'request_id': 'compatibility-select-01', 'tool': 'method_select',
            'arguments': {'entry_id': old_id},
        }).json()
        assert selected['status'] == 'passed'
        pinned = selected['result']
        method, selected_bundle = app.state.workbench.method(p, {'id': pinned['id'], 'version': pinned['version']})
        assert method['body']['bundle_sha256'] == hashes[0]
        assert selected_bundle['entry_id'] == old_id
        assert [sha256(old_bundle), sha256(new_bundle)] == hashes
        assert len(c.get('/api/bundles').json()) == 2
