import json

import pytest

from biopack.market.install import python_recipe
from biopack.market.probe_support import WHEEL_ENTRYPOINTS


@pytest.mark.parametrize('change', ['version', 'digest', 'file', 'package', None])
def test_offline_wheel_entrypoint_proof_is_release_specific(change):
    value = next(iter(WHEEL_ENTRYPOINTS))
    item = {'filename': 'tangram_sc-1.0.4-py3-none-any.whl', 'digests': {'sha256': value}}
    source = {'installer': 'pypi', 'package': 'tangram-sc', 'selected_version': '1.0.4',
              'distribution_files': [item]}
    if change == 'version':
        source['selected_version'] = '1.0.5'
    elif change == 'digest':
        item['digests']['sha256'] = '0' * 64
    elif change == 'file':
        item['filename'] = 'tangram.tar.gz'
    elif change == 'package':
        source['package'] = 'different'
    files = python_recipe({'source': source}, 'test')
    compile(files['probe.py'], 'probe.py', 'exec')
    assert ('probe-wheel.json' in files) == (change is None)
    assert ('probe-wheel.json' in files['Dockerfile']) == (change is None)
    if change is None:
        evidence = json.loads(files['probe-wheel.json'])
        assert evidence['sha256'] == value
        assert set(evidence['callables']) == {'map_cells_to_space', 'project_genes'}
