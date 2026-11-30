"""Source delivery includes checks without accidentally collecting user state."""
import hashlib
import importlib.util
import json
from pathlib import Path
import zipfile

import pytest


spec=importlib.util.spec_from_file_location('release_builder',Path(__file__).resolve().parents[2]/'scripts/make-release.py')
release=importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def put(root,name,content='example'):
    path=root/name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(content,encoding='utf8')
    return path


def test_source_archive_preserves_tests_and_excludes_controller_state(tmp_path):
    source=tmp_path/'source'
    for name in ('README.md','tests/test_storage.py','evaluation/tests/test_protocol.py','biopack/cli.py'):
        put(source,name)
    for name in ('docs/CONNECTION.JSON','examples/task.db','examples/task.sqlite3-wal',
                 'research/.ENV.local','integrations/.VENV/private.py','docs/.runtime/secret.json',
                 'biopack/_resources/copied.json','docs/model-settings.json'):
        put(source,name,'PRIVATE_SENTINEL')
    out=tmp_path/'delivery'
    receipt=release.build_release(source,out)
    with zipfile.ZipFile(out/receipt['source_archive']) as archive:
        names=set(archive.namelist())
        assert 'BioPack-0.8.1/tests/test_storage.py' in names
        assert 'BioPack-0.8.1/evaluation/tests/test_protocol.py' in names
        assert all(b'PRIVATE_SENTINEL' not in archive.read(name) for name in names)
        manifest=json.loads(archive.read('BioPack-0.8.1/release-manifest.json'))
        assert len(manifest['files'])==4
        for row in manifest['files']:
            assert hashlib.sha256(archive.read('BioPack-0.8.1/'+row['path'])).hexdigest()==row['sha256']
    assert release.digest(out/receipt['source_archive'])==receipt['sha256']


@pytest.mark.parametrize('folder',['docs','evaluation','tests','biopack'])
def test_output_cannot_reenter_collected_source(tmp_path,folder):
    source=tmp_path/'source';source.mkdir()
    with pytest.raises(ValueError,match='outside collected'):
        release.build_release(source,source/folder/'release')
    assert not (source/folder/'release').exists()


def test_existing_release_is_preserved(tmp_path):
    source=tmp_path/'source';put(source,'README.md')
    out=tmp_path/'delivery';receipt=release.build_release(source,out)
    original=(out/receipt['source_archive']).read_bytes()
    with pytest.raises(FileExistsError):release.build_release(source,out)
    assert (out/receipt['source_archive']).read_bytes()==original


def test_release_version_comes_from_project_metadata(tmp_path):
    source=tmp_path/'source'
    put(source,'pyproject.toml','[project]\nversion="0.8.2"\n')
    receipt=release.build_release(source,tmp_path/'delivery')
    assert receipt['source_archive']=='BioPack-0.8.2-source.zip'


def test_linked_parent_is_excluded_without_reading_private_content(tmp_path,monkeypatch):
    source=tmp_path/'source';path=put(source,'docs/linked/secret.json')
    original=Path.is_symlink
    monkeypatch.setattr(Path,'is_symlink',lambda p:p==path.parent or original(p))
    assert release.included(path,source) is False
