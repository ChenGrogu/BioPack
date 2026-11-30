import copy
import json
import pytest
from biopack.common import BioPackError
from biopack.hardware import bundle_requirements, nvidia_required
from biopack.execution import runtime_command, helper_command


def request():
    return {'execution': {'cpus':2,'memory_mb':4096,'seed':17,'timeout_seconds':180,'network':False}}


@pytest.mark.parametrize('runtime',['docker','apptainer','singularity'])
@pytest.mark.parametrize('device',['cpu','gpu'])
def test_transport_is_explicit_without_changing_request(tmp_path,runtime,device):
    req=request();before=copy.deepcopy(req)
    image=tmp_path/'image.sif';image.touch()
    hardware=bundle_requirements({'environment':{'requires_gpu':device=='gpu'}},{'device':device})
    cmd=runtime_command(runtime,str(image),tmp_path,tmp_path/'out',tmp_path/'work',tmp_path/'cache',req,'method','hash','reqhash',hardware)
    flag='--gpus' if runtime=='docker' else '--nv'
    assert (flag in cmd)==(device=='gpu') and req==before
    assert '--privileged' not in cmd
    assert ('--read-only' if runtime=='docker' else '--cleanenv') in cmd
    if runtime=='docker':
        assert cmd[cmd.index('--network')+1]=='none'
        assert cmd[cmd.index('--user')+1]=='65532:65532'
        limits=json.loads(next(x.split('=',1)[1] for x in cmd if x.startswith('BIOPACK_ENFORCED_RESOURCES=')))
        if device=='gpu':assert limits['gpu_memory_limit_mb'] is None
    else:
        assert '/inputs:ro' in ' '.join(cmd)


@pytest.mark.parametrize('runtime',['apptainer','singularity'])
def test_nested_gpu_reaches_both_outer_and_inner_runtime(tmp_path,runtime):
    req=request();hardware=bundle_requirements({}, {'device':'gpu'})
    cmd=helper_command(runtime,'helper',tmp_path/'image.sif',tmp_path,tmp_path/'out',req,'method','hash','reqhash',hardware)
    assert cmd.count('--gpus')==1 and cmd[cmd.index('--gpus')+1]=='all'
    assert cmd.count('--nv')==1 and cmd.index('--nv')>cmd.index('helper')
    assert '--privileged' not in cmd and '/inputs:/inputs:ro' in cmd
    assert cmd[-7:]==['/sif/image.sif','biotool','run','--request','/run/request.json','--output','/outputs']


@pytest.mark.parametrize('value',[{},[],{'accelerator':'amd'},{'accelerator':'nvidia','gpu_selection':'0;rm'},{'accelerator':'none','gpu_selection':'all'}])
def test_invalid_hardware_never_falls_back_to_cpu(value):
    with pytest.raises(BioPackError) as exc:nvidia_required(value)
    assert exc.value.code=='E_HARDWARE'


def test_cpu_target_cannot_hide_required_gpu():
    with pytest.raises(BioPackError):bundle_requirements({'environment':{'requires_gpu':True}},{'device':'cpu'})
    with pytest.raises(BioPackError):bundle_requirements({}, {'device':'unknown'})
    assert not nvidia_required(None)


def test_generated_bundle_retains_hardware(tmp_path):
    from biopack.packaging.generator import make_context
    cap=dict(capability_id='fixture',source_ids=[],contract_id='cell_qc/rna_counts@1.0.0',entrypoint='original',required_assets=[],evidence=[],environment={'requires_gpu':True})
    gen=dict(adapter_python='def run(*args): raise RuntimeError("fixture")',supporting_files=[],pip_requirements=[],install_commands=[],apt_packages=[])
    record=make_context(tmp_path/'ctx',cap,gen,{'sources':[]},'fixture-base',{'device':'gpu'})
    saved=json.loads((tmp_path/'ctx/tools/registry.json').read_text())['tools'][0]
    assert saved['runtime_requirements']==record['runtime_requirements']
    assert nvidia_required(saved['runtime_requirements'])
