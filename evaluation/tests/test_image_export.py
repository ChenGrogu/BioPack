"""Transport success is not evidence of a deliverable archive."""
import io
import tarfile
import pytest
from biopack.common import BioPackError
from biopack.packaging import controller


@pytest.mark.parametrize('payload,diagnostic,code',[
    (b'',b'','E_EXPORT'),
    (b'not a tar archive',b'','E_EXPORT'),
    (b'',b'write meta.db: read-only file system','E_RUNTIME_HOST'),
])
def test_export_rejects_false_success(tmp_path,monkeypatch,payload,diagnostic,code):
    class Process:
        def __init__(self,args,stdout,stderr):stdout.write(payload);stderr.write(diagnostic)
        def wait(self,timeout):return 0
    monkeypatch.setattr(controller.subprocess,'Popen',Process)
    with pytest.raises(BioPackError) as error:controller.export_docker_archive('sha256:example',tmp_path)
    assert error.value.code==code
    assert not (tmp_path/'image.docker.tar').exists()
    assert len(list(tmp_path.glob('*.partial')))==1


def test_export_preserves_binary_stream_and_separate_diagnostics(tmp_path,monkeypatch):
    # Structural export test only; this minimal tar is never run or registered.
    payload=io.BytesIO()
    with tarfile.open(fileobj=payload,mode='w') as tar:
        content=b'[]';info=tarfile.TarInfo('manifest.json');info.size=len(content);tar.addfile(info,io.BytesIO(content))
    class Process:
        def __init__(self,args,stdout,stderr):
            assert args==['docker','save','sha256:example']
            stdout.write(payload.getvalue());stderr.write(b'host warning')
        def wait(self,timeout):return 0
    monkeypatch.setattr(controller.subprocess,'Popen',Process)
    receipt=controller.export_docker_archive('sha256:example',tmp_path)
    assert receipt['size_bytes']==len(payload.getvalue())
    assert (tmp_path/'image.docker.tar').read_bytes()==payload.getvalue()
