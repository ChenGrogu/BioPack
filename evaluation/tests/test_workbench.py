"""Control-plane checks. Synthetic fixtures below are not scientific evidence."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from biopack.web.app import create_app
from biopack.workbench.schemas import Call,Material
from biopack.workbench.store import ProjectStore
from biopack.web.store import Store
from biopack.common import BioPackError,write_json

@pytest.fixture
def wb(tmp_path):
    app=create_app(tmp_path/'state',token='workbench-test',start_worker=False)
    with TestClient(app,headers={'Authorization':'Bearer workbench-test'}) as client:
        project=client.post('/api/projects',json={'title':'项目一'}).json()['id']
        session=client.post(f'/api/projects/{project}/sessions',json={'title':'会话一'}).json()['id']
        yield client,app,project,session

def invoke(client,project,session,tool,args,key='request-0001'):
    return client.post(f'/api/projects/{project}/calls',json={'session_id':session,'request_id':key,'tool':tool,'arguments':args})

def test_immutable_versions_and_context_labels(wb):
    client,app,p,s=wb
    url=f'/api/projects/{p}/materials'
    first=client.post(url,json={'kind':'requirement','title':'条件','text':'counts only'}).json()
    old={'id':first['id'],'version':1}
    second=client.post(url,json={'kind':'requirement','title':'条件','text':'offline CPU','previous':old}).json()
    assert second['version']==2
    assert client.get(f"/api/projects/{p}/records/{first['id']}/versions/1").json()['body']['text']=='counts only'
    assert client.post(url,json={'kind':'requirement','title':'bad','text':'bad','previous':old}).status_code==422
    assert client.post(url,json={'kind':'requirement','title':'bad','text':'bad','epistemic':'verified_fact'}).status_code==422
    context=app.state.workbench.context(p,s,[old])
    assert {r['version'] for r in context['records']}=={1,2}
    assert all(r['epistemic']=='user_requirement' for r in context['records'])

def test_project_reference_upload_job_export_isolation(wb):
    client,app,p,s=wb
    other=client.post('/api/projects',json={'title':'项目二'}).json()['id']
    upload=client.post(f'/api/projects/{p}/uploads',files={'file':('a.tsv',b'id\ta\nx\t1\n')}).json()
    assert client.post(f'/api/projects/{other}/materials',json={'kind':'input','title':'wrong','upload_id':upload['id']}).status_code==422
    material=client.post(f'/api/projects/{p}/materials',json={'kind':'input','title':'good','upload_id':upload['id']}).json()
    so=client.post(f'/api/projects/{other}/sessions',json={'title':'other'}).json()['id']
    assert invoke(client,other,so,'input_inspect',{'input_ref':{'id':material['id'],'version':1}}).status_code==404
    call,_=app.state.workbench.records.reserve(p,s,'reserved-001','input_check',{},True)
    for tool in ('job_status','job_cancel','artifact_list','experience_capture'):
        assert invoke(client,other,so,tool,{'job_id':call['job_id']},tool+'-0001').status_code==422
    assert invoke(client,other,so,'result_export',{'job_id':call['job_id'],'filename':'completion.json'}).status_code==422
    assert client.get(f'/api/projects/{other}/jobs/'+call['job_id']).status_code==422
    assert client.get(f'/api/projects/{other}/sessions/{s}/context').status_code==404

def test_atomic_concurrent_idempotency_and_conflict(wb):
    _,app,p,s=wb
    r=app.state.workbench.records
    def reserve(_):return r.reserve(p,s,'same-request','packaging_submit',{'same':True},True)[0]
    with ThreadPoolExecutor(max_workers=8) as pool:rows=list(pool.map(reserve,range(16)))
    assert len({x['job_id'] for x in rows})==1
    assert len(app.state.store.list())==1
    with pytest.raises(BioPackError,match='同一请求'):r.reserve(p,s,'same-request','packaging_submit',{'same':False},True)
    reopened=ProjectStore(Store(app.state.store.root))
    assert reopened.reserve(p,s,'same-request','packaging_submit',{'same':True},True)[1] is False

def test_preparation_cancel_cannot_requeue_and_retry_is_new_attempt(wb,monkeypatch):
    client,app,p,s=wb
    entered=threading.Event();release=threading.Event()
    def prepare(call):
        entered.set();release.wait(5)
        app.state.store.transition(call['job_id'],'preparing','queued')
    monkeypatch.setattr(app.state.workbench,'prepare',prepare)
    record=client.post(f'/api/projects/{p}/materials',json={'kind':'repository','title':'source','url':'https://github.com/scverse/scanpy','revision':'1.11.2'}).json()
    args={'source_refs':[{'id':record['id'],'version':1}],'goal':'QC'}
    a=invoke(client,p,s,'packaging_submit',args).json();assert entered.wait(3)
    cancelled=invoke(client,p,s,'job_cancel',{'job_id':a['job_id']},'cancel-0001').json()
    assert cancelled['result']['status']=='cancelled'
    release.set();time.sleep(.05)
    assert app.state.store.get(a['job_id'])['status']=='cancelled'
    assert invoke(client,p,s,'packaging_submit',args).json()['job_id']==a['job_id']
    b=invoke(client,p,s,'packaging_submit',{**args,'previous_job_id':a['job_id']},'attempt-0002').json()
    assert b['job_id']!=a['job_id']
    assert len(app.state.store.list())==2

def test_resume_is_read_only_and_observations_idempotent(wb):
    client,app,p,s=wb
    call,_=app.state.workbench.records.reserve(p,s,'queued-run','method_run',{},True)
    app.state.store.update(call['job_id'],'failed',{'error':{'code':'E_EXECUTION','message':'original failure'}})
    for _ in range(3):
        context=client.get(f'/api/projects/{p}/sessions/{s}/context').json()
        assert context['calls'][0]['status']=='failed'
    records=app.state.workbench.records.records(p)
    assert len(records)==1 and records[0]['kind']=='execution'
    assert len(app.state.store.list())==1
    c=invoke(client,p,s,'experience_capture',{'job_id':call['job_id']}).json()
    assert c['result']['candidate_only'] and c['result']['evidence']['status']=='failed'
    assert c['result']['conditions']['method']=={} # no invented dependency success

def test_short_uncertain_dispatch_is_interrupted_not_replayed(wb):
    _,app,p,s=wb
    records=app.state.workbench.records
    call,_=records.reserve(p,s,'uncertain-001','method_select',{'entry_id':'a'*24})
    records.recover()
    same,new=records.reserve(p,s,'uncertain-001','method_select',{'entry_id':'a'*24})
    assert not new and same['id']==call['id'] and same['status']=='interrupted'

def test_invalid_tools_args_and_no_shell_api(wb):
    client,_,p,s=wb
    assert invoke(client,p,s,'shell',{'command':'echo unsafe'}).status_code==422
    assert invoke(client,p,s,'method_search',{'query':'a','command':'echo unsafe'}).status_code==422
    assert invoke(client,p,s,'method_search',{'query':'scanpy'}).json()['status']=='passed'

def test_real_source_prepare_bridge_retains_pins_and_no_duplicate_jobs(wb):
    client,app,p,s=wb
    r=client.post(f'/api/projects/{p}/materials',json={'kind':'repository','title':'Scanpy','url':'https://github.com/scverse/scanpy','revision':'1.11.2'}).json()
    args={'source_refs':[{'id':r['id'],'version':1}],'goal':'Discover QC'}
    c=invoke(client,p,s,'source_discover',args).json()
    for _ in range(100):
        j=app.state.store.get(c['job_id'])
        if j['status']!='preparing':break
        time.sleep(.02)
    assert j['status']=='queued',j
    folder=app.state.store.root/'jobs'/j['id']
    import yaml
    manifest=yaml.safe_load((folder/'sources.yaml').read_text())
    assert manifest['sources'][0]['revision']=='1.11.2'
    data=json.loads((folder/'job.json').read_text())
    assert data['controller_revision'] and data['project_id']==p
    assert invoke(client,p,s,'source_discover',args).json()['job_id']==j['id']
    assert len(app.state.store.list())==1


def test_project_packaging_retains_explicit_interface_and_reuse_policy(wb):
    import yaml
    from biopack.common import ROOT
    client,app,p,s=wb
    config=yaml.safe_load((ROOT/'examples/interfaces/custom-annotation.yaml').read_text(encoding='utf-8'))
    if 'interfaces' in config:config=config['interfaces']
    source=client.post(f'/api/projects/{p}/materials',json={'kind':'repository',
        'title':'Source','url':'https://github.com/scverse/scanpy','revision':'1.11.2'}).json()
    args={'source_refs':[{'id':source['id'],'version':1}], 'goal':'Inspect source',
          'interfaces':config,'environment_reuse':'off'}
    call=invoke(client,p,s,'packaging_submit',args).json()
    for _ in range(100):
        job=app.state.store.get(call['job_id'])
        if job['status']!='preparing':break
        time.sleep(.02)
    assert job['status']=='queued',job
    frozen=yaml.safe_load((app.state.store.root/'jobs'/job['id']/'agent.yaml').read_text(encoding='utf-8'))
    assert frozen['interfaces']==config and frozen['environment_reuse']=='off'
    expected=list(config['contracts'][0]['output']['columns'])
    persisted=app.state.workbench.records.call(p,call['id'])['args']['interfaces']
    assert list(persisted['contracts'][0]['output']['columns'])==expected
    assert list(frozen['interfaces']['contracts'][0]['output']['columns'])==expected
    from biopack.workbench.schemas import Inputs
    parsed=Inputs.model_validate({'request_refs':[{'id':'a'*32,'version':1}],'interfaces':config})
    assert app.state.workbench.interface(p,parsed.model_dump())==config


def test_output_column_order_survives_restart_and_changes_conflict(wb):
    import copy
    from biopack.workbench.store import digest
    _,app,p,s=wb
    args={'interfaces':{'contracts':[{'contract_id':'example/result@1.0.0',
            'output':{'columns':{'identity':{},'z_score':{},'a_score':{}}}}]},
          'unrelated':{'b':2,'a':1}}
    records=app.state.workbench.records
    call,_=records.reserve(p,s,'ordered-output-01','packaging_submit',args,True)
    reopened=ProjectStore(Store(app.state.store.root))
    saved=reopened.call(p,call['id'])
    assert list(saved['args']['interfaces']['contracts'][0]['output']['columns'])==['identity','z_score','a_score']
    equivalent=copy.deepcopy(args);equivalent['unrelated']={'a':1,'b':2}
    assert digest(args)==digest(equivalent)  # existing canonical fingerprints remain compatible
    assert reopened.reserve(p,s,'ordered-output-01','packaging_submit',equivalent,True)[1] is False
    changed=copy.deepcopy(args)
    changed['interfaces']['contracts'][0]['output']['columns']={'identity':{},'a_score':{},'z_score':{}}
    with pytest.raises(BioPackError,match='输出列顺序'):
        reopened.reserve(p,s,'ordered-output-01','packaging_submit',changed,True)
    assert len(app.state.store.list())==1


def test_project_rejects_invalid_interface_without_queueing(wb):
    client,app,p,s=wb
    source=client.post(f'/api/projects/{p}/materials',json={'kind':'repository',
        'title':'Source','url':'https://github.com/scverse/scanpy'}).json()
    call=invoke(client,p,s,'packaging_submit',{'source_refs':[{'id':source['id'],'version':1}],
        'goal':'Inspect','interfaces':{'version':'invalid','mode':'custom','contracts':[]}}).json()
    for _ in range(100):
        job=app.state.store.get(call['job_id'])
        if job['status']!='preparing':break
        time.sleep(.02)
    assert job['status']=='rejected'

def test_pinned_method_mutation_is_rejected(wb,tmp_path):
    from test_library import bundle
    from biopack.registry import register_bundle
    from biopack.web.library import entry_id
    from biopack.common import read_json
    client,app,p,s=wb
    path=bundle(tmp_path);register_bundle(path)
    selected=invoke(client,p,s,'method_select',{'entry_id':entry_id(read_json(path))}).json()['result']
    path.write_text(path.read_text()+'\n')
    with pytest.raises(BioPackError,match='内容已改变'):
        app.state.workbench.method(p,{'id':selected['id'],'version':1})


def test_other_session_messages_not_implicitly_or_explicitly_included(wb):
    _,app,p,s=wb
    records=app.state.workbench.records
    other=records.create_session(p,'另一会话')['id']
    private=records.add_record(p,'message','user_requirement','private',{'text':'private discussion','session_id':other})
    assert private['id'] not in {r['id'] for r in app.state.workbench.context(p,s)['records']}
    with pytest.raises(BioPackError,match='另一个会话'):
        app.state.workbench.context(p,s,[{'id':private['id'],'version':1}])


def test_running_cancel_terminates_only_active_worker(wb,monkeypatch):
    _,app,p,s=wb
    call,_=app.state.workbench.records.reserve(p,s,'active-0001','method_run',{},True)
    job=call['job_id'];app.state.store.update(job,'running');app.state.queue.active=job
    killed=[];monkeypatch.setattr(app.state.queue,'terminate',lambda:killed.append(job))
    assert app.state.queue.cancel(job)['status']=='cancelling' and killed==[job]


def test_server_restart_reconciles_running_without_replay(tmp_path,monkeypatch):
    from biopack.web.queue import JobQueue
    store=Store(tmp_path);records=ProjectStore(store);p=records.create_project('p')['id'];s=records.create_session(p,'s')['id']
    call,_=records.reserve(p,s,'running-0001','input_check',{},True)
    store.update(call['job_id'],'running')
    monkeypatch.setattr('biopack.web.queue.cleanup_containers',lambda key:None)
    queue=JobQueue(store);queue.start()
    try:
        assert store.get(call['job_id'])['status']=='interrupted'
        assert records.reserve(p,s,'running-0001','input_check',{},True)[1] is False
        assert len(store.list())==1
    finally:queue.close()

