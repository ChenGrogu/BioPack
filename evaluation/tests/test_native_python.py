import copy
import json
from types import SimpleNamespace
import pytest
from biopack.common import BioPackError
from biopack.packaging import native_python as n


def inventory():
    return dict(version='1.0.0',image_id='sha256:'+'a'*64,executable='/opt/native/bin/python',python='3.11.18',
                packages={'method':'1.2','numpy':'1.26.4'},scope='Fixture metadata, not a container result')


@pytest.mark.parametrize('path',['relative/python','/opt/../etc/python','/opt/python;echo','/opt/python\n','C:/python.exe'])
def test_native_executable_rejects_unsafe_paths(path):
    with pytest.raises(BioPackError):n.executable_path(path)


@pytest.mark.parametrize('pins',[['missing==1'],['numpy==2.2.6'],['numpy>=1'],['numpy==1.*'],['numpy[extra]==1.26.4'],['numpy==1.26.4;python_version>="3"']])
def test_missing_conflicting_or_underspecified_native_versions_rejected(pins):
    with pytest.raises(BioPackError):n.checked_requirements(pins,inventory())


def test_requirements_remain_bound_to_native_not_bridge():
    with pytest.raises(BioPackError,match='declared distribution pins'):n.bind({'environment':{'pip':[]}},inventory())
    cap={'environment':{'pip':['method==1.2','numpy==1.26.4']}}
    binding=n.bind(cap,inventory())
    bridge,native=n.split_requirements(['method==1.2','numpy==1.26.4','anndata==0.11.4'],binding)
    assert bridge==['anndata==0.11.4'] and native==cap['environment']['pip']
    with pytest.raises(BioPackError,match='omitted'):n.split_requirements(['numpy==1.26.4'],binding)


def test_public_context_excludes_controller_secrets_and_hidden_reference():
    target={'os':'linux','device':'cpu','api_key':'secret','reference':'hidden','model':{'token':'secret'}}
    inv={**inventory(),'credentials':'secret','hidden_reference':'hidden'}
    value=n.public_context('public goal',target,inv)
    assert 'secret' not in json.dumps(value) and 'hidden' not in json.dumps(value)
    assert value['native_python']['executable']=='/opt/native/bin/python'


def test_probe_requires_pinned_image_and_exact_interpreter(monkeypatch):
    commands=[]
    def run(cmd,**kwargs):
        commands.append(cmd)
        return SimpleNamespace(returncode=0,stdout=json.dumps({**inventory(),'executable':'/wrong/python'}),stderr='')
    monkeypatch.setattr(n.process,'run',run)
    with pytest.raises(BioPackError,match='Immutable'):n.probe('image:latest','/opt/native/bin/python')
    assert not commands
    with pytest.raises(BioPackError,match='path differs'):n.probe(inventory()['image_id'],'/opt/native/bin/python')
    cmd=commands[0]
    assert cmd[cmd.index('--network')+1]=='none' and '--read-only' in cmd and '-I' in cmd


def test_generation_receives_execution_protocol_and_public_goal(monkeypatch):
    from evaluation.tests.test_contract_planning import capability,source_report,plan
    from biopack.packaging.generator import generate
    cap=capability();cap.update(environment={'pip':[]},execution_plan=plan(),
        packaging_context=n.public_context('retain native settings',{'os':'linux'},inventory()),native_python_binding=inventory())
    class Capture(Exception):pass
    class Model:
        def ask(self,purpose,payload,schema):
            self.payload=payload;raise Capture()
    model=Model()
    with pytest.raises(Capture):generate(model,cap,source_report())
    assert 'execution' in model.payload['execution_protocol']['properties']
    assert model.payload['packaging_context']['goal']=='retain native settings'
    assert model.payload['packaging_context']['native_python']['executable']=='/opt/native/bin/python'
    assert 'Read this controller-owned file' in model.payload['instruction']
    assert 'The only permitted first arguments are python, python3, pip, Rscript, R, make, cmake' in model.payload['instruction']
    assert 'instead of a standalone mkdir command' in model.payload['instruction']


def test_context_rejects_native_binding_to_other_base(tmp_path,monkeypatch):
    from biopack.packaging.generator import make_context
    from biopack import process
    monkeypatch.setattr(process,'check_output',lambda *a,**kw:json.dumps([{'Id':'sha256:'+'b'*64}]))
    cap=dict(capability_id='fixture',source_ids=[],contract_id='cell_qc/rna_counts@1.0.0',entrypoint='original',required_assets=[],evidence=[],
        native_python_binding={**inventory(),'requirements':['method==1.2']})
    gen=dict(adapter_python='def run(*args): raise RuntimeError("fixture")',supporting_files=[],pip_requirements=['method==1.2'],install_commands=[],apt_packages=[])
    with pytest.raises(BioPackError,match='another base'):make_context(tmp_path/'ctx',cap,gen,{'sources':[]},'tag')


def test_dockerfile_checks_native_pins_and_keeps_bridge_install_separate(tmp_path,monkeypatch):
    from biopack.packaging.generator import make_context
    from biopack import process
    monkeypatch.setattr(process,'check_output',lambda *a,**kw:json.dumps([{'Id':inventory()['image_id']}]))
    monkeypatch.setattr(n,'probe',lambda *a:inventory())
    cap=dict(capability_id='fixture',source_ids=[],contract_id='cell_qc/rna_counts@1.0.0',entrypoint='original',required_assets=[],evidence=[],
        native_python_binding={**inventory(),'requirements':['method==1.2','numpy==1.26.4']})
    gen=dict(adapter_python='def run(*args): raise RuntimeError("fixture")',supporting_files=[],pip_requirements=['method==1.2','numpy==1.26.4','anndata==0.11.4'],install_commands=[],apt_packages=[])
    make_context(tmp_path/'ctx',cap,gen,{'sources':[]},'tag')
    lines=(tmp_path/'ctx/Dockerfile').read_text().splitlines()
    installs=[line for line in lines if '"pip", "--isolated", "install", "--no-user"' in line]
    assert len(installs)==1 and 'anndata==0.11.4' in installs[0]
    assert 'method==' not in installs[0] and 'numpy==' not in installs[0]
    assert any('/opt/native/bin/python' in line and 'method==1.2' in line for line in lines)


def generated_inventory(value):
    return {'supporting_files':[{'path':'helpers/inventory.json','content':json.dumps(value)}]}


@pytest.mark.parametrize('field,value', [('python','3.12.0'),('numpy','2.2.6'),('unknown','1.0'),('rpds-py','0.30.0')])
def test_generated_inventory_rejects_mismatched_or_absent_versions(field,value):
    measured=inventory();measured['packages']['rpds-py']='2026.9.1'
    copied=copy.deepcopy(measured)
    if field=='python':copied['python']=value
    else:copied['packages'][field]=value
    gen=generated_inventory(copied);before=copy.deepcopy(gen)
    with pytest.raises(BioPackError,match='measured') as exc:n.verify_inventory_files(gen,measured)
    assert exc.value.code=='E_ENVIRONMENT_METADATA' and gen==before
    assert 'helpers/inventory.json' in str(exc.value)


def test_generated_inventory_accepts_measured_subset_and_canonical_names():
    measured=inventory();measured['packages']['Some_Package']='1.0'
    n.verify_inventory_files(generated_inventory({'python':'3.11.18','packages':{'some.package':'1.0'}}),measured)
    n.verify_inventory_files(generated_inventory(measured),measured)


@pytest.mark.parametrize('value',[{'packages':['gene1','gene2']},{'python':False,'packages':{'a':1}}, {'matrix':{'unit':'counts'}}, ['a']])
def test_unrelated_json_is_not_treated_as_native_metadata(value):
    n.verify_inventory_files(generated_inventory(value),inventory())


def test_generation_gate_checks_native_inventory_before_any_build():
    from biopack.packaging.generator import verify_generation
    gen=generated_inventory({'python':'3.11.18','packages':{'numpy':'2.2.6'}})
    gen.update(algorithm_modified=False,adapter_python='def run(request, loaded, output): pass',
               pip_requirements=[],apt_packages=[],install_commands=[])
    with pytest.raises(BioPackError) as exc:
        verify_generation(gen,{'native_python_binding':inventory(),'environment':{'pip':[]}})
    assert exc.value.code=='E_ENVIRONMENT_METADATA'
    verify_generation(gen,{'environment':{'pip':[]}})  # An unbound job is not subject to another environment's pins.
