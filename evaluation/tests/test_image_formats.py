import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from pydantic import ValidationError

from biopack import process
from biopack.common import BioPackError, sha256
from biopack.packaging import controller, image_build, native_environment
from biopack.packaging.generator import make_context
from biopack.web.app import Submission, bundle_files
from biopack.web.remote import _payload
from evaluation.tests.test_shared_images import caps, generated


def native_input(tmp_path):
    root = tmp_path / 'source'
    root.mkdir()
    (root / 'example.py').write_text('print("example")')
    env = dict(
        id='example',
        source_ids=['code'],
        base_image='python:3.11-slim',
        python_version='3.11',
        apt_packages=[],
        pip_requirements=[],
        pip_sources=[],
        install_commands=[],
        probe_commands=[['python', '--version']],
        workflows=[],
        limitations=[],
    )
    report = {
        'sources': [
            dict(
                source_id='code',
                source_dir=str(root),
                files=[dict(path='example.py', sha256=sha256(root / 'example.py'))],
            )
        ]
    }
    return env, report


def test_no_docker_for_native_sif(tmp_path, monkeypatch):
    env, report = native_input(tmp_path)
    monkeypatch.setattr(process, 'runtime_available', lambda n: n if n == 'singularity' else None)

    def forbidden(*a, **kw):
        pytest.fail('Unexpected Docker command')

    monkeypatch.setattr(process, 'check_output', forbidden)
    monkeypatch.setattr(process, 'run', forbidden)
    calls = []

    def simulate(argv, log, timeout, *, cwd=None):
        assert argv[0] == 'singularity'
        calls.append(argv)
        if argv[1] == 'build':
            assert cwd == tmp_path / 'out' and argv[-1] == 'Apptainer.def'
            (cwd / 'image.sif').write_bytes(b'test fixture')
        if log.name == 'sif-inventory.json':
            log.write_text('{}')
        return {'returncode': 0}

    monkeypatch.setattr(controller, 'process', simulate)
    out = tmp_path / 'out'
    receipt = native_environment.build_environment(env, report, out, {'image_format': 'sif'})
    assert receipt['status'] == 'passed', receipt
    assert receipt['scientific_analysis']['status'] == 'not_run'
    assert receipt['installation']['runtime'] == 'singularity'
    assert receipt['artifacts']['docker_archive']['status'] == 'not_run'
    assert receipt['artifacts']['sif']['sha256'] == sha256(out / 'image.sif')
    assert not list(out.rglob('Dockerfile')) and not list(out.rglob('*.tar'))
    with ZipFile(out / 'build-context.zip') as z:
        assert z.read('Apptainer.def') == (out / 'Apptainer.def').read_bytes()
        assert 'context/sources/code/example.py' in z.namelist()
        assert 'image.sif' not in z.namelist()
    assert all('--cleanenv' in a and '--net' in a for a in calls if a[1] == 'exec')


def test_native_unavailable_before_source_or_model(tmp_path, monkeypatch):
    monkeypatch.setattr(process, 'runtime_available', lambda n: None)
    monkeypatch.setattr(process, 'desktop_docker', lambda: pytest.fail('Docker preflight'))
    config = tmp_path / 'agent.yaml'
    config.write_text('image_format: sif\n')
    with pytest.raises(BioPackError, match='Apptainer'):
        controller.package(tmp_path / 'missing.yaml', tmp_path / 'job', config_file=config)
    with pytest.raises(BioPackError, match='Apptainer'):
        native_environment.package_native(tmp_path / 'missing.yaml', tmp_path / 'native', 'test', config)


def test_standard_sif_context_and_safe_argv(tmp_path):
    context = tmp_path / 'context'
    cap = caps()[0]
    recipe = generated()[cap['capability_id']]
    recipe['install_commands'] = [['python', '-c', "print('a')\n%setup\n{{value}}"]]
    make_context(context, cap, recipe, {'sources': []}, 'python:3.11-slim', {}, sif=True)
    text = (tmp_path / 'Apptainer.def').read_text()
    assert '%files' in text and '%post' in text and 'docker-archive' not in text
    assert '\n%setup' not in text and '{{' not in text
    assert (context / 'requirements.lock').is_file()
    assert not (context / 'Dockerfile').exists()


def test_docker_only_skips_converter_and_receipts_are_scoped(tmp_path, monkeypatch):
    ctx = tmp_path / 'context'
    ctx.mkdir()
    (ctx / 'Dockerfile').write_text('FROM frozen-base:1\nRUN true\n')
    (ctx / 'app').write_text('code')
    (tmp_path / 'agent.yaml').write_text('secret')
    monkeypatch.setattr(process, 'runtime_available', lambda *_: pytest.fail('converter lookup'))
    monkeypatch.setattr(controller, 'export_docker_archive', lambda *a: {'status': 'passed'})
    result = controller.convert_sif('test', tmp_path, {'image_format': 'docker'})
    assert image_build.delivered(result, 'docker') and not image_build.delivered(result, 'both')
    (ctx / 'context-manifest.json').write_text(json.dumps({f.name: sha256(f) for f in ctx.iterdir()}))
    files = image_build.recipes(ctx, tmp_path, 'docker', 'original:1', 'sha256:123')
    assert set(files) == {'Dockerfile', 'build-context.zip'}
    assert (tmp_path / 'Dockerfile').read_bytes() == (ctx / 'Dockerfile').read_bytes()
    with ZipFile(tmp_path / 'build-context.zip') as z:
        assert set(z.namelist()) == {
            'BUILD.txt',
            'context/app',
            'context/context-manifest.json',
            'Dockerfile',
        }
    assert not (tmp_path / 'Apptainer.def').exists()
    (ctx / 'connection.json').write_text('sensitive')
    with pytest.raises(BioPackError, match='context changed'):
        image_build.recipes(ctx, tmp_path, 'docker', 'original:1', 'sha256:123')


def test_combined_recipe_and_downloads(tmp_path, monkeypatch):
    from biopack.web import library

    monkeypatch.setattr(library, 'examples', lambda *a: [])
    ctx = tmp_path / 'context'
    ctx.mkdir()
    (ctx / 'Dockerfile').write_text('FROM frozen:1\n')
    (tmp_path / 'bundle.json').write_text('{}')
    (ctx / 'context-manifest.json').write_text(json.dumps({'Dockerfile': sha256(ctx / 'Dockerfile')}))
    files = image_build.recipes(ctx, tmp_path, 'both', 'parent', 'sha256:test')
    assert set(files) == {'Dockerfile', 'Apptainer.def', 'build-context.zip'}
    assert set(files) <= {p.name for p in bundle_files(tmp_path / 'bundle.json')}
    assert (tmp_path / 'Apptainer.def').read_text().endswith('From: image.docker.tar\n')


def test_sif_empty_build_is_not_success(tmp_path, monkeypatch):
    monkeypatch.setattr(controller, 'process', lambda *a, **kw: {'returncode': 0})
    with pytest.raises(BioPackError, match='without producing'):
        image_build.build_sif('apptainer', tmp_path, 10)


def test_target_field_and_ssh_request(tmp_path):
    with pytest.raises(ValidationError):
        Submission(mode='package', image_format='guess')
    wheel = tmp_path / 'biopack_rna_atac-1-py3-none-any.whl'
    wheel.write_bytes(b'placeholder')
    blob = _payload('/tmp/workspace', wheel, sif_only=True)
    size, rest = blob.split(b'\n', 1)
    assert json.loads(rest[int(size) :].split(b'\n', 1)[0])['sif_only'] is True


def test_standard_flow_selects_sif_and_never_docker(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from biopack import method_docs
    from biopack.common import read_json
    from evaluation.tests.test_environment_reuse import TARGET, cap, report

    manifest = tmp_path / 'sources.yaml'
    manifest.write_text('sources: []')
    config = tmp_path / 'config.yaml'
    config.write_text('image_format: sif\nregister: false\n')
    request = tmp_path / 'request.json'
    request.write_text('{}')
    candidate = {**cap(), 'status': 'matched', 'name': 'QC'}
    recipe = next(iter(generated().values()))
    recipe['pip_requirements'] = ['scanpy==1.9.1']
    monkeypatch.setattr(controller, 'Model', lambda *a: SimpleNamespace(usage={}))
    monkeypatch.setattr(controller, 'resolve_sources', lambda *a: (report(), {'target': TARGET}))
    monkeypatch.setattr(controller, 'select_evidence', lambda m, s, g: s)
    monkeypatch.setattr(controller, 'discover', lambda *a: {'capabilities': [candidate]})
    monkeypatch.setattr(controller, 'test_requests', lambda *a: [request])
    monkeypatch.setattr(controller, 'frozen_hash', lambda: 'frozen')
    monkeypatch.setattr(method_docs, 'write_manual', lambda *a: None)
    monkeypatch.setattr(controller, 'generate', lambda *a: recipe)
    monkeypatch.setattr(process, 'runtime_available', lambda n: n if n == 'apptainer' else None)
    monkeypatch.setattr(process, 'check_output', lambda *a, **kw: pytest.fail('unexpected Docker lookup'))
    monkeypatch.setattr(process, 'run', lambda *a, **kw: pytest.fail('unexpected Docker call'))

    def simulate(argv, log, timeout, *, cwd=None):
        assert argv[0] == 'apptainer'
        if argv[1] == 'build':
            (cwd / 'image.sif').write_bytes(b'simulated')
        if log.suffix == '.json':
            log.write_text('{}')
        return {'returncode': 0}

    def simulate_test(tool, request, output, runtime, image, **kwargs):
        assert runtime == 'apptainer' and Path(image).read_bytes() == b'simulated'
        return {'status': 'passed'}

    monkeypatch.setattr(controller, 'process', simulate)
    monkeypatch.setattr(controller, 'run', simulate_test)
    state = controller.package(manifest, tmp_path / 'out', 'test', config)
    item = state['capabilities']['new_qc']
    assert state['delivery_status'] == 'passed', item.get('error', state.get('error'))
    path = tmp_path / 'out' / item['bundle']
    data = read_json(path)
    assert data['validation']['docker'] == 'not_run' and data['validation']['apptainer'] == 'passed'
    assert data['image_id'].startswith('sif:')
    paths = {f['path'] for f in read_json(path.parent / 'delivery.json')['files']}
    assert {'Apptainer.def', 'image.sif', 'build-context.zip'} <= paths
    assert not paths.intersection({'image.docker.tar', 'Dockerfile'})
