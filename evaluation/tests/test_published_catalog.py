import csv
from collections import Counter
import hashlib
from importlib.resources import files
import json
import re

import pytest

from scripts.import_published_images import FIELDS, build_catalog


def test_bundled_image_catalog():
    images = json.loads(files('biopack.market').joinpath('published.json').read_bytes())
    assert Counter(r['device'] for r in images) == {'CPU': 79, 'GPU': 13}
    assert len({r['repository'] for r in images}) == 83
    assert len({r['digest'] for r in images}) == len({r['id'] for r in images}) == 92
    for image in images:
        assert re.fullmatch(r'sha256:[0-9a-f]{64}', image['digest'])
        assert image['repository'] == 'chengrogu/biopack-' + image['package'].lower()
        assert image['size_bytes'] > 0
        assert image['description'] and image['domains']
    by_id = {r['id']: r for r in images}
    assert by_id['cutadapt']['digest'] == 'sha256:21dd6143fe216bfd3737ca00bb33d436a3e33207e0df796278be7f329fa3d25e'
    assert by_id['cutadapt']['size_bytes'] == 235030179
    assert by_id['scvi-tools']['repository'] == by_id['scvi-tools-gpu']['repository']
    assert by_id['scprinter']['external_resources'] == by_id['scprinter-gpu']['external_resources'] == 17
    held = {'get_model', 'homer', 'meme', 'rmats', 'scATAnno', 'scenicplus', 'scJoint'}
    assert not held.intersection(r['package'] for r in images)


@pytest.fixture
def publication(tmp_path):
    blobs = tmp_path / 'blobs/sha256'
    blobs.mkdir(parents=True)

    def metadata(obj):
        content = json.dumps(obj).encode()
        sha = hashlib.sha256(content).hexdigest()
        (blobs / sha).write_bytes(content)
        return {'digest': 'sha256:' + sha, 'size': len(content)}

    layer = {'digest': 'sha256:' + 'a' * 64, 'size': 123}
    manifest = metadata({'config': {'digest': 'sha256:' + 'b' * 64, 'size': 17},
                         'layers': [layer, layer]})
    manifest['platform'] = {'os': 'linux', 'architecture': 'amd64'}
    index = metadata({'manifests': [{'platform': {'os': 'unknown'}}, manifest]})
    index['annotations'] = {
        'org.opencontainers.image.title': 'Scanpy | PAGA | DPT',
        'org.opencontainers.image.version': '1.13.0', 'org.biopack.device': 'cpu',
        'org.opencontainers.image.ref.name': 'scanpy-cpu-example',
    }
    (tmp_path / 'index.json').write_text(json.dumps({'manifests': [index]}), encoding='utf-8')
    values = ['Scanpy / PAGA / DPT', 'scanpy', '1.13.0', 'CPU', '已发布',
              'https://hub.docker.com/r/chengrogu/biopack-scanpy', '1.13.0-cpu-r1',
              'docker pull chengrogu/biopack-scanpy:1.13.0-cpu-r1',
              'docker pull chengrogu/biopack-scanpy@' + index['digest'],
              index['digest'], '0', 'https://github.com/scverse/scanpy', '']
    return dict(zip(FIELDS, values, strict=True))


def _import(tmp_path, *rows):
    path = tmp_path / 'publish.csv'
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return build_catalog(path, tmp_path)


def test_only_published_distinct_layers_and_combined_methods(tmp_path, publication):
    [image] = _import(tmp_path, {'发布状态': '暂缓发布'}, publication)
    assert image['size_bytes'] == 140
    assert image['name'] == 'Scanpy / PAGA / DPT'
    assert image['id'] == 'scanpy'
    assert image['domains'] == ['scrna']
    assert '下载命令' not in image


@pytest.mark.parametrize('field,value', [
    ('发布状态', '未核实'), ('设备', 'GPU (CUDA 12.1)'), ('标签', 'latest'),
    ('仓库与使用说明', 'https://hub.docker.com/r/other/biopack-scanpy'),
    ('下载命令', 'docker pull chengrogu/biopack-scanpy:1.13.0-cpu-r1 && echo injected'),
    ('按摘要下载', 'docker pull chengrogu/biopack-scanpy@sha256:' + '0' * 64),
    ('上游项目', 'https://user:secret@github.com/scverse/scanpy'),
    ('版本或提交', '1.13.1'), ('软件包', '../scanpy'), ('方法', 'Other'),
])
def test_reject_inconsistent_publication(tmp_path, publication, field, value):
    with pytest.raises(ValueError):
        _import(tmp_path, {**publication, field: value})


def test_reject_ambiguous_or_corrupt_catalog(tmp_path, publication):
    with pytest.raises(ValueError, match='Duplicate'):
        _import(tmp_path, publication, publication)
    blob = tmp_path / 'blobs/sha256' / publication['本地 OCI SHA256'][7:]
    blob.write_bytes(blob.read_bytes().replace(b'amd64', b'arm64'))
    with pytest.raises(ValueError, match='OCI metadata'):
        _import(tmp_path, publication)
