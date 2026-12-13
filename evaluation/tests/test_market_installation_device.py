import pytest
from biopack.market.install import require_installation_device,batch_parallel


def test_cuda_only_sources_do_not_enter_cpu_builds(tmp_path,monkeypatch):
    def unexpected(*args,**kwargs):raise AssertionError('CPU build submitted for a CUDA-only source')
    monkeypatch.setattr('biopack.market.install.install_one',unexpected)
    row={'software_id':'gpu-method','source':{'installer':'python_script','installation_devices':['gpu']},'methods':[]}
    result=batch_parallel(tmp_path,{},1,software=[row])
    assert result['eligible']==0
    assert result['deferred'][0]['reason']=='Reviewed source has no CPU installation variant'
    require_installation_device(row['source'],'gpu')


@pytest.mark.parametrize('value',[[],None,'gpu',['cuda']])
def test_invalid_device_declarations_are_not_silently_accepted(value):
    with pytest.raises(ValueError):require_installation_device({'installation_devices':value},'cpu')


def test_misspelled_gpu_declaration_cannot_silently_allow_cpu():
    with pytest.raises(ValueError,match='installation_modes'):
        require_installation_device({'installation_modes':['gpu']},'cpu')
