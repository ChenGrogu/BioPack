import pytest
from fastapi.testclient import TestClient

from biopack import process
from biopack.common import read_json, sha256, write_json
from biopack.web.app import _runtime_helper, create_app


@pytest.mark.parametrize('override', [None, '  ', 'biopack/frozen-sif-helper:local'])
def test_sif_fallback_is_server_scoped(monkeypatch, override):
    monkeypatch.setattr(process, 'runtime_available', lambda name: None)
    monkeypatch.delenv('BIOPACK_SINGULARITY_HELPER', raising=False)
    monkeypatch.delenv('BIOPACK_APPTAINER_HELPER', raising=False)
    if override is not None:
        monkeypatch.setenv('BIOPACK_SINGULARITY_HELPER', override)
    assert _runtime_helper('singularity') == ((override or '').strip() or 'biopack/singularity-helper:4.6.0')
    assert _runtime_helper('docker') is None
    assert _runtime_helper('apptainer') == 'biopack/sif-builder:1.5.5'
    monkeypatch.setenv('BIOPACK_APPTAINER_HELPER', ' local/apptainer:pinned ')
    assert _runtime_helper('apptainer') == 'local/apptainer:pinned'
    assert _runtime_helper('singularity') == ((override or '').strip() or 'biopack/singularity-helper:4.6.0')
    monkeypatch.setattr(process, 'runtime_available', lambda name: name)
    assert _runtime_helper('apptainer') is None
    assert _runtime_helper('singularity') is None


def test_workflow_records_server_helper_and_rejects_client_override(tmp_path, monkeypatch):
    manifest = tmp_path / 'workflow.json'
    registry = tmp_path / 'registry.json'
    write_json(manifest, {'nodes': []})
    write_json(registry, {'workflows': [{
        'id': 'example', 'name': 'Example', 'scope': 'test', 'nodes': [],
        'manifest': str(manifest), 'manifest_sha256': sha256(manifest),
        'delivery_files': [], 'validation': {},
    }]})
    monkeypatch.setenv('BIOPACK_WORKFLOW_REGISTRY', str(registry))
    monkeypatch.setattr(process, 'runtime_available', lambda name: None)
    monkeypatch.setenv('BIOPACK_SINGULARITY_HELPER', 'local/helper:test')
    app = create_app(tmp_path, token='fixture', start_worker=False)
    with TestClient(app, headers={'Authorization': 'Bearer fixture'}) as client:
        payload = dict(mode='workflow', workflow_id='example', runtime='singularity')
        assert client.post('/api/jobs', json={**payload, 'runtime_helper': 'other'}).status_code == 422
        response = client.post('/api/jobs', json=payload)
        assert response.status_code == 201
        monkeypatch.setenv('BIOPACK_SINGULARITY_HELPER', 'local/helper:changed')
        record = read_json(tmp_path / 'jobs' / response.json()['id'] / 'job.json')
        assert record['runtime_helper'] == 'local/helper:test'
