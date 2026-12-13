"""Local protocol fixtures only; these do not claim a vendor/model was tested."""
import json,os,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import pytest
import yaml
from fastapi.testclient import TestClient
from biopack.common import read_json,BioPackError
from biopack.packaging.http_model import completion,base_url
from biopack.packaging.model import Model
from biopack.web.app import create_app
from biopack.web.model_settings import ModelSettings,SettingsInput

KEY='fixture-key-not-a-real-credential-123456'
SCHEMA={'type':'object','properties':{'status':{'const':'ok'}},'required':['status'],'additionalProperties':False}


@pytest.fixture
def endpoint():
    state={'calls':[],'status':200,'content':json.dumps({'status':'ok'}),'finish_reason':'stop'}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            state['calls'].append({'path':self.path,'body':json.loads(self.rfile.read(int(self.headers['Content-Length']))),'auth':self.headers.get('Authorization')})
            self.send_response(state['status']);self.send_header('Content-Type','application/json')
            if state['status']==302:self.send_header('Location','http://127.0.0.1:1/never-forward')
            self.end_headers()
            body={'model':'fixture-only-not-a-real-model','choices':[{'message':{'content':state['content']},'finish_reason':state['finish_reason']}],'usage':{'prompt_tokens':20,'completion_tokens':5,'total_tokens':25}}
            if state['status']!=200:body={'error':KEY}
            self.wfile.write(json.dumps(body).encode())
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    yield f'http://127.0.0.1:{server.server_port}/v1',state
    server.shutdown();server.server_close();thread.join()


def settings(url,**extra):
    return {'provider':'openai_compatible','preset':'custom','base_url':url,'model':'fixture-only-not-a-real-model','response_mode':'json_object','api_key':KEY,**extra}


@pytest.mark.parametrize('url',['http://example.com/v1','https://user:secret@example.com/v1','https://api.example.com/v1?key=secret','https://api.example.com/v1/chat/completions','file:///secret'])
def test_api_url_rejects_unsafe_or_misleading_locations(url):
    with pytest.raises(BioPackError):base_url(url)


@pytest.mark.parametrize('mode',['json_object','json_schema','text_json'])
def test_actual_http_transport_and_json_modes(endpoint,mode):
    url,state=endpoint
    config=settings(url,response_mode=mode,max_output_tokens=1024,token_limit_field='max_completion_tokens')
    result,usage,model=completion(config,KEY,'JSON only',{'test':True},SCHEMA,probe=True)
    assert result=={'status':'ok'} and usage['total_tokens']==25 and model.startswith('fixture-only')
    call=state['calls'][0];assert call['path']=='/v1/chat/completions' and call['auth']=='Bearer '+KEY
    assert KEY not in json.dumps(call['body']) and call['body']['max_completion_tokens']==1024
    if mode=='text_json':assert 'response_format' not in call['body']
    else:assert call['body']['response_format']['type']==mode


@pytest.mark.parametrize('status,code',[(401,'E_MODEL_AUTH'),(403,'E_MODEL_AUTH'),(404,'E_MODEL_ENDPOINT'),(429,'E_MODEL_RATE_LIMIT'),(400,'E_MODEL_REQUEST'),(502,'E_MODEL_REMOTE'),(302,'E_MODEL_REDIRECT')])
def test_provider_errors_never_echo_key_or_forward_redirect(endpoint,status,code):
    url,state=endpoint;state['status']=status
    with pytest.raises(BioPackError) as error:completion(settings(url),KEY,'JSON only',{},SCHEMA)
    assert error.value.code==code and KEY not in str(error.value) and len(state['calls'])==1


def test_invalid_and_truncated_model_output_is_not_success(endpoint):
    url,state=endpoint;state['content']='{"status":"fabricated"}'
    with pytest.raises(BioPackError,match='schema'):completion(settings(url),KEY,'JSON only',{},SCHEMA)
    state['content']='{"status":"ok"}';state['finish_reason']='length'
    with pytest.raises(BioPackError) as error:completion(settings(url),KEY,'JSON only',{},SCHEMA)
    assert error.value.code=='E_MODEL_INCOMPLETE'


def test_model_provider_uses_transport_and_records_real_usage_without_key(endpoint,tmp_path,monkeypatch):
    url,state=endpoint;monkeypatch.setenv('FIXTURE_MODEL_KEY',KEY)
    config=settings(url);config.pop('api_key');config.update(api_key_env='FIXTURE_MODEL_KEY',max_calls=1)
    model=Model(config,tmp_path);assert model.ask('probe',{'test':True},SCHEMA)=={'status':'ok'}
    record=read_json(tmp_path/'usage.json')['calls'][0]
    assert record['usage']['total_tokens']==25 and record['status']=='passed'
    assert KEY not in ''.join(p.read_text() for p in tmp_path.rglob('*') if p.is_file())
    with pytest.raises(BioPackError):model.ask('over-budget',{},SCHEMA)
    assert len(state['calls'])==1


@pytest.mark.parametrize('limit', ['omitted', None])
def test_default_model_usage_is_recorded_without_eight_call_cutoff(endpoint,tmp_path,limit):
    url,state=endpoint
    config=settings(url);config.pop('api_key')
    if limit != 'omitted':config['max_calls']=limit
    model=Model(config,tmp_path,api_key=KEY)
    for index in range(8):
        assert model.ask('probe',{'index':index},SCHEMA)=={'status':'ok'}
    # Reloading a persistent usage log must not reinstate a hidden default budget.
    resumed=Model(config,tmp_path,api_key=KEY)
    assert resumed.ask('after-reconnect',{},SCHEMA)=={'status':'ok'}
    usage=read_json(tmp_path/'usage.json')['calls']
    assert len(state['calls'])==len(usage)==9
    assert sum(c['usage']['total_tokens'] for c in usage)==225
    assert all(c['status']=='passed' for c in usage)


def test_settings_roundtrip_unlimited_calls_and_explicit_opt_in_limit(tmp_path):
    store=ModelSettings(tmp_path,{})
    assert store.public()['max_calls'] is None
    assert store.snapshot()['model'].get('max_prompt_chars') is None
    store.save(SettingsInput(max_calls=None))
    assert ModelSettings(tmp_path,{}).public()['max_calls'] is None
    store.save(SettingsInput(max_calls=40))
    assert ModelSettings(tmp_path,{}).public()['max_calls']==40


def test_prompt_context_limit_is_opt_in_and_failure_persisted(endpoint,tmp_path):
    url,state=endpoint
    config=settings(url);config.pop('api_key')
    model=Model(config,tmp_path,api_key=KEY)
    assert model.ask('large-context',{'text':'a'*350001},SCHEMA)=={'status':'ok'}
    model.config['max_prompt_chars']=10
    with pytest.raises(BioPackError) as error:model.ask('explicit-context-limit',{},SCHEMA)
    assert error.value.code=='E_MODEL_CONTEXT'
    usage=read_json(tmp_path/'usage.json')['calls']
    assert len(usage)==2 and usage[1]['status']=='failed' and len(state['calls'])==1
    model.config['max_prompt_chars']=None
    assert model.ask('new-attempt',{},SCHEMA)=={'status':'ok'}


def test_settings_save_api_auth_privacy_and_job_snapshot(endpoint,tmp_path,monkeypatch):
    url,state=endpoint;app=create_app(tmp_path,token='fixture-console-token',start_worker=False)
    with TestClient(app,headers={'Authorization':'Bearer fixture-console-token'}) as client:
        assert client.get('/api/model-settings',headers={'Authorization':''}).status_code==401
        response=client.put('/api/model-settings',json=settings(url));assert response.status_code==200,response.text
        assert KEY not in response.text and response.json()['has_api_key']
        assert not state['calls'],'Saving must not charge for a model request'
        saved=client.get('/api/model-settings').json();assert saved['model']=='fixture-only-not-a-real-model'
        assert KEY not in (tmp_path/'model-settings.json').read_text()
        snap=app.state.model_settings.snapshot()
        assert app.state.model_settings.read_key(snap['credential_id'],url)==KEY
        restarted=ModelSettings(tmp_path,{});assert restarted.public()['has_api_key']
        payload=settings(url);payload.pop('api_key')
        tested=client.post('/api/model-settings/test',json=payload)
        assert tested.json()['status']=='passed' and tested.json()['usage']['total_tokens']==25
        assert client.get('/api/model-settings').json()['last_test']['status']=='passed'
        changed={**payload,'base_url':'https://different.example/v1'}
        assert client.put('/api/model-settings',json=changed).status_code==422
        submitted=client.post('/api/jobs',json={'mode':'classify','goal':'Protocol fixture, not a scientific success','repositories':[{'url':'https://github.com/example/protocol-fixture'}]}).json()
        folder=tmp_path/'jobs'/submitted['id'];config=yaml.safe_load((folder/'agent.yaml').read_text())
        assert config['model']['base_url']==url and config['model']['api_key_env']=='BIOPACK_JOB_MODEL_API_KEY'
        assert KEY not in json.dumps(submitted) and KEY not in (folder/'agent.yaml').read_text()
        client.put('/api/model-settings',json=settings(url,model='new-model',api_key='fixture-new-key'))
        from biopack.web.worker import main
        def classify(*args):
            assert os.environ['BIOPACK_JOB_MODEL_API_KEY']==KEY
            assert yaml.safe_load(Path(args[3]).read_text())['model']['model']=='fixture-only-not-a-real-model'
            return {'capabilities':[]}
        monkeypatch.setattr('biopack.packaging.controller.classify_only',classify)
        assert main(folder)==0
        assert 'BIOPACK_JOB_MODEL_API_KEY' not in os.environ
        assert read_json(folder/'completion.json')['status']=='blocked'
        assert KEY not in json.dumps(client.get('/api/jobs/'+submitted['id']).json())
        assert all('credential' not in p['name'] for p in client.get('/api/artifacts',params={'owner':submitted['id']}).json())


def test_local_service_can_be_used_without_a_key(tmp_path):
    preferences=ModelSettings(tmp_path,{'provider':'codex'})
    value=settings('http://127.0.0.1:11434/v1');value.pop('api_key')
    assert not preferences.save(SettingsInput(**value))['has_api_key']


@pytest.mark.parametrize('command,expected',[(None,'failed'),('codex.exe','not_run')])
def test_codex_check_only_reports_local_command(tmp_path,monkeypatch,command,expected):
    prefs=ModelSettings(tmp_path,{'provider':'codex'})
    monkeypatch.setattr('shutil.which',lambda name:command if name=='codex' else None)
    check=prefs.test(SettingsInput(provider='codex'))
    assert check['status']==expected
    assert ('未调用模型' if command else '找不到') in check['message']
    assert 'API' not in check['message']


def test_saved_codex_uses_launch_transport_for_new_jobs_only(tmp_path):
    prefs = ModelSettings(tmp_path, {'provider': 'codex', 'codex_transport': 'https'})
    prefs.save(SettingsInput(provider='codex', model='example-model'))
    queued = prefs.snapshot()
    assert queued['model']['codex_transport'] == 'https'
    assert 'codex_transport' not in prefs.public()
    restarted = ModelSettings(tmp_path, {'provider': 'codex', 'codex_transport': 'auto'})
    assert restarted.snapshot()['model']['codex_transport'] == 'auto'
    assert queued['model']['codex_transport'] == 'https'
    prefs.save(SettingsInput(provider='openai_compatible', base_url='http://127.0.0.1:11434/v1', model='fixture'))
    assert 'codex_transport' not in prefs.snapshot()['model']
    prefs.save(SettingsInput(provider='codex'))
    assert prefs.snapshot()['model']['codex_transport'] == 'https'
