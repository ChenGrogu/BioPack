import pytest

from biopack.market.oci import digest, write_json
from biopack.market.runtime_assets import import_cache, bind_arguments, usage_mount


def test_usage_distinguishes_cache_from_ordinary_assets():
    assert usage_mount({}, {}) == ('', '')
    file = {'name': 'data.bin', 'container_path': '/tmp/.cache/library/data.bin'}
    row = {'runtime_assets': {'files': [file]},
           'import_cache': {'directory': 'library', 'sha256': 'a' * 64}}
    assert usage_mount({}, row) == ('-v "$PWD/assets:/tmp/.cache/library:ro" ', 'a' * 64)
    del row['import_cache']
    src = {'runtime_asset_manifest_sha256': 'b' * 64}
    with pytest.raises(ValueError, match='mount'):
        usage_mount(src, row)
    file['container_path'] = '/assets/data.bin'
    assert usage_mount(src, row) == ('-v "$PWD/assets:/assets:ro" ', 'b' * 64)


@pytest.mark.parametrize('case', ['edited', 'digest', 'directory', 'revision', 'identity', 'other_root', None])
def test_import_cache_is_pinned_and_read_only(tmp_path, case):
    path = tmp_path / 'data.bin'
    path.write_bytes(b'unit test')
    source = {'installer': 'python_github', 'commit': 'a' * 40}
    software = {'software_id': 'c' * 20, 'source': source}
    manifest = tmp_path / 'manifest.json'
    write_json(manifest, {'commit': source['commit'], 'software_id': software['software_id'],
                          'files': [{'name': path.name, 'sha256': digest(path)}]})
    item = {'manifest': str(manifest), 'directory': 'library', 'sha256': digest(manifest)}
    config = {'market_import_caches': {software['software_id']: item}}
    assert import_cache(software, tmp_path, {}) == []
    if case == 'edited':
        path.write_bytes(b'corrupt')
    if case == 'digest':
        item['sha256'] = 'f' * 64
    if case == 'directory':
        item['directory'] = '../other'
    if case == 'revision':
        source['commit'] = 'b' * 40
    if case == 'identity':
        software['software_id'] = 'd' * 20
        config['market_import_caches'][software['software_id']] = item
    if case:
        root = tmp_path / 'other' if case == 'other_root' else tmp_path
        with pytest.raises(ValueError):
            import_cache(software, root, config)
    else:
        assert bind_arguments(import_cache(software, tmp_path, config)) == [
            '-v', str(path.resolve()) + ':/tmp/.cache/library/data.bin:ro']
