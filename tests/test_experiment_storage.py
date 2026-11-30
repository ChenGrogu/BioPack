import json
from pathlib import Path

import pytest

from biopack.common import BioPackError, sha256, write_json
from evaluation import experiment_storage as storage


def fixture(tmp_path):
    source = tmp_path / 'original.tsv'
    source.write_bytes(b'original measured input')
    request = tmp_path / 'request.json'
    write_json(request, dict(inputs=dict(matrix=dict(path=source.name, sha256=sha256(source)))))
    root = tmp_path / 'runtime-jobs'
    job = root / ('a' * 32)
    (job / 'inputs').mkdir(parents=True)
    (job / 'run').mkdir()
    (job / 'work').mkdir()
    (job / 'work/debug.txt').write_text('preserve failed analysis debug file')
    (job / 'inputs/matrix.tsv').write_bytes(source.read_bytes())
    (job / 'run/original-request.json').write_bytes(request.read_bytes())
    return root, job, request, source


def test_release_only_verified_input_copy(tmp_path, monkeypatch):
    root, job, request, source = fixture(tmp_path)
    monkeypatch.setattr(storage, 'active_mounts', lambda: [])
    r = storage.release(root, job, request)
    assert r['status'] == 'passed_regenerable_copies_released'
    assert source.exists() and request.exists() and (job / 'work/debug.txt').exists()
    assert (job / 'run/original-request.json').exists()
    assert not (job / 'inputs/matrix.tsv').exists()


@pytest.mark.parametrize('changed', ['source', 'copy', 'request'])
def test_retain_changed_or_wrong_job_inputs(tmp_path, monkeypatch, changed):
    root, job, request, source = fixture(tmp_path)
    target = {'source': source, 'copy': job / 'inputs/matrix.tsv', 'request': job / 'run/original-request.json'}[changed]
    target.write_bytes(b'changed')
    monkeypatch.setattr(storage, 'active_mounts', lambda: [])
    with pytest.raises(BioPackError): storage.release(root, job, request)
    assert (job / 'inputs/matrix.tsv').exists() and source.exists()


def test_active_mount_prevents_cleanup(tmp_path):
    root, job, request, source = fixture(tmp_path)
    with pytest.raises(BioPackError, match='running container'):
        storage.plan_release(root, job, request, [job.resolve().as_posix()])
    assert (job / 'inputs/matrix.tsv').exists()


def test_outside_job_root_refused(tmp_path):
    root, job, request, source = fixture(tmp_path)
    with pytest.raises(BioPackError, match='immediate scheduler'):
        storage.plan_release(tmp_path / 'other-root', job, request, [])
    assert (job / 'inputs/matrix.tsv').exists()


def test_source_inside_job_root_refused(tmp_path):
    root, job, request, source = fixture(tmp_path)
    request.write_text(json.dumps(dict(inputs=dict(matrix=dict(path=str(job / 'inputs/matrix.tsv'), sha256=sha256(source))))))
    (job / 'run/original-request.json').write_bytes(request.read_bytes())
    with pytest.raises(BioPackError, match='retained outside'):
        storage.plan_release(root, job, request, [])
    assert (job / 'inputs/matrix.tsv').exists()
