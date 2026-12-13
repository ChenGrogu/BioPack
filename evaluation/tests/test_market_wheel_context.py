import io
import tarfile
import pytest
from biopack.market.install import context_tar,write_context


def test_local_version_wheel_keeps_bytes_and_valid_filename(tmp_path):
    name='flash_attn-2.7.2.post1+cu12torch2.2cxx11abiFALSE-cp310-cp310-linux_x86_64.whl'
    original=tmp_path/'download.whl';original.write_bytes(b'pinned upstream wheel bytes')
    archive=tmp_path/'context.tar';write_context({'Dockerfile':'FROM scratch',name:original},archive)
    with tarfile.open(archive) as tar:
        assert tar.getnames()[0]=='Dockerfile'
        assert tar.extractfile(name).read()==original.read_bytes()
    with tarfile.open(fileobj=io.BytesIO(context_tar({name:original.read_bytes()}))) as tar:
        assert tar.extractfile(name).read()==original.read_bytes()


@pytest.mark.parametrize('name',['../package.whl','folder/package.whl','C:\\package.whl','package.whl\nRUN command'])
def test_wheel_names_cannot_escape_context(tmp_path,name):
    with pytest.raises(ValueError):context_tar({name:b'bytes'})
    with pytest.raises(ValueError):write_context({name:b'bytes'},tmp_path/'context.tar')
