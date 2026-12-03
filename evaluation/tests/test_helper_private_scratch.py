import json
from pathlib import Path
import pytest
from biopack.execution import helper_command

@pytest.mark.parametrize('runtime',['apptainer','singularity'])
@pytest.mark.parametrize('memory,expected',[(512,512),(4096,4096),(24576,8192)])
def test_private_scratch_reaches_contained_runtime_without_losing_limits(tmp_path,runtime,memory,expected):
    req={'execution':{'cpus':2,'memory_mb':memory,'seed':17,'timeout_seconds':180,'network':False}}
    cmd=helper_command(runtime,'sha256:'+'a'*64,str(tmp_path/'image.sif'),tmp_path/'job',tmp_path/'output',req,'tool','image','request')
    assert cmd[cmd.index('--tmpfs')+1]==f'/tmp:rw,exec,size={expected}m'
    binds=[cmd[i+1] for i,x in enumerate(cmd) if x=='--bind']
    assert '/tmp:/tmp:rw' in binds
    assert all(x in binds for x in ['/inputs:/inputs:ro','/assets:/assets:ro','/run:/run:ro'])
    assert cmd[cmd.index('--memory')+1]==str(memory)+'m'
    assert cmd[cmd.index('--network')+1]=='none'
    assert cmd[cmd.index('--user')+1]=='65532:65532'
    assert '--privileged' not in cmd
    limits=next(x.split('=',1)[1] for x in cmd if x.startswith('BIOPACK_ENFORCED_RESOURCES='))
    assert json.loads(limits)['helper_private_tmpfs_mb']==expected
    forwarded=('APPTAINERENV_' if runtime=='apptainer' else 'SINGULARITYENV_')+'BIOPACK_ENFORCED_RESOURCES='+limits
    assert forwarded in cmd

@pytest.mark.parametrize('runtime', ['apptainer', 'singularity'])
def test_unpack_is_disposable_disk_outside_contained_scratch(tmp_path, runtime):
    req = {'execution': {'cpus': 1, 'memory_mb': 1024, 'seed': 17, 'timeout_seconds': 60, 'network': False}}
    helper = 'sha256:' + 'f' * 64
    cmd = helper_command(runtime, helper, tmp_path/'image.sif', tmp_path/'job',
                         tmp_path/'output', req, 'tool', 'image', 'request')
    outer, inner = cmd[:cmd.index(helper)], cmd[cmd.index(helper)+1:]
    mounts = [outer[i+1] for i, token in enumerate(outer) if token == '--mount']
    assert [m for m in mounts if m.startswith('type=volume')] == ['type=volume,target=/var/tmp']
    assert '--rm' in outer and '--read-only' in outer
    assert outer[outer.index('--memory')+1] == '1024m'
    assert outer[outer.index('--cpus')+1] == '1'
    assert outer[outer.index('--tmpfs')+1] == '/tmp:rw,exec,size=1024m'
    assert 'TMPDIR=/var/tmp' in outer and runtime.upper() + '_TMPDIR=/var/tmp' in outer
    assert not any('/var/tmp' in t for t in inner)
    assert not any('ENV_TMPDIR=/var/tmp' in t for t in outer)
    assert '/tmp:/tmp:rw' in inner
    limits = next(t.split('=', 1)[1] for t in outer if t.startswith('BIOPACK_ENFORCED_RESOURCES='))
    assert json.loads(limits)['helper_unpack_storage'] == 'anonymous_volume'
