"""Image catalogue and archive lifecycle through the authenticated Studio API.

No registry or Docker engine is contacted. The payload is deliberately not a real image.
"""
import hashlib
import json
import os
from pathlib import Path
import socket
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from biopack.web import market, remote, targets
from biopack.web.app import create_app


API = '/api/market'
ITEM = API + '/cutadapt'
ARCHIVE = b'test archive'
CONFIG = 'sha256:' + 'a'*64
MANIFEST = 'sha256:' + 'b'*64


def studio(root, *, token='owner', enable_targets=True):
    app = create_app(root/'state', token=token, start_worker=False,
                     workspace_root=root, enable_targets=enable_targets)
    return TestClient(app, headers={'Authorization': 'Bearer ' + token})


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """No DNS, runtime commands or registry calls unless explicitly simulated below."""
    guards = []
    for obj, name in [(socket, 'getaddrinfo'), (market.process, 'run'), (market.pull, 'download')]:
        guard = Mock(side_effect=AssertionError('unexpected ' + name))
        monkeypatch.setattr(obj, name, guard)
        guards.append(guard)
    monkeypatch.setattr(market.shutil, 'disk_usage', lambda p: SimpleNamespace(free=2**40))
    yield
    for guard in guards:
        guard.assert_not_called()


def fake_download(image, prefix, path, progress):
    path.write_bytes(ARCHIVE)
    progress(len(ARCHIVE), len(ARCHIVE))
    return {'bytes': len(ARCHIVE), 'sha256': hashlib.sha256(ARCHIVE).hexdigest(),
            'config_digest': CONFIG, 'manifest_digest': MANIFEST}


def current(client):
    data = client.get(API + '/status').json()['settings']
    return {k: data[k] for k in ('directory', 'prefix')}


def start(client, settings, action='download'):
    response = client.post(ITEM + '/' + action, json=settings)
    assert response.status_code == 202, response.text
    assert response.json()['status'] == 'queued'
    return response.json()['id']


def finished(client, status):
    deadline = time.monotonic() + 5
    while client.app.state.market.busy():
        assert time.monotonic() < deadline, 'market worker did not finish'
        time.sleep(.01)
    job = client.get(API + '/status').json()['jobs']['cutadapt']
    assert job['status'] == status, job
    return job


def test_catalogue_is_offline_authenticated_and_never_installs_images(tmp_path):
    with studio(tmp_path) as client:
        for route in (API, API + '/status'):
            assert client.get(route, headers={'Authorization': ''}).status_code == 401
        assert client.post(ITEM + '/download', headers={'Origin': 'https://elsewhere.test'}).status_code == 403
        data = client.get(API).json()
        assert len({i['id'] for i in data['images']}) == len(data['images']) == 92
        assert all(i['digest'].startswith('sha256:') for i in data['images'])
        assert data['jobs'] == {} and 'images' not in client.get(API + '/status').json()
        assert set(data['settings']['mirrors']) >= {'dockerproxy.net', 'docker.1panel.live'}
        settings = current(client)
        assert settings == {'prefix': '', 'directory': str(tmp_path.resolve()/'images')}
        assert client.post(API + '/unpublished/download', json=settings).status_code == 404
        for bad in ({}, {'prefix': ''}, {**settings, 'repository': 'example/other'},
                    {**settings, 'digest': CONFIG}, {**settings, 'prefix': 7}):
            for route in (ITEM + '/download', ITEM + '/import'):
                assert client.post(route, json=bad).status_code == 422
            assert client.put(API + '/settings', json=bad).status_code == 422
        assert not (tmp_path/'images').exists()
        assert client.get('/api/methods').json() == []


def test_invalid_directories_and_prefixes_never_replace_saved_preferences(tmp_path):
    occupied = tmp_path/'existing-file'
    occupied.write_bytes(b'keep')
    with studio(tmp_path) as client:
        prior = current(client)
        paths = ['relative', str(tmp_path.anchor), str(tmp_path/'a'/'..'/'b'),
                 str(occupied), r'\\server\share\archive', str(tmp_path/'bad\x00name')]
        if os.name == 'nt':
            paths.extend([str(tmp_path/'CON'), str(tmp_path/'bad:stream')])
        for path in paths:
            assert client.put(API + '/settings', json={**prior, 'directory': path}).status_code == 422
        for prefix in ('http://example.org', 'https://user:private@mirror.test',
                       '127.0.0.1', 'mirror.test/../../hub', 'mirror.test?key=private'):
            response = client.put(API + '/settings', json={**prior, 'prefix': prefix})
            assert response.status_code == 422 and 'private' not in response.text
        assert current(client) == prior
        assert occupied.read_bytes() == b'keep' and not (tmp_path/'b').exists()


def test_recheck_replaced_directory_before_any_transfer(tmp_path):
    folder = tmp_path.resolve()/'images'
    with studio(tmp_path) as client:
        settings = current(client)
        assert client.put(API + '/settings', json=settings).is_success
        # Simulate an external change between saving preferences and pressing Download.
        folder.rename(tmp_path/'moved')
        folder.write_bytes(b'keep')
        for action in ('download', 'import'):
            assert client.post(ITEM + '/' + action, json=settings).status_code == 422
        assert folder.read_bytes() == b'keep'
        fresh = {**settings, 'directory': str(tmp_path.resolve()/'new')}
        assert client.put(API + '/settings', json=fresh).is_success
        assert current(client) == fresh


def test_download_preferences_receipts_and_restart(tmp_path, monkeypatch):
    download = Mock(side_effect=fake_download)
    monkeypatch.setattr(market.pull, 'download', download)
    directory = tmp_path.resolve()/'自选 镜像'
    settings = {'directory': str(directory), 'prefix': 'mirror.test:8443/docker.io'}
    with studio(tmp_path) as client:
        old = current(client)
        assert client.put(API + '/settings', json={**settings, 'prefix': 'https://MIRROR.test:8443/docker.io/'}).is_success
        assert current(client) == settings
        assert client.post(ITEM + '/download', json=old).status_code == 409
        assert client.post(ITEM + '/import', json=settings).status_code == 409
        request_id = start(client, settings)
        job = finished(client, 'downloaded')
        archive = Path(job['path'])
        assert archive.parent == directory and archive.name.endswith('.oci.tar')
        assert job['saved'] and archive.read_bytes() == ARCHIVE
        assert job['sha256'] == hashlib.sha256(ARCHIVE).hexdigest()
        image, prefix, staging, _ = download.call_args.args
        assert image['id'] == 'cutadapt' and prefix == settings['prefix']
        assert staging.parent.parent == directory and not staging.parent.exists()
        assert client.post(ITEM + '/download', json=settings).status_code == 409
        assert client.get('/api/methods').json() == []
        assert client.put(API + '/settings', json={'directory': '', 'prefix': ''}).is_success
        assert current(client) == old and not client.get(API + '/status').json()['jobs']
        assert client.put(API + '/settings', json=settings).is_success
        with client.app.state.store.connect() as db:
            db.execute('INSERT INTO market_attempts VALUES (?,?,?,?,?,?,?)',
                       ('abandoned', time.time(), str(directory), image['digest'], 'import', 'queued', '{}'))
    with studio(tmp_path) as reopened:
        assert current(reopened) == settings
        assert finished(reopened, 'downloaded')['path'] == str(archive)
        with reopened.app.state.store.connect() as db:
            statuses = dict(db.execute('SELECT id,status FROM market_attempts'))
        assert statuses == {request_id: 'downloaded', 'abandoned': 'interrupted'}
        archive.write_bytes(b'changed')
        assert not reopened.get(API + '/status').json()['jobs']
        assert reopened.post(ITEM + '/import', json=settings).status_code == 409
        assert reopened.post(ITEM + '/download', json=settings).status_code == 409
        assert archive.read_bytes() == b'changed'
        download.assert_called_once()


def test_cancel_preserves_settings_and_blocks_concurrent_download(tmp_path, monkeypatch):
    ready, release = threading.Event(), threading.Event()

    def stalled(image, prefix, path, progress):
        progress(1, 10)
        ready.set()
        assert release.wait(5)
        return fake_download(image, prefix, path, progress)

    monkeypatch.setattr(market.pull, 'download', stalled)
    with studio(tmp_path) as client:
        settings = current(client)
        start(client, settings)
        try:
            assert ready.wait(5)
            job = client.get(API + '/status').json()['jobs']['cutadapt']
            assert (job['received'], job['total'], job['saved']) == (1, 10, False)
            assert client.post(ITEM + '/download', json=settings).status_code == 409
            assert client.put(API + '/settings', json={**settings, 'prefix': 'dockerproxy.net'}).status_code == 409
            assert client.post(ITEM + '/cancel').json()['status'] == 'cancelling'
        finally:
            release.set()
        assert not finished(client, 'cancelled')['saved']
        assert current(client) == settings and not list((tmp_path/'images').iterdir())
        assert client.post(ITEM + '/cancel').status_code == 409
        monkeypatch.setattr(market.pull, 'download', fake_download)
        start(client, settings)
        assert finished(client, 'downloaded')['saved']


@pytest.mark.parametrize('reason', ['space', 'partial', 'collision', 'exception'])
def test_failure_never_publishes_partial_or_replaces_existing_file(tmp_path, monkeypatch, reason):
    with studio(tmp_path) as client:
        settings = current(client)
        folder = Path(settings['directory'])
        target = market.archive_path(folder, client.app.state.market.images['cutadapt'])

        def interrupted(image, prefix, path, progress):
            result = fake_download(image, prefix, path, progress)
            if reason == 'exception':
                raise RuntimeError('private diagnostics')
            if reason == 'collision':
                target.write_bytes(b'unrelated data')
            if reason == 'partial':
                result['bytes'] += 1
            return result

        if reason == 'space':
            monkeypatch.setattr(market.shutil, 'disk_usage', lambda p: SimpleNamespace(free=1))
        else:
            monkeypatch.setattr(market.pull, 'download', interrupted)
        start(client, settings)
        job = finished(client, 'failed')
        assert not job['saved'] and job['message'] and 'private diagnostics' not in job['message']
        assert list(folder.iterdir()) == ([target] if reason == 'collision' else [])
        if reason == 'collision':
            assert target.read_bytes() == b'unrelated data'
        assert client.post(ITEM + '/import', json=settings).status_code == 409


@pytest.mark.parametrize('case, status, operations', [
    ('corrupt', 'failed', []),
    ('conflict', 'failed', ['ls', 'inspect']),
    ('existing', 'imported', ['ls', 'inspect']),
    ('load', 'imported', ['ls', 'load', 'inspect']),
    ('mismatch', 'failed', ['ls', 'load', 'inspect']),
])
def test_explicit_import_rechecks_sha_and_docker_identity(tmp_path, monkeypatch, case, status, operations):
    monkeypatch.setattr(market.pull, 'download', fake_download)
    calls = []

    def docker(argv, **kwargs):
        calls.append(argv)
        if argv[2] == 'load':
            assert kwargs['stdin'].tell() == 0
            assert kwargs['stdin'].read() == path.read_bytes()
        if argv[2] == 'ls':
            output = 'present' if case in ('conflict', 'existing') else ''
        else:
            digest = CONFIG if case in ('existing', 'load') else 'sha256:' + '0'*64
            output = json.dumps([{'Id': digest}])
        return SimpleNamespace(returncode=0, stdout=output)

    monkeypatch.setattr(market.process, 'run', docker)
    with studio(tmp_path) as client:
        settings = current(client)
        start(client, settings)
        path = Path(finished(client, 'downloaded')['path'])
        assert not calls
        if case == 'corrupt':
            # Even an archive which still matches both cheap snapshot checks must be hashed.
            stat = path.stat()
            path.write_bytes(b'x' * stat.st_size)
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        start(client, settings, 'import')
        job = finished(client, status)
        methods = client.get('/api/methods').json()
        expected = ['cutadapt'] if status == 'imported' else []
        assert [i['id'] for m in methods for i in m['base_images']] == expected
        assert client.get(API + '/status').json()['imports'] == expected
        if case == 'corrupt':
            assert not job['saved']
        assert [argv[2] for argv in calls] == operations
        assert all(argv[:2] == ['docker', 'image'] for argv in calls)
        if 'load' in operations:
            assert calls[1] == ['docker', 'image', 'load']


def test_market_ssh_routes_are_isolated_and_fail_closed(tmp_path, monkeypatch):
    """In-process ASGI peer simulates the destination behind an SSH tunnel."""
    class Tunnel:
        token = 'peer-only'
        url = 'http://127.0.0.1:12345'
        connected = True

        def alive(self):
            return self.connected

        def close(self):
            self.connected = False

    tunnel = Tunnel()
    monkeypatch.setattr(targets, 'check', lambda service: service.alive())
    monkeypatch.setattr(targets, 'deploy_wheel', lambda: tmp_path/'unused.whl')
    monkeypatch.setattr(remote, 'connect_remote', lambda *args: tunnel)
    monkeypatch.setattr(market.pull, 'download', fake_download)
    peer = tmp_path/'peer'
    with studio(peer, token=tunnel.token, enable_targets=False) as child, studio(tmp_path/'local') as client:
        factory = httpx.AsyncClient
        monkeypatch.setattr(httpx, 'AsyncClient',
                            lambda **kw: factory(transport=httpx.ASGITransport(app=child.app), **kw))
        local = current(client)
        response = client.post('/api/targets', json={'mode': 'ssh', 'host': 'demo@lab', 'root': '/work/biopack'})
        assert response.status_code == 200, response.text
        route = '/api/targets/' + response.json()['id'] + '/market'
        snapshot = client.get(route)
        assert snapshot.json()['settings']['directory'] == str(peer.resolve()/'images')
        assert tunnel.token not in snapshot.text
        settings = {'directory': str(peer.resolve()/'chosen'), 'prefix': 'dockerproxy.net'}
        assert client.put(route + '/settings', json=settings).is_success
        assert client.post(route + '/cutadapt/download', json=settings).status_code == 202
        assert Path(finished(child, 'downloaded')['path']).parent == peer.resolve()/'chosen'
        assert client.get(route + '/status').json()['jobs']['cutadapt']['saved']
        monkeypatch.setattr(market, 'docker_import', lambda *args: None)
        assert client.post(route + '/cutadapt/import', json=settings).status_code == 202
        finished(child, 'imported')
        methods_route = route.removesuffix('market') + 'methods'
        assert client.get(methods_route).json()[0]['base_images'][0]['id'] == 'cutadapt'
        assert client.get('/api/methods').json() == []
        tunnel.close()
        assert client.get(methods_route).status_code == 503
        assert client.get(route + '/status').status_code == 503
        assert client.put(route + '/settings', json=settings).status_code == 503
        for action in ('download', 'import', 'cancel'):
            assert client.post(route + '/cutadapt/' + action, json=local).status_code == 503
        assert current(client) == local and not Path(local['directory']).exists()
        assert not client.get(API + '/status').json()['jobs']
