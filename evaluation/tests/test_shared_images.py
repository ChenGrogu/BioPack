"""Control-plane checks; actual image runs have separate acceptance receipts."""
import copy
from pathlib import Path
import pytest
from biopack.common import BioPackError, read_json
from biopack.packaging.shared import candidates, merge_generations, make_shared_context
from biopack import process


def test_delivery_resume_refuses_edited_checkpoint_before_runtime(tmp_path,monkeypatch):
    from biopack.common import write_json,sha256
    from biopack.packaging.shared import deliver_checkpoint
    path=tmp_path/'checkpoint.json';write_json(path,{'image_id':'old'})
    state={'shared_delivery_checkpoints':{'group':{'path':path.name,'sha256':sha256(path)}}}
    write_json(path,{'image_id':'replaced'})
    def forbidden(*args,**kwargs):raise AssertionError('Untrusted checkpoint reached runtime')
    monkeypatch.setattr(process,'check_output',forbidden)
    with pytest.raises(BioPackError) as exc:deliver_checkpoint('group',tmp_path,state,{})
    assert exc.value.code=='E_FROZEN'


def caps():
    base={'status':'matched','source_ids':['code'],'environment':{'python':'3.11','pip':['scikit-learn==1.6.1']},
          'execution_plan':{'sha256':'test'},'required_assets':[],'evidence':[],
          'contract_id':'cell_clustering/embedding_partition@1.0.0','entrypoint':'sklearn.cluster.KMeans'}
    return [{**copy.deepcopy(base),'capability_id':key} for key in ('cluster-a','cluster-b')]


def generated():
    base={'adapter_python':'def run(request, loaded, output):\n    raise NotImplementedError\n',
          'supporting_files':[],'pip_requirements':['scikit-learn==1.6.1'],
          'apt_packages':[],'install_commands':[],'notes':[],'algorithm_modified':False}
    return {c['capability_id']:copy.deepcopy(base) for c in caps()}


def test_sharing_requires_same_sources_and_environment():
    rows=caps(); assert len(candidates(rows))==1
    rows[0]['environment']['system_notes']='QC explanation'
    rows[1]['environment']['system_notes']='Normalization explanation'
    assert len(candidates(rows))==1
    rows[1]['source_ids']=['unrelated']; assert not candidates(rows)
    rows=caps();rows[1]['environment']['pip']=['scikit-learn==1.5.0'];assert not candidates(rows)
    rows=caps();rows[1]['execution_plan']=None;assert not candidates(rows)


@pytest.mark.parametrize('conflict',['pin','helper','install'])
def test_shared_generation_refuses_collisions(conflict):
    rows=caps();g=generated();a,b=g.values()
    if conflict=='pin':a['pip_requirements']+=['numpy==2.1.0'];b['pip_requirements']+=['numpy==2.2.6']
    elif conflict=='helper':
        a['supporting_files']=[{'path':'helpers/x.py','content':'a=1'}]
        b['supporting_files']=[{'path':'helpers/x.py','content':'a=2'}]
    else:b['install_commands']=[['python','-m','pip','check']]
    with pytest.raises(BioPackError) as error:merge_generations(rows,g)
    assert error.value.code=='E_SHARED_CONFLICT'


def test_shared_context_preserves_each_adapter_and_registry(tmp_path):
    tmp_path=tmp_path/'context'
    rows=caps();g=generated();g['cluster-b']['adapter_python']+='\n# second method\n'
    records,_=make_shared_context(tmp_path,rows,g,{'sources':[]},'example:fixed',{'device':'cpu'})
    assert len(read_json(tmp_path/'tools/registry.json')['tools'])==2
    assert records['cluster-a']['adapter']=='usage_cluster_a:run'
    assert (tmp_path/'usage_cluster_b.py').read_text()==g['cluster-b']['adapter_python']
    assert 'ENV BIOPACK_TOOL=""' in (tmp_path/'Dockerfile').read_text()
    assert len(read_json(tmp_path/'context-manifest.json')['files'])>10


def test_wsl_argv_translation_has_no_shell(monkeypatch):
    monkeypatch.setattr(process,'wsl_distribution',lambda:'BioPack-Test')
    args=['docker','run','--mount',r'type=bind,source=D:\a b\data,target=/inputs,readonly','image','echo','$(secret)']
    translated=process.command(args)
    assert translated[:6]==['wsl.exe','--distribution','BioPack-Test','--user','biopack','--exec']
    assert 'type=bind,source=/mnt/d/a b/data,target=/inputs,readonly' in translated
    assert translated[-1]=='$(secret)'
    assert process.command(['codex','exec'])==['codex','exec']
    assert process.command(['singularity','build',r'D:\job\image.sif',r'docker-archive://D:\job\image.tar'])[-2:]==['/mnt/d/job/image.sif','docker-archive:///mnt/d/job/image.tar']
    with pytest.raises(ValueError):process._options(['docker','info'],{'shell':True})
    with pytest.raises(ValueError):process.linux_path(r'\\server\share')


def test_native_sif_environment_file_quotes_json(tmp_path):
    import json,shlex
    from biopack.execution import runtime_command
    image=tmp_path/'image.sif';image.write_bytes(b'not an execution fixture')
    runtime_command('singularity',str(image),tmp_path,tmp_path/'out',tmp_path/'work',tmp_path/'cache',
                    {'execution':{'cpus':1,'memory_mb':2048}},'example','sha256:example','requesthash')
    values={}
    for line in (tmp_path/'runtime.env').read_text().splitlines():
        tokens=shlex.split(line);assert len(tokens)==1
        k,_,v=tokens[0].partition('=');values[k]=v
    assert json.loads(values['BIOPACK_ENFORCED_RESOURCES'])['network'] is False
