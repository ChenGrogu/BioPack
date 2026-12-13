import copy
import json
from pathlib import Path
import pytest
from biopack.common import BioPackError,sha256,write_json
from biopack.packaging.sources import safe_url,snapshot_tree,resolve_sources
from biopack.packaging.planner import validate_evidence,environment_plan
from biopack.packaging.generator import verify_generation,prepare_assets
from biopack.packaging.model import Model
from biopack.packaging.controller import package

@pytest.mark.parametrize('url',['http://example.org/x','file:///etc/passwd','https://user:secret@example.org/x'])
def test_unsafe_source_url(url):
    with pytest.raises(BioPackError): safe_url(url)

def test_snapshot_does_not_execute_or_include_credentials(tmp_path):
    source=tmp_path/'source'; source.mkdir(); out=tmp_path/'out'; out.mkdir()
    (source/'method.py').write_text('raise RuntimeError("never import")')
    (source/'.env').write_text('SECRET=value'); (source/'credentials.json').write_text('{}')
    (source/'model-credentials').mkdir();(source/'model-credentials/key.json').write_text('{"private":"fixture"}')
    (source/'connection.json').write_text('{"token":"fixture"}')
    files=snapshot_tree(source,out)
    assert [x['path'] for x in files]==['method.py']
    assert files[0]['sha256']==sha256(source/'method.py')

def test_sources_keep_independent_relationships_and_failures(tmp_path):
    s=tmp_path/'source'; s.mkdir(); (s/'api.py').write_text('def run(x): return x')
    manifest=tmp_path/'sources.yaml'; manifest.write_text('sources:\n  - id: code\n    path: source\n  - id: missing\n    path: absent.pdf\n')
    report,_=resolve_sources(manifest,tmp_path/'resolved')
    assert [s['status'] for s in report['sources']]==['resolved','failed']
    assert report['relationships'][0]['relation']=='unresolved'

def test_quotes_must_exist_in_pinned_source():
    sources=[{'source_id':'x','evidence':[{'file':'api.py','text':'def fit(x): pass'}]}]
    validate_evidence([{'source_id':'x','file':'api.py','quote':'def fit(x)'}],sources)
    with pytest.raises(BioPackError): validate_evidence([{'source_id':'x','file':'api.py','quote':'fake_model'}],sources)

def test_environment_conflicts_produce_separate_images():
    caps=[{'capability_id':str(i),'status':'matched','environment':{'python':v,'pip':['numpy=='+n]}} for i,v,n in [(1,'3.10','1.26.4'),(2,'3.11','2.2.6')]]
    plan=environment_plan(caps)
    assert len(plan['environments'])==2 and len(plan['conflicts'])==1
    assert 'separate images' in plan['conflicts'][0]['resolution']

def generation():
    return {'adapter_python':'def run(request, loaded, output):\n    return {}, []\n','supporting_files':[],'pip_requirements':['scikit-learn==1.6.1'],'apt_packages':[],'install_commands':[],'notes':[],'algorithm_modified':False}

@pytest.mark.parametrize('argv', [[], ['mkdir', '-p', '/opt/library'], ['bash', '-c', 'true'], ['Rscript', '\x00']])
def test_install_feedback_identifies_rejected_command_and_valid_alternative(argv):
    generated = generation()
    generated['install_commands'] = [['R', '--version'], argv]
    with pytest.raises(BioPackError) as exc:
        verify_generation(generated)
    assert exc.value.code == 'E_DEPENDENCIES'
    assert 'install_commands[1]' in str(exc.value)
    assert 'Rscript' in str(exc.value) and 'dir.create' in str(exc.value)


def test_install_directory_can_use_allowed_interpreter():
    generated = generation()
    generated['install_commands'] = [['Rscript', '-e', "dir.create('/opt/library', recursive=TRUE)"]]
    verify_generation(generated)

@pytest.mark.parametrize('mutation',['escape','absolute','unpin','import','formula'])
def test_generated_code_boundaries(mutation):
    g=generation()
    if mutation=='escape': g['supporting_files']=[{'path':'helpers/../../validation.py','content':'x'}]
    elif mutation=='absolute': g['supporting_files']=[{'path':'/tmp/override.py','content':'x'}]
    elif mutation=='unpin': g['pip_requirements']=['numpy>=2']
    elif mutation=='import': g['adapter_python']='import biopack.methods\ndef run(*args): pass'
    else: g['algorithm_modified']=True
    with pytest.raises(BioPackError): verify_generation(g)

def test_model_budget_is_persisted(tmp_path):
    m=Model({'max_calls':0},tmp_path)
    with pytest.raises(BioPackError,match='budget'): m.ask('test',{}, {})
    assert not list(tmp_path.glob('*-test'))

def test_asset_hash_and_path_check(tmp_path):
    (tmp_path/'model.bin').write_bytes(b'corrupt')
    cap={'required_assets':[{'filename':'model.bin','sha256':'0'*64}]}
    with pytest.raises(BioPackError,match='checksum'): prepare_assets(cap,tmp_path)
    cap['required_assets'][0]['filename']='../escape'
    with pytest.raises(BioPackError): prepare_assets(cap,tmp_path)

def test_resume_rejects_changed_manifest_before_model(tmp_path):
    manifest=tmp_path/'sources.yaml'; manifest.write_text('sources: []')
    out=tmp_path/'job'; out.mkdir(); write_json(out/'state.json',{'manifest_sha256':'wrong','frozen_contracts_sha256':'wrong'})
    with pytest.raises(BioPackError): package(manifest,out,resume=True)

def test_workflow_rejects_cycles_and_missing_nodes():
    from biopack.workflow import order_nodes
    with pytest.raises(BioPackError): order_nodes([{'id':'a','connections':{'matrix':{'from':'b'}}}])
    with pytest.raises(BioPackError): order_nodes([{'id':'a','connections':{'matrix':{'from':'b'}}},{'id':'b','connections':{'matrix':{'from':'a'}}}])
    assert [n['id'] for n in order_nodes([{'id':'b','connections':{'matrix':{'from':'a'}}},{'id':'a'}])]==['a','b']

def test_native_helper_uses_readonly_sif_and_no_privileged(tmp_path):
    from biopack.execution import helper_command
    req={'execution':{'cpus':1,'memory_mb':2048}}
    command=helper_command('apptainer','helper','image.sif',tmp_path,tmp_path/'out',req,'method','checksum','requesthash')
    assert '--privileged' not in command and '--unsquash' in command and 'no-new-privileges' in command


def test_singularity_helper_forces_sandbox_without_probing_broken_fuse(tmp_path):
    from biopack.execution import helper_command
    req={'execution':{'cpus':1,'memory_mb':2048}}
    command=helper_command('singularity','helper','image.sif',tmp_path,tmp_path/'out',req,'method','checksum','requesthash')
    assert '--tmp-sandbox' in command and '--unsquash' not in command
    assert '--privileged' not in command and '--network' in command
    assert 'type=volume,target=/var/tmp' in command and 'SINGULARITY_TMPDIR=/var/tmp' in command
    assert '--network' in command and command[command.index('--network')+1]=='none'
    assert command[-6:]==['biotool','run','--request','/run/request.json','--output','/outputs']
    assert any('target=/sif/image.sif,readonly' in x for x in command)

def test_dependency_plan_cannot_silently_change_versions():
    g=generation(); cap={'environment':{'pip':['scikit-learn==1.5.0']}}
    with pytest.raises(BioPackError): verify_generation(g,cap)

def test_registration_is_user_writable_and_does_not_import_generated_code(tmp_path,monkeypatch):
    from biopack.registry import register_bundle
    from biopack.common import tools_registry
    monkeypatch.setenv('BIOPACK_BUNDLE_REGISTRY',str(tmp_path/'registry.json'))
    path=tmp_path/'bundle.json'; write_json(path,{'tool':{'tool_id':'test-generated-only','contract_id':'cell_clustering/embedding_partition@1.0.0','adapter':'nonexistent_module:run'},'validation':{'interface_and_execution':'passed'}})
    assert register_bundle(path)['status']=='passed'
    assert any(t['tool_id']=='test-generated-only' for t in tools_registry())
    record=json.loads(path.read_text()); record['validation']['interface_and_execution']='failed'; write_json(path,record)
    with pytest.raises(BioPackError): register_bundle(path)
