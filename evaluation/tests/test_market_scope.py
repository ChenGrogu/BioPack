import hashlib
import json
from pathlib import Path

import pytest

from biopack.market import gpu, install, scope
from biopack.market.oci import Store, digest, read_json, write_json


@pytest.fixture
def campaign(tmp_path):
    rows = []
    for mid, package in [('a', 'shared'), ('b', 'shared'), ('c', 'model'), ('d', 'other')]:
        row = {'method_id': mid, 'method_name': mid, 'domains': ['scrna'], 'category': 'test'}
        rows.append(row)
        write_json(tmp_path / 'source-audit-04' / 'sources' / mid / 'resolution.json', {
            'method_id': mid, 'name': mid, 'package': package, 'selected_version': '1.0',
            'installer': 'pypi', 'status': 'ready', 'catalogue_record': row,
            'requirements': ['torch'] if mid in ('c', 'd') else [],
        })
    write_json(tmp_path / 'catalogue.json', {'methods': rows})
    full = install.plan(tmp_path)
    groups = {x['identity']['package']: x for x in full['software']}
    spec = {'schema_version': 1, 'name': 'example', 'target_images': 2,
            'catalogue_sha256': digest(tmp_path / 'catalogue.json'), 'targets': [
                {'software_id': groups[pkg]['software_id'], 'devices': [device],
                 'methods': [{'method_id': mid, 'name': mid}]}
                for mid, pkg, device in [('b', 'shared', 'cpu'), ('c', 'model', 'gpu')]]}
    write_json(tmp_path / 'build-scope.json', spec)
    return tmp_path, groups, spec


def test_plan_excludes_unselected_alias_and_preserves_inventory(campaign):
    root, _, spec = campaign
    previous = digest(root / 'install-plan.json')
    selected = install.plan(root)
    assert [x['source']['method_id'] for x in selected['software']] == ['b', 'c']
    assert [m['method_id'] for x in selected['software'] for m in x['methods']] == ['b', 'c']
    assert [x['source']['method_id'] for x in gpu.plan(root)['software_candidates']] == ['c']
    assert digest(root / 'install-plan.json') == previous
    assert read_json(root / 'selected-plan.json')['build_scope'] == scope.summary(spec)
    (root / 'build-scope.json').unlink()
    with pytest.raises(ValueError, match='previously restricted'):
        install.plan(root)


@pytest.mark.parametrize('change', ['duplicate', 'device', 'count', 'catalogue', 'identity', 'source'])
def test_invalid_selection_fails_closed(campaign, change):
    root, _, spec = campaign
    first = spec['targets'][0]
    if change == 'duplicate':
        first['methods'] *= 2
    elif change == 'device':
        first['devices'] = ['cuda']
    elif change == 'count':
        spec['target_images'] += 1
    elif change == 'catalogue':
        spec['catalogue_sha256'] = '0' * 64
    elif change == 'identity':
        first['software_id'] = '0' * 20
    elif change == 'source':
        path = root / 'source-audit-04/sources/b/resolution.json'
        write_json(path, {**read_json(path), 'selected_version': '2.0'})
    write_json(root / 'build-scope.json', spec)
    with pytest.raises(ValueError):
        install.plan(root)
    assert not (root / 'selected-plan.json').exists()


def test_direct_and_parallel_builds_obey_device_and_stop(campaign, monkeypatch):
    root, groups, _ = campaign
    selected = install.plan(root)['software']
    for item in [groups['model'], groups['other']]:
        with pytest.raises(ValueError, match='outside'):
            install.install_one(root, item, 'base')
    with pytest.raises(ValueError, match='Source no longer'):
        install.install_one(root, {**selected[0], 'source': {**selected[0]['source'],
                                                          'selected_version': '2.0'}}, 'base')
    (root / 'STOP').touch()
    with pytest.raises(RuntimeError, match='stopped'):
        install.install_one(root, selected[0], 'base')
    assert not (root / 'installations').exists()
    (root / 'STOP').unlink()
    seen = []
    def capture(root, software, base, **kwargs):
        seen.append(software['source']['method_id'])
        return {'attempt': 'test', 'status': 'unit-test'}
    monkeypatch.setattr(install, 'install_one', capture)
    install.batch_parallel(root, {'3.11': 'base'}, 1, software=selected + [groups['other']])
    assert seen == ['b']


def test_skip_only_receipted_same_device_and_require_content(campaign):
    root, groups, spec = campaign
    item = groups['model']
    key = item['software_id']
    store = Store(root / 'oci-store')
    image = 'sha256:' + hashlib.sha256(b'x').hexdigest()
    store.blob(image).write_bytes(b'x')
    receipt = {'status': 'passed', 'reference': 'test', 'provenance': {'image_id': image},
               'blobs': {image: 1}}
    write_json(store.receipt_path('test'), receipt)
    path = root / 'installations' / (key + '--old') / '001/attempt.json'
    record = {'status': 'installation_checked', 'installation': 'passed', 'oci': 'passed',
              'offline_probe': 'passed', 'image_id': image, 'software_id': key,
              'gpu_requested': True, 'started': 1, 'oci_receipt': receipt}
    write_json(path, record)
    assert scope.remaining(root, [item], 'gpu')
    write_json(path, {**record, 'gpu_execution': 'passed'})
    assert scope.existing(root, key, 'cpu') is None
    assert not scope.remaining(root, [item], 'gpu')
    assert scope.progress(root, spec)['pending_images'] == 1
    assert install.install_one(root, item, 'base', variant='new', gpu=True)['image_id'] == image
    store.blob(image).unlink()
    with pytest.raises(ValueError, match='missing or truncated'):
        scope.remaining(root, [item], 'gpu')


def test_curated_image_total():
    config = Path(__file__).parents[2] / 'examples/method-market/selected-100.json'
    spec = json.loads(config.read_text(encoding='utf8'))
    assert scope.summary(spec) == {'name': spec['name'], 'methods': 100, 'software': 90,
                                   'cpu_images': 85, 'gpu_images': 15, 'target_images': 100}
    assert len({m['method_id'] for t in spec['targets'] for m in t['methods']}) == 100
