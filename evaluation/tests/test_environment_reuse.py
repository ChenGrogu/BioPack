"""Control-plane tests. Mocked containers are not runtime acceptance evidence."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from biopack.common import BioPackError,read_json,write_json,sha256,contract
from biopack.packaging import environments as env

IMAGE='sha256:'+'a'*64
TARGET={'os':'linux','architecture':'amd64','device':'cpu','python_environment':'isolated'}


@pytest.fixture(autouse=True)
def private_registry(tmp_path,monkeypatch):
    monkeypatch.setenv('BIOPACK_ENVIRONMENT_REGISTRY',str(tmp_path/'environments.sqlite3'))
    monkeypatch.setenv('BIOPACK_BUNDLE_REGISTRY',str(tmp_path/'bundles.json'))


def record():
    return {'image_id':IMAGE,'target':TARGET,'bindings':[],
        'inventory':{'image_id':IMAGE,'status':'passed','python':'3.11.18','python_environment':'isolated',
          'platform':{'os':'linux','architecture':'amd64'},'runtime_root':'/opt/biopack-isolated',
          'python_packages':{'scanpy':'1.9.1','numpy':'1.26.4','pandas':'2.2.3'},
          'r_packages':{'edgeR':'4.4.2'},'system_packages':{'libgomp1:amd64':'12.2'},
          'coverage':{'python':'complete_metadata','r':'measured','system':'dpkg_measured'}}}


def cap():
    return {'capability_id':'new_qc','source_ids':['code'],'entrypoint':'scanpy.pp.calculate_qc_metrics',
        'contract_id':'cell_qc/rna_counts@1.0.0','environment':{'python':'3.11','pip':['scanpy==1.9.1'],'r_packages':[],'apt':[],'requires_gpu':False},
        'required_assets':[],'evidence':[]}


def report():
    return {'sources':[{'source_id':'code','original':'https://github.com/scverse/scanpy','commit':'1'*40,'source_dir':'source'}]}


@pytest.mark.parametrize('change,expected',[
    ({},'compatible_environment'),({'pip':['scanpy==1.9.6']},'incompatible'),
    ({'pip':['missing==1.0']},'incomplete'),({'python':'3.10'},'incompatible'),
    ({'target':{**TARGET,'architecture':'arm64'}},'incompatible'),
    ({'target':{**TARGET,'device':'gpu'}},'incompatible'),
    ({'r_packages':['edgeR==4.4.2']},'compatible_environment'),
    ({'r_packages':['edgeR==3.0.0']},'incompatible'),
    ({'r_packages':['edgeR']},'incomplete'),
    ({'apt_packages':['libgomp1=12.2']},'compatible_environment'),
    ({'recipe_sha256':'unverified'},'incomplete'),
    ({'pip':['scanpy[unknown]==1.9.1']},'incomplete'),
])
def test_hard_constraints_cannot_be_outvoted(change,expected):
    requested={'python':'3.11','pip':['scanpy==1.9.1'],'target':TARGET,**change}
    assert env.compare(record(),requested)['status']==expected


def test_index_deduplicates_image_without_losing_capabilities():
    first=record();first['bindings']=[{'bundle':'a','contract_id':'qc'}];env.register_inventory(first)
    second=record();second['bindings']=[{'bundle':'b','contract_id':'normalization'}]
    second['inventory']['coverage']['python']='declared_pins_only';second['inventory']['python_packages']={'scanpy':'1.9.1'}
    env.register_inventory(second)
    found=env.list_environments('numpy')
    assert len(found)==1 and len(found[0]['bindings'])==2
    assert found[0]['inventory']['coverage']['python']=='complete_metadata'


def test_legacy_records_do_not_invent_full_inventory(tmp_path):
    p=tmp_path/'methods/qc/bundle.json'
    write_json(p,{'image_id':IMAGE,'tool':{'tool_id':'old','original_entrypoint':'qc'},'contract_id':'qc/x@1.0.0',
        'installed_versions':{'python':'3.11.18 test','executable':'/opt/biopack-env/bin/python','installed_versions':{'scanpy':'1.9.1'}},'assets':[]})
    r=env.index_bundle(p)
    assert r['inventory']['coverage']['python']=='declared_pins_only'
    assert r['inventory']['r_packages']=={}
    assert env.compare(r,{'target':TARGET,'pip':['scanpy==1.9.1']})['status']=='incomplete'


def test_ranking_excludes_version_conflicts_even_when_many_packages_match():
    a=record();env.register_inventory(a)
    b=record();b['image_id']='sha256:'+'b'*64;b['inventory']['python_packages']['scanpy']='1.9.6';env.register_inventory(b)
    rows=env.find_candidates({'target':TARGET,'pip':['scanpy==1.9.1','numpy==1.26.4','pandas==2.2.3']})
    assert rows[0]['image_id']==IMAGE and rows[1]['status']=='incompatible'
    with pytest.raises(BioPackError):env.find_candidates({'pip':['not a requirement !!!']})


def test_probe_is_offline_read_only_and_bound_to_image(monkeypatch):
    calls=[]
    def run(command,**kwargs):
        calls.append(command)
        if command[1:3]==['image','inspect']:return SimpleNamespace(returncode=0,stdout=json.dumps([{'Id':IMAGE,'Os':'linux','Architecture':'amd64','Size':100}]))
        return SimpleNamespace(returncode=0,stdout=json.dumps(record()['inventory']),stderr='')
    monkeypatch.setattr(env.subprocess,'run',run)
    r=env.probe(IMAGE)
    assert r['image_id']==IMAGE and r['status']=='passed'
    command=calls[1]
    assert '--read-only' in command and command[command.index('--network')+1]=='none'
    assert '--privileged' not in command and '--mount' not in command


def test_candidate_rechecked_before_skipping_install(tmp_path,monkeypatch):
    r=record();env.register_inventory(r)
    generated={'pip_requirements':['scanpy==1.9.1'],'apt_packages':[],'install_commands':[]}
    monkeypatch.setattr(env,'isolated_requirements',lambda r:r)
    changed=copy.deepcopy(r['inventory']);changed['python_packages']['scanpy']='1.9.6'
    monkeypatch.setattr(env,'probe',lambda _:changed)
    receipt=env.select_base(cap(),generated,TARGET,report(),tmp_path/'reuse.json')
    assert receipt['status']=='not_reused' and receipt['probes'][0]['status']=='incompatible'
    monkeypatch.setattr(env,'probe',lambda _:r['inventory'])
    assert env.select_base(cap(),generated,TARGET,report(),tmp_path/'good.json')['status']=='reuse_environment'


def reusable_bundle(tmp_path):
    p=tmp_path/'prior/bundle.json'
    b={'image_id':IMAGE,'tool':{'tool_id':'old_qc','original_entrypoint':cap()['entrypoint'],'source':{'snapshots':report()['sources']}},
       'contract_id':cap()['contract_id'],'assets':[],'build_target':TARGET,'software_inventory':record()['inventory'],
       'frozen_contracts_sha256':'frozen','validation':{'interface_and_execution':'passed'}}
    write_json(p,b);env.index_bundle(p);return p


def test_exact_capability_reuses_image_but_executes_new_inputs(tmp_path,monkeypatch):
    from biopack.packaging import controller
    p=reusable_bundle(tmp_path);request=tmp_path/'request.json';write_json(request,{'different_input':'fresh'})
    original=sha256(p);calls=[]
    monkeypatch.setattr(env,'probe',lambda _:record()['inventory'])
    monkeypatch.setattr(controller,'run_bundle',lambda *a: calls.append(a) or {'status':'passed'})
    result=env.reuse_capability(cap(),report(),TARGET,'frozen',[request],tmp_path/'job')
    assert result['status']=='reused_capability' and result['tool_id']=='old_qc'
    assert calls[0][0]==p and calls[0][1]==request
    assert sha256(p)==original and not (tmp_path/'job/image.sif').exists()
    assert result['scientific_fidelity']=='not_run'


@pytest.mark.parametrize('change',['source','contract','entrypoint','assets','validator','metadata'])
def test_reuse_refuses_incompatible_capability(tmp_path,monkeypatch,change):
    from biopack.packaging import controller
    p=reusable_bundle(tmp_path);c=cap();s=report();frozen='frozen';request=tmp_path/'req.json';write_json(request,{})
    if change=='source':s['sources'][0]['commit']='2'*40
    if change=='contract':c['contract_id']='expression_normalization/library_log1p@1.0.0'
    if change=='entrypoint':c['entrypoint']='some.other.entry'
    if change=='assets':c['required_assets']=[{'filename':'model','sha256':'0'*64}]
    if change=='validator':frozen='different'
    if change=='metadata':p.write_text(p.read_text()+' ')
    monkeypatch.setattr(env,'probe',lambda _:record()['inventory'])
    monkeypatch.setattr(controller,'run_bundle',lambda *a:pytest.fail('Incompatible cached capability executed'))
    assert env.reuse_capability(c,s,TARGET,frozen,[request],tmp_path/'out')['status']=='not_reused'


def test_generated_context_retains_verified_venv_without_reinstall(tmp_path):
    from biopack.packaging.generator import make_context
    from biopack.packaging.dependencies import isolated_requirements
    c=cap();s=report();s['sources'][0]['source_dir']=str(tmp_path/'source');Path(s['sources'][0]['source_dir']).mkdir()
    g={'adapter_python':'def run(request,loaded,output): return {}, []','supporting_files':[],
       'pip_requirements':['scanpy==1.9.1'],'apt_packages':[],'install_commands':[],'notes':[],'algorithm_modified':False}
    r=record();r['inventory']['python_packages'].update({Requirement(x).name:next(iter(Requirement(x).specifier)).version for x in isolated_requirements(g['pip_requirements'])})
    receipt={'status':'reuse_environment','image_id':IMAGE,'inventory':r['inventory']}
    make_context(tmp_path/'context',c,g,s,'frozen-base',TARGET,environment_reuse=receipt)
    docker=(tmp_path/'context/Dockerfile').read_text()
    assert '"venv"' not in docker and '"pip", "install"' not in docker
    assert '"pip", "check"' in docker and 'ENTRYPOINT ["biotool"]' in docker
    assert (tmp_path/'context/environment-reuse.json').is_file()


def test_inventory_program_parses_without_executing_methods():
    compile(env.inventory_code(),'<inventory>','exec')
    assert 'import scanpy' not in env.inventory_code()


def test_reused_reference_must_be_registered_and_hash_bound(tmp_path):
    p=reusable_bundle(tmp_path)
    reference={'status':'reused_capability','bundle':str(p),'bundle_sha256':sha256(p),'image_id':IMAGE}
    assert env.resolve_reused_bundle(reference)==p
    reference['bundle']=str(tmp_path/'other.json')
    with pytest.raises(BioPackError):env.resolve_reused_bundle(reference)


def test_controller_does_not_generate_build_or_export_for_exact_reuse(tmp_path,monkeypatch):
    from biopack.packaging import controller
    from biopack import method_docs
    p=reusable_bundle(tmp_path);manifest=tmp_path/'sources.yaml';manifest.write_text('sources: []')
    request=tmp_path/'request.json';write_json(request,{})
    c={**cap(),'status':'matched','name':'QC'}
    class Model:
        def __init__(self,*a):self.usage={'calls':[]}
    monkeypatch.setattr(controller,'Model',Model)
    monkeypatch.setattr(controller,'resolve_sources',lambda *a:(report(),{'target':TARGET}))
    monkeypatch.setattr(controller,'select_evidence',lambda m,s,g:s)
    monkeypatch.setattr(controller,'discover',lambda *a:{'capabilities':[c]})
    monkeypatch.setattr(controller,'test_requests',lambda *a:[request])
    monkeypatch.setattr(controller,'frozen_hash',lambda:'frozen')
    monkeypatch.setattr(method_docs,'write_manual',lambda *a:None)
    monkeypatch.setattr(env,'probe',lambda _:record()['inventory'])
    monkeypatch.setattr(controller,'run_bundle',lambda *a:{'status':'passed'})
    monkeypatch.setattr(controller,'generate',lambda *a:pytest.fail('Cached capability generated again'))
    monkeypatch.setattr(controller,'process',lambda *a:pytest.fail('Cached capability rebuilt/exported'))
    state=controller.package(manifest,tmp_path/'job')
    assert state['status']=='passed',state
    assert state['capabilities']['new_qc']['automatic_generation'] is False
    assert state['capabilities']['new_qc']['reused_bundle']==str(p)


def test_authenticated_query_api_does_not_execute_containers(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from biopack.web.app import create_app
    env.register_inventory(record())
    monkeypatch.setattr(env,'probe',lambda *a:pytest.fail('Read-only matching must not launch containers'))
    with TestClient(create_app(tmp_path/'web',token='fixture-token',start_worker=False)) as client:
        assert client.get('/api/environments').status_code==401
        headers={'Authorization':'Bearer fixture-token'}
        rows=client.get('/api/environments',params={'software':'scanpy'},headers=headers).json()
        assert rows[0]['inventory']['python_packages']['scanpy']=='1.9.1'
        result=client.post('/api/environments/match',headers=headers,json={'pip':['scanpy==1.9.6']})
        assert result.status_code==200 and result.json()['candidates'][0]['status']=='incompatible'
        assert client.post('/api/environments/match',headers=headers,json={'pip':['%%invalid']}).status_code==422
        assert client.get('/api/jobs',headers=headers).json()==[]
        upload=client.post('/api/uploads',headers=headers,files={'file':('fixture.pdf',b'%PDF-fixture')}).json()
        submitted=client.post('/api/jobs',headers=headers,json={'mode':'classify','goal':'Inspect source methods','pdf_ids':[upload['id']],'environment_reuse':'off'})
        assert submitted.status_code==201,submitted.text
        import yaml
        config=yaml.safe_load((tmp_path/'web/jobs'/submitted.json()['id']/'agent.yaml').read_text())
        assert config['environment_reuse']=='off'


def test_missing_image_uses_verified_archive_without_network(tmp_path,monkeypatch):
    p=reusable_bundle(tmp_path);archive=p.parent/'image.tar';archive.write_bytes(b'archive fixture')
    b=read_json(p);b['artifacts']={'docker_archive':{'path':archive.name,'sha256':sha256(archive)}};write_json(p,b)
    row=env.index_bundle(p);calls=[]
    def probe(image):
        if not calls:raise BioPackError('E_IMAGE_UNAVAILABLE','not loaded')
        return record()['inventory']
    monkeypatch.setattr(env,'probe',probe)
    monkeypatch.setattr(env.subprocess,'run',lambda command,**kw:calls.append(command) or SimpleNamespace(returncode=0))
    actual=env.verified_probe(row,tmp_path/'out')
    assert calls==[['docker','load','-i',str(archive)]]
    assert actual['restored_from_archive']['sha256']==sha256(archive)
    archive.write_bytes(b'changed')
    monkeypatch.setattr(env,'probe',lambda _:(_ for _ in ()).throw(BioPackError('E_IMAGE_UNAVAILABLE','missing')))
    with pytest.raises(BioPackError,match='checksum'):env.verified_probe(row,tmp_path/'reject')


def test_queue_can_recover_after_temporary_database_unavailability():
    import sqlite3
    from biopack.web.queue import JobQueue
    class Store:
        def __init__(self):self.calls=0
        def pending(self):
            self.calls+=1
            if self.calls==1:raise sqlite3.OperationalError('unable to open database file')
            return [{'id':'preserved','status':'queued'}]
    queue=JobQueue(Store())
    assert queue.pending_jobs()==[] and queue.last_error['code']=='E_QUEUE_STORE'
    assert queue.pending_jobs()[0]['id']=='preserved' and queue.last_error is None


def test_offline_daemon_does_not_trigger_archive_load(tmp_path,monkeypatch):
    from biopack.packaging import controller
    p=reusable_bundle(tmp_path)
    monkeypatch.setattr(controller.subprocess,'run',lambda *a,**kw:SimpleNamespace(returncode=1,stderr='error during connect: Docker engine stopped',stdout=''))
    with pytest.raises(BioPackError,match='Docker host is unavailable'):
        controller._run_bundle(p,tmp_path/'unused-request',tmp_path/'out')


from packaging.requirements import Requirement


def test_original_environment_link_requires_matching_local_delivery(tmp_path):
    from fastapi.testclient import TestClient
    from biopack.web.app import create_app
    from biopack.web.store import Store
    root = tmp_path / 'web'
    store = Store(root)
    job = store.create({'mode': 'environment'})
    key = job['id']
    receipt = root / 'jobs' / key / 'output' / 'native-attempt-01' / 'environment-receipt.json'
    receipt.parent.mkdir(parents=True)
    good = {'status': 'passed', 'image_id': IMAGE}
    summary = {'native_environments': [good]}
    store.update(key, 'partial', summary)
    env.register_inventory({**record(), 'native_environment_receipt': str(receipt)})
    with TestClient(create_app(root, token='fixture-token', start_worker=False)) as client:
        def link():
            rows = client.get('/api/environments', headers={'Authorization': 'Bearer fixture-token'}).json()
            return rows[0]['delivery_job_id']
        assert link() is None
        write_json(receipt, good)
        assert link() == key
        write_json(receipt, {**good, 'image_id': 'sha256:' + 'b' * 64})
        assert link() is None
        write_json(receipt, good)
        store.update(key, 'passed', {'native_environments': []})
        assert link() is None
        store.update(key, 'passed', summary)
        external = tmp_path / 'other' / 'jobs' / key / 'output' / 'native-attempt-01' / receipt.name
        external.parent.mkdir(parents=True)
        write_json(external, good)
        env.register_inventory({**record(), 'native_environment_receipt': str(external)})
        assert link() is None
