import socket
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
import yaml
from fastapi.testclient import TestClient
from starlette.routing import Mount

from biopack.common import BioPackError, write_json
from biopack.packaging import codex_desktop
from biopack.packaging.model import Model
from biopack.web import codex_relay, core_setup, remote, targets
from biopack.web.app import create_app


def test_desktop_independent_of_path(tmp_path, monkeypatch):
    monkeypatch.setenv('PATH', '')
    binary = tmp_path / 'resources' / 'codex.exe'
    monkeypatch.setattr(codex_desktop, 'installation', lambda: binary)
    assert codex_desktop.probe()['installed'] and not codex_desktop.probe()['available']
    binary.parent.mkdir()
    binary.touch(mode=0o755)
    app = create_app(tmp_path / 'app', token='test', start_worker=False)
    with TestClient(app, headers={'Authorization':'Bearer test'}) as client:
        assert client.get('/api/codex-desktop').json()['available']
        data = {'provider':'codex_desktop'}
        assert client.post('/api/model-settings/test', json=data).json()['status'] == 'not_run'
        for invalid in ({'model':'--help'}, {'api_key':'private'}, {'base_url':'https://example.org'}):
            assert client.put('/api/model-settings', json={**data, **invalid}).status_code == 422
        assert client.put('/api/model-settings', json=data).json()['provider'] == 'codex_desktop'
        assert not app.state.model_settings.snapshot()['credential_id']


@pytest.mark.parametrize('bad', [{'model':'other'}, {'schema':{'$ref':'file:///secret'}}, {'timeout':5000}])
def test_local_engine_rejects_remote_overrides(bad):
    with pytest.raises(BioPackError):
        codex_relay.execute(dict({'model':'', 'system':'test', 'schema':{}, 'timeout':30}, **bad), '')


def test_authenticated_relay_across_workspace_and_worker(tmp_path, monkeypatch):
    server = create_app(tmp_path/'server', token='server', enable_targets=False, start_worker=False)
    codex_relay.install(server)
    server.router.routes.sort(key=lambda route: isinstance(route, Mount))
    gateway = create_app(tmp_path/'client', token='client', start_worker=False)
    calls = []
    def execute(body, model):
        calls.append(body)
        assert set(body) == {'timeout','system','schema','payload','model'}
        return {'result':{'ok':True}, 'usage':{'input_tokens':3}}
    monkeypatch.setattr(codex_relay, 'execute', execute)
    monkeypatch.setattr(codex_desktop, 'probe', lambda:dict(available=True, message='ok'))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        url = 'http://127.0.0.1:' + str(sock.getsockname()[1])
        uv = uvicorn.Server(uvicorn.Config(server, log_level='error', access_log=False))
        thread = threading.Thread(target=uv.run, kwargs={'sockets':[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if uv.started:
                    break
                time.sleep(.02)
            assert uv.started
            assert httpx.post(url + '/api/relay/poll', json={}, trust_env=False).status_code == 401
            write_json(tmp_path/'connection.json',dict(kind='biopack-desktop-service',url=url,token='server'))
            monkeypatch.setenv('BIOPACK_CODEX_RELAY_ROOT', str(tmp_path))
            config = {'provider':'codex_desktop','timeout_seconds':12}
            schema = {'type':'object','required':['ok']}
            model = Model(config, tmp_path/'job')
            with pytest.raises(BioPackError, match='回传'):
                model.ask('no_owner', {}, schema)
            with TestClient(gateway, headers={'Authorization':'Bearer client'}) as client:
                service = remote.Remote(url, '/server', 'server', SimpleNamespace(poll=lambda:None))
                gateway.state.targets.services['example'] = service
                path = '/api/targets/example/'
                try:
                    assert client.post(path+'relay/poll',json={}).status_code == 404
                    assert not client.get(path+'codex-desktop').json()['connected']
                    assert client.put(path+'model-settings',json=config).status_code == 200
                    assert client.get(path+'codex-desktop').json()['connected']
                    assert model.ask('test', {'test':1}, schema) == {'ok':True}
                    assert len(calls) == 1 and calls[0]['payload'] == {'test':1}
                    assert model.usage['calls'][-1]['usage'] == {'input_tokens':3}
                    assert client.put(path+'model-settings',json={'provider':'codex'}).status_code == 200
                    assert not client.get(path+'codex-desktop').json()['connected']
                    with pytest.raises(BioPackError, match='回传'):
                        model.ask('disconnected', {}, schema)
                finally:
                    if service.relay:
                        service.relay.close()
                    gateway.state.targets.services.clear()
        finally:
            uv.should_exit = True
            thread.join(5)


def test_offline_local_submission_restores_pinned_tag(tmp_path, monkeypatch):
    tag = 'biopack/core:studio-' + 'a'*32
    info = dict(tag=tag, image_id='sha256:'+'b'*64, core='a'*64)
    app = create_app(tmp_path/'default', token='owner', start_worker=False)
    monkeypatch.setenv('BIOPACK_OFFLINE_SHA256','digest')
    monkeypatch.setattr(targets, 'deploy_wheel', lambda:tmp_path/'app.whl')
    monkeypatch.setattr(remote, 'offline_manifest', lambda wheel:info)
    monkeypatch.setattr(core_setup, 'inspect', lambda name:None)
    body = {'goal':'test','repositories':[{'url':'https://github.com/example/example'}]}
    with TestClient(app, headers={'Authorization':'Bearer owner'}) as client:
        archive = tmp_path/'linux-core.tar'
        archive.write_bytes(b'invalid')
        assert client.post('/api/jobs',json=body).json()['code'] == 'E_CORE_ARCHIVE'
        monkeypatch.setattr(core_setup, 'inspect', lambda name:info['image_id'])
        result = client.post('/api/jobs',json=body)
        assert result.status_code == 201
        folder = tmp_path/'default'/'jobs'/result.json()['id']
        info['index_id'] = 'sha256:'+'d'*64
        monkeypatch.setattr(core_setup, 'inspect', lambda name:info['index_id'])
        assert core_setup.local_core(tmp_path)['image_id'] == info['index_id']
        assert yaml.safe_load((folder/'agent.yaml').read_text(encoding='utf8'))['base_image'] == tag
        monkeypatch.setattr(core_setup, 'inspect', lambda name:'sha256:'+'c'*64)
        assert client.post('/api/jobs',json=body).json()['code'] == 'E_CORE_ARCHIVE'
