"""Only successful workspace imports belong in the display library."""
import time
import uuid

from biopack.common import read_json, sha256, write_json
from biopack.registry import register_bundle
from biopack.web import method_library
from evaluation.tests.test_library import bundle, library
from evaluation.tests.test_studio_market import studio


def record(app, key, action='import', status='imported'):
    """Recreate the persisted R10.3 receipt without contacting Docker or a registry."""
    market = app.state.market
    digest = market.images[key]['digest'] if key else 'sha256:' + '0' * 64
    with app.state.store.connect() as db:
        db.execute('INSERT INTO market_attempts (id,created,directory,digest,action,status,details) '
                   'VALUES (?,?,?,?,?,?,?)', (uuid.uuid4().hex, time.time(), market.settings['directory'],
                                               digest, action, status, '{"prefix":""}'))


def test_import_history_survives_folder_change_restart_and_is_workspace_scoped(tmp_path):
    root = tmp_path / 'local'
    with studio(root) as client:
        app = client.app
        record(app, 'cutadapt', 'download', 'downloaded')
        record(app, 'amulet', status='failed')
        record(app, 'archr', status='queued')
        record(app, None)
        assert client.get('/api/methods').json() == []
        record(app, 'cutadapt')
        record(app, 'cutadapt')
        method, = client.get('/api/methods').json()
        image, = method['base_images']
        expected = app.state.market.images['cutadapt']
        for field in ('id', 'device', 'repository', 'tag', 'digest'):
            assert image[field] == expected[field]
        assert method['capabilities'] == []
        assert method_library.inventory(app.state.store) == []
        assert client.get('/api/bundles').json() == []
        settings = {'directory': str(tmp_path.resolve() / 'new'), 'prefix': ''}
        assert client.put('/api/market/settings', json=settings).is_success
    with studio(root) as client:
        restored, = client.get('/api/methods').json()
        assert restored['method_id'] == method['method_id']
        assert [i['id'] for i in restored['base_images']] == ['cutadapt']
    with studio(tmp_path / 'remote') as client:
        assert client.get('/api/methods').json() == []


def test_cpu_and_gpu_under_one_method_without_synthetic_workflows(library):
    client, app, _, _ = library
    for key in ('scvi-tools', 'scvi-tools-gpu', 'scvi-tools'):
        record(app, key)
    method, = client.get('/api/methods').json()
    assert sorted(i['device'] for i in method['base_images']) == ['CPU', 'GPU']
    assert method['capabilities'] == []
    assert not method_library.inventory(app.state.store)
    guide = client.get('/api/methods/' + method['method_id'] + '/guide').json()['markdown']
    assert 'run.py' not in guide
    assert all(i['tag'] in guide for i in method['base_images'])
    assert client.put('/api/methods/' + method['method_id'] + '/organization',
                      json={'preferred_tool': 'nonexistent'}).status_code == 422


def test_catalogue_groups_only_matching_upstreams(library):
    client, app, _, _ = library
    for item in app.state.market.images:
        record(app, item)
    methods = client.get('/api/methods').json()
    assert len(methods) == 83
    assert sum(len(m['base_images']) for m in methods) == 92
    assert all(len({item['repository'] for item in m['base_images']}) == 1 for m in methods)
    assert any(m['identity'] == 'https://github.com/rglab/mast' for m in methods)


def test_import_preserves_delivery_and_preference_for_normalized_source(library):
    client, app, root, _ = library
    path = bundle(root)
    data = read_json(path)
    data['tool']['source'] = {'url': 'https://github.com/MARCELM/Cutadapt.git'}
    write_json(path, data)
    register_bundle(path)
    frozen = sha256(path)
    before, = client.get('/api/methods').json()
    key = before['method_id']
    assert client.put(f'/api/methods/{key}/organization', json={'title': 'Custom title'}).is_success
    record(app, 'cutadapt')
    after, = client.get('/api/methods').json()
    assert after['method_id'] == key
    assert after['organization']['title'] == 'Custom title'
    assert [i['id'] for i in after['base_images']] == ['cutadapt']
    assert after['capabilities'] == before['capabilities']
    assert sha256(path) == frozen
