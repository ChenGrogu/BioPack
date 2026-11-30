"""Launcher transport unit tests; these are not container analysis evidence."""
import copy
import json
from types import SimpleNamespace
import pytest
from biopack import standalone
from biopack.common import BioPackError
from biopack.packaging.generator import verify_generation


@pytest.mark.parametrize('runtime',['docker','apptainer','singularity'])
@pytest.mark.parametrize('gpu',[False,True])
def test_main_transports_hardware_without_mutating_request(tmp_path,monkeypatch,runtime,gpu):
    image=tmp_path/'fixture.sif';image.write_bytes(b'unit fixture only')
    bundle=dict(contract_id='fixture/test@1.0.0',image_id='sha256:unit',assets=[],
                tool={'tool_id':'fixture','runtime_requirements':{'accelerator':'nvidia' if gpu else 'none','gpu_selection':'all' if gpu else None}},
                artifacts={'sif':{'path':image.name,'status':'passed','sha256':standalone.digest(image)}})
    bp=tmp_path/'bundle.json';bp.write_text(json.dumps(bundle))
    req={'contract_id':bundle['contract_id'],'inputs':{},'parameters':{},'execution':{'cpus':1,'memory_mb':1024,'seed':17,'timeout_seconds':30}}
    rp=tmp_path/'request.json';rp.write_text(json.dumps(req));before=rp.read_bytes()
    commands=[]
    class StopBeforeExecution(Exception):pass
    def capture(cmd,**kwargs):
        commands.append(cmd);raise StopBeforeExecution()
    monkeypatch.setattr(standalone.subprocess,'run',lambda *a,**k:SimpleNamespace(returncode=0))
    monkeypatch.setattr(standalone.subprocess,'Popen',capture)
    with pytest.raises(StopBeforeExecution):
        standalone.main(['--bundle',str(bp),'--request',str(rp),'--output',str(tmp_path/'out'),'--runtime',runtime])
    command=commands[0]
    assert ('--gpus' in command)==(gpu and runtime=='docker')
    assert ('--nv' in command)==(gpu and runtime!='docker')
    assert '--privileged' not in command and rp.read_bytes()==before
    assert ('--read-only' if runtime=='docker' else '--containall') in command


@pytest.mark.parametrize('value',[{},[],{'accelerator':'amd'},{'accelerator':'nvidia','gpu_selection':'0;evil'},{'accelerator':'none','gpu_selection':'all'}])
def test_invalid_declaration_fails_before_any_runtime(tmp_path,monkeypatch,value):
    p=tmp_path/'bundle.json';p.write_text(json.dumps({'tool':{'runtime_requirements':value}}))
    monkeypatch.setattr(standalone.subprocess,'run',lambda *a,**k:pytest.fail('Must fail before invoking runtime'))
    with pytest.raises(ValueError):
        standalone.main(['--bundle',str(p),'--request','unused','--output',str(tmp_path/'out')])


def test_legacy_cpu_and_new_source_constraints_remain_conservative():
    assert standalone.accelerator_flags({'tool':{}},'docker')==[]
    generated={'adapter_python':'def run(request, loaded, output):\n    raise RuntimeError("unit")',
               'supporting_files':[],'apt_packages':[],'install_commands':[],'notes':[],
               'algorithm_modified':False,'pip_requirements':['squidpy==1.6.5','fsspec==2023.6.0']}
    cap={'environment':{'pip':['squidpy==1.6.5','fsspec<=2023.6,>=2021.11']}}
    verify_generation(generated,cap)
    for pins in (['squidpy==1.6.6','fsspec==2023.6.0'],['squidpy==1.6.5','fsspec==2024.10.0']):
        changed=copy.deepcopy(generated);changed['pip_requirements']=pins
        with pytest.raises(BioPackError):verify_generation(changed,cap)
