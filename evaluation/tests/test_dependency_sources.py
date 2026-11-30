import importlib.metadata
import pytest
from biopack.common import BioPackError
from biopack.packaging.dependencies import install_plan,docker_install_lines,verification_code

def test_cpu_build_installs_cpu_variant_before_generic_requirements():
    plan=install_plan(['numpy==2.2.6','torch==2.7.1','pandas==2.2.3'],{'os':'linux','device':'cpu'})
    assert plan['steps'][0]['requirements']==['torch==2.7.1']
    assert plan['steps'][0]['index_url']=='https://download.pytorch.org/whl/cpu'
    assert plan['steps'][1]['requirements']==['numpy==2.2.6','pandas==2.2.3']
    assert 'torch==2.7.1' in docker_install_lines(plan)[0]

def test_explicit_cuda_pin_rejected_for_cpu_target():
    with pytest.raises(BioPackError,match='conflicts with target'):
        install_plan(['torch==2.7.1+cu126'],{'os':'linux','device':'cpu'})
    assert install_plan(['torch==2.7.1+cu126'],{'os':'linux','device':'gpu'})['steps'][0]['id']=='pypi'

def test_variant_checks_reject_later_overwrite_and_gpu_dependencies(monkeypatch):
    code=verification_code(install_plan(['torch==2.7.1'],{'os':'linux','device':'cpu'}))
    monkeypatch.setattr(importlib.metadata,'version',lambda _: '2.7.1+cpu')
    monkeypatch.setattr(importlib.metadata,'distributions',lambda: [])
    exec(code,{})
    monkeypatch.setattr(importlib.metadata,'version',lambda _: '2.7.1+cu126')
    with pytest.raises(AssertionError):exec(code,{})
    monkeypatch.setattr(importlib.metadata,'version',lambda _: '2.7.1+cpu')
    class Distribution:metadata={'Name':'nvidia-cublas-cu12'}
    monkeypatch.setattr(importlib.metadata,'distributions',lambda: [Distribution()])
    with pytest.raises(AssertionError,match='Target-incompatible'):exec(code,{})
def test_archive_ignores_long_rendered_images_but_keeps_method_and_assets(tmp_path,monkeypatch):
    import io,json,tarfile,shutil
    from biopack.packaging import sources
    archive=tmp_path/'fixture.tar.gz'
    contents={'repo/method.py':b'def method(): pass','repo/model.pt':b'asset',
              'repo/tests/'+('x'*180)+'.png':b'image'}
    with tarfile.open(archive,'w:gz') as tar:
        for name,data in contents.items():
            info=tarfile.TarInfo(name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
    def download(url,path,limit):
        if 'api.github' in url:path.write_text(json.dumps({'sha':'a'*40}))
        else:shutil.copyfile(archive,path)
    monkeypatch.setattr(sources,'download',download)
    root=tmp_path/'job';root.mkdir()
    assert sources.archive_checkout('https://github.com/example/code','fixed',root/'source')=='a'*40
    assert (root/'source/method.py').is_file() and (root/'source/model.pt').is_file()
    assert len(json.loads((root/'archive-extraction.json').read_text())['omitted'])==1

