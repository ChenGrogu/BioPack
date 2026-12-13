from pathlib import Path
import hashlib
import pytest
from biopack.market.install import python_recipe


def source(tmp_path):
    p=tmp_path/'source.tar.gz';p.write_bytes(b'fixture; recipe generation never executes it')
    return {'installer':'python_github','package':'example','selected_version':'1.2.0',
        'source_repository':'org/example','commit':'a'*40,'source_archive':str(p),
        'source_archive_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
        'archive_version_metadata':{'version':'1.2.0','commit':'a'*40,'evidence':'verified release receipt'}}


def test_release_version_is_scoped_to_source_wheel(tmp_path):
    s=source(tmp_path);f=python_recipe({'source':s},'base:fixed');docker=f['Dockerfile']
    assert 'SETUPTOOLS_SCM_PRETEND_VERSION=1.2.0 python -m pip wheel' in docker
    assert '--no-deps --wheel-dir wheelhouse /opt/biopack-install/source.tar.gz' in docker
    assert 'RUN python -m pip install --no-cache-dir --report install-report.json wheelhouse/*.whl -r requirements.txt' in docker
    assert 'ENV SETUPTOOLS_SCM' not in docker
    assert '/opt/biopack-install/source.tar.gz' not in f['requirements.txt']


@pytest.mark.parametrize('change',[{'version':'1.3.0'},{'commit':'b'*40},{'evidence':''}])
def test_inconsistent_release_metadata_rejected(tmp_path,change):
    s=source(tmp_path);s['archive_version_metadata'].update(change)
    with pytest.raises(ValueError,match='Archive version metadata'):python_recipe({'source':s},'base:fixed')


def test_registry_package_cannot_override_published_version(tmp_path):
    s=source(tmp_path);s['installer']='pypi'
    with pytest.raises(ValueError,match='Archive version metadata'):python_recipe({'source':s},'base:fixed')
