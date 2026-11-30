"""Isolated controller fault injection; no container/scientific evidence."""
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest
from biopack.common import BioPackError


def load(name):
    import importlib
    return importlib.import_module({'execution': 'biopack.execution', 'runtime_evidence': 'biopack.runtime_evidence', 'feedback': 'biopack.packaging.feedback', 'r_versions': 'biopack.packaging.r_versions', 'environments': 'biopack.packaging.environments', 'source_identity': 'biopack.method_docs', 'method_library': 'biopack.web.method_library'}[name])


@pytest.fixture
def executor(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, 'biopack.runtime_evidence', load('runtime_evidence'))
    module = load('execution')
    monkeypatch.setenv('BIOPACK_JOB_ROOT', str(tmp_path / 'jobs'))
    monkeypatch.setenv('BIOPACK_RUNTIME_CONFIG', str(tmp_path / 'no-runtime.json'))
    monkeypatch.delenv('BIOPACK_WSL_DISTRO', raising=False)
    monkeypatch.setattr(module, 'validate_inputs', lambda *a: ({}, {}))
    monkeypatch.setattr(module, 'validate_output', lambda *a: None)
    monkeypatch.setattr(module.subprocess, 'runtime_available', lambda *a: 'docker')
    monkeypatch.setattr(module.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=0, stdout='sha256:fixture'))
    return module


@pytest.mark.parametrize('mode,exit_code,expected,code', [
    ('passed', 0, 'passed', None),
    ('passed', 17, 'failed', 'E_EXECUTION'),
    ('failed', 9, 'failed', 'E_NATIVE'),
    ('missing', 125, 'failed', 'E_RUNTIME_HOST'),
    ('missing', 127, 'failed', 'E_EXECUTION'),
    ('malformed', 0, 'failed', 'E_OUTPUT'),
    ('bad_provenance', 0, 'failed', 'E_OUTPUT'),
    ('invalid_output', 0, 'failed', 'E_OUTPUT'),
    ('unknown_status', 0, 'failed', 'E_OUTPUT'),
])
def test_finished_runtime_keeps_raw_evidence(executor, monkeypatch, tmp_path, mode, exit_code, expected, code):
    output = tmp_path / 'out'
    result_bytes = None if mode == 'missing' else b'{broken' if mode == 'malformed' else json.dumps({
        'status': 'failed' if mode == 'failed' else 'mystery' if mode == 'unknown_status' else 'passed',
        'outputs': {'core': {'path': 'core.tsv'}},
        'errors': [{'code': 'E_NATIVE', 'message': 'original exit 42'}] if mode == 'failed' else []}).encode()
    provenance_bytes = b'[]' if mode == 'bad_provenance' else b'{"native_process_returncode": 42}'
    class Process:
        def __init__(self, command, stdout, **kwargs):
            stdout.write('owned runtime log\n')
            if result_bytes is not None:
                (output / 'result.json').write_bytes(result_bytes)
                (output / 'provenance.json').write_bytes(provenance_bytes)
        def wait(self, **kwargs): return exit_code
    monkeypatch.setattr(executor.subprocess, 'Popen', Process)
    if mode == 'invalid_output':
        def invalid(*args): raise BioPackError('E_OUTPUT', 'independent output rejection')
        monkeypatch.setattr(executor, 'validate_output', invalid)
    request = tmp_path / 'request.json'
    cid = 'cell_qc/rna_counts@1.0.0'
    request.write_text(json.dumps({'contract_id': cid, 'inputs': {}, 'parameters': {},
                                  'execution': {'cpus': 1, 'memory_mb': 512, 'timeout_seconds': 10}}))
    result = executor.run('fixture', request, output, 'docker', 'fixture:image', tool_record={'contract_id': cid, 'assets': []})
    assert result['status'] == expected
    assert result['runtime_process_returncode'] == exit_code
    assert json.loads((output / 'provenance.json').read_text())['runtime_process_returncode'] == exit_code
    if expected == 'failed':
        assert result['errors'][0]['code'] == code
        assert result['outputs'] == {}
        raw = result['original_runtime_reports']
        if result_bytes is not None:
            assert (output / raw['result.json']['path']).read_bytes() == result_bytes
            assert (output / raw['provenance.json']['path']).read_bytes() == provenance_bytes
        else:
            assert raw['result.json']['status'] == 'absent'
        assert (output / raw['runtime.log']['path']).read_text() == 'owned runtime log\n'


def test_environment_r_spelling_equivalence_keeps_recipe_guard(monkeypatch):
    monkeypatch.setitem(sys.modules, 'biopack.packaging.r_versions', load('r_versions'))
    env = load('environments')
    record = {'image_id': 'sha256:test', 'bindings': [], 'inventory': {
        'r_packages': {'Matrix': '1.6-5', 'Seurat': '4.3.0.1'}}}
    result = env.compare(record, {'r_packages': ['Matrix==1.6.5']})
    assert result['status'] == 'compatible_environment'
    assert '1.6-5' in result['matched'][0] and '1.6.5' in result['matched'][0]
    assert env.compare(record, {'r_packages': ['Seurat==4.3.0']})['status'] == 'incompatible'
    assert env.compare(record, {'r_packages': ['Matrix==1.6.5'], 'recipe_sha256': 'unverified'})['status'] == 'incomplete'
