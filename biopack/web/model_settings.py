"""Local model preferences and immutable credential references for queued jobs."""
import base64
import copy
import ctypes
import json
import os
from pathlib import Path
import re
import threading
import time
import uuid
from urllib.parse import urlsplit
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from typing import Literal
from biopack.common import read_json, require, write_json, BioPackError
from biopack.packaging.http_model import base_url, completion

PRESETS = [
    {'id':'deepseek','name':'DeepSeek','base_url':'https://api.deepseek.com'},
    {'id':'dashscope','name':'通义千问 · DashScope','base_url':'https://dashscope.aliyuncs.com/compatible-mode/v1'},
    {'id':'moonshot','name':'Kimi · Moonshot','base_url':'https://api.moonshot.cn/v1'},
    {'id':'glm','name':'智谱 · GLM','base_url':'https://open.bigmodel.cn/api/paas/v4'},
    {'id':'openai','name':'OpenAI','base_url':'https://api.openai.com/v1'},
    {'id':'openrouter','name':'OpenRouter','base_url':'https://openrouter.ai/api/v1'},
    {'id':'local','name':'本机兼容服务','base_url':'http://127.0.0.1:11434/v1'},
    {'id':'custom','name':'自定义 OpenAI 兼容服务','base_url':''},
]


class WorkBuddyTest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    model: str = Field(max_length=160)
    use_credits: bool


class SettingsInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    provider: Literal['codex','codex_desktop','workbuddy','openai_compatible'] = 'codex'
    preset: str = Field(default='custom', max_length=40)
    base_url: str = Field(default='', max_length=500)
    model: str = Field(default='', max_length=160)
    api_key: SecretStr | None = None
    response_mode: Literal['json_schema','json_object','text_json'] = 'json_object'
    max_calls: int | None = Field(default=None,ge=1)
    timeout_seconds: int = Field(default=420,ge=10,le=900)
    max_output_tokens: int = Field(default=8192,ge=256,le=65536)
    token_limit_field: Literal['max_tokens','max_completion_tokens'] = 'max_tokens'


def protected_bytes(data, decrypt=False):
    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))); target = Blob()
    fn = ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    ok = fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target))
    require(ok, 'E_CREDENTIAL_STORE', 'Windows 用户凭据保护失败，未保存明文密钥')
    try: return ctypes.string_at(target.data, target.size)
    finally: ctypes.windll.kernel32.LocalFree(target.data)


class ModelSettings:
    def __init__(self, root, default):
        self.root=Path(root);self.path=self.root/'model-settings.json';self.credentials=self.root/'model-credentials'
        self.default=copy.deepcopy(default or {'provider':'codex'});self.lock=threading.RLock()

    def current(self):
        return read_json(self.path) if self.path.exists() else {'model':self.default,'preset':'custom','credential_id':None,'revision':'launch-config','last_test':None}

    def read_key(self, identity, endpoint):
        require(re.fullmatch('[0-9a-f]{32}',identity or '') is not None,'E_CREDENTIAL_STORE','无效密钥引用')
        path=self.credentials/(identity+'.json');require(path.is_file(),'E_MODEL_UNAVAILABLE','该任务的模型密钥不可用，请重新配置并提交')
        record=read_json(path);require(record['base_url']==endpoint,'E_MODEL_CONFIG','密钥绑定的服务地址与任务不符')
        data=base64.b64decode(record['data'])
        if record['protection']=='windows_dpapi':data=protected_bytes(data,decrypt=True)
        return data.decode('utf-8')

    def public(self):
        item=self.current();model=item['model'];identity=item.get('credential_id')
        env=model.get('api_key_env','BIOPACK_MODEL_API_KEY')
        has_key=model.get('provider')=='openai_compatible' and bool(identity or os.environ.get(env))
        return {'provider':model.get('provider','codex'),'preset':item.get('preset','custom'),
                'base_url':model.get('base_url',''),'model':model.get('model',''),'response_mode':model.get('response_mode','json_object'),
                'max_calls':model.get('max_calls'),'timeout_seconds':model.get('timeout_seconds',420),
                'max_output_tokens':model.get('max_output_tokens',8192),'token_limit_field':model.get('token_limit_field','max_tokens'),
                'has_api_key':has_key,'key_source':'saved' if identity else 'environment' if has_key else 'none',
                'storage':'windows_dpapi' if os.name=='nt' else 'local_file_mode_0600',
                'revision':item['revision'],'last_test':item.get('last_test'),'presets':PRESETS}

    def resolve(self, payload):
        model=payload.model_dump(exclude={'api_key','preset'});model['model']=model['model'].strip()
        require(payload.preset in {p['id'] for p in PRESETS},'E_MODEL_CONFIG','未知服务商预设')
        previous=self.current();identity=None;key=None
        model['max_prompt_chars']=self.default.get('max_prompt_chars')
        if model['provider']=='codex_desktop':
            from biopack.packaging.codex_desktop import validate_model
            validate_model(model['model'])
            require(not payload.api_key and not payload.base_url,'E_MODEL_CONFIG','Codex 桌面客户端不使用 API Key 或 Base URL。')
        if model['provider']=='workbuddy':
            from biopack.packaging.workbuddy import validate_config
            require(not (payload.api_key and payload.api_key.get_secret_value()),'E_MODEL_CONFIG',
                    '请在运行 BioPack 的主机登录 codebuddy，无需提供 API Key')
            validate_config(model)
        if model['provider']=='openai_compatible':
            model['base_url']=base_url(model['base_url'])
            require(model['model'],'E_MODEL_CONFIG','请填写 Model Name')
            if payload.api_key is not None and payload.api_key.get_secret_value().strip():
                key=payload.api_key.get_secret_value().strip()
                require(len(key)<=8192 and all(32<ord(c)<127 for c in key),'E_MODEL_CONFIG','API Key 格式不正确')
            elif previous['model'].get('base_url')==model['base_url']:
                identity=previous.get('credential_id')
                key=self.read_key(identity,model['base_url']) if identity else os.environ.get(previous['model'].get('api_key_env','BIOPACK_MODEL_API_KEY'))
            local=urlsplit(model['base_url']).hostname in ('127.0.0.1','localhost','::1')
            require(key or local,'E_MODEL_UNAVAILABLE','请填写该服务的 API Key；切换 Base URL 后不会复用其他服务的密钥')
            model['api_key_env']='BIOPACK_JOB_MODEL_API_KEY'
        return model,key,identity

    def save(self,payload):
        with self.lock:
            model,key,identity=self.resolve(payload)
            if key and not identity:
                self.credentials.mkdir(parents=True,exist_ok=True,mode=0o700);self.credentials.chmod(0o700)
                identity=uuid.uuid4().hex;data=key.encode('utf-8')
                protection='windows_dpapi' if os.name=='nt' else 'local_file_mode_0600'
                if os.name=='nt':data=protected_bytes(data)
                path=self.credentials/(identity+'.json')
                with path.open('x',encoding='utf-8') as stream:
                    path.chmod(0o600);json.dump({'base_url':model['base_url'],'protection':protection,'data':base64.b64encode(data).decode()},stream)
            item={'model':model,'preset':payload.preset,'credential_id':identity,'revision':uuid.uuid4().hex,'updated':time.time(),'last_test':None}
            temporary=self.path.with_suffix('.tmp');write_json(temporary,item);temporary.chmod(0o600);os.replace(temporary,self.path)
            return self.public()

    def snapshot(self):
        with self.lock:
            item=copy.deepcopy(self.current());model=item['model']
            # This field is a launch configuration, never a user-editable preference.
            # Do not carry a previous release's hidden default into newly queued jobs.
            model['max_prompt_chars']=self.default.get('max_prompt_chars')
            # Saving the public form omits launch-only Codex options. Apply the
            # current transport to new snapshots without mutating queued jobs.
            if model.get('provider')=='codex' and 'codex_transport' in self.default:
                model['codex_transport']=self.default['codex_transport']
            if model.get('provider')=='openai_compatible':
                endpoint=base_url(model['base_url'])
                key=self.read_key(item['credential_id'],endpoint) if item.get('credential_id') else os.environ.get(model.get('api_key_env','BIOPACK_MODEL_API_KEY'))
                require(key or urlsplit(endpoint).hostname in ('127.0.0.1','localhost','::1'),'E_MODEL_UNAVAILABLE','请先在大模型 API 设置中配置密钥')
            return item

    def test(self,payload):
        with self.lock:
            model,key,_=self.resolve(payload);before=self.current()
        if model['provider']=='codex_desktop':
            from biopack.packaging.codex_desktop import probe
            return probe()
        if model['provider']=='codex':
            import shutil
            if not shutil.which('codex'):
                return {'status':'failed','code':'E_CODEX_MISSING','message':'当前运行机器找不到 Codex CLI，请确认已安装并加入 PATH。'}
            return {'status':'not_run','code':'CLI_NOT_PROBED','message':'已找到 Codex CLI。未检查登录状态，未调用模型。'}
        if model['provider']=='workbuddy':
            from biopack.packaging.workbuddy import probe
            try:
                probe()
            except BioPackError as exc:
                return {'status':'failed','code':exc.code,'message':str(exc)}
            return {'status':'not_run','code':'CLI_NOT_PROBED',
                    'message':'已找到支持所需选项的 WorkBuddy Code CLI。未调用模型，未检查登录、套餐或积分余额。'}
        start=time.monotonic()
        schema={'type':'object','properties':{'status':{'const':'ok'}},'required':['status'],'additionalProperties':False}
        try:
            _,usage,returned=completion(model,key,'This is a connection test. Return only the requested JSON.',{'instruction':'Return {"status":"ok"}.'},schema,probe=True)
            result={'status':'passed','message':'API 请求、模型响应与 JSON 校验通过；不代表完整封装已验收','response_model':returned,'usage':usage,'cost':None}
        except BioPackError as exc:result={'status':'failed','code':exc.code,'message':str(exc)}
        result.update(elapsed_seconds=round(time.monotonic()-start,3),tested_at=time.time(),scope='One minimal JSON request; no paper/repository/data sent')
        with self.lock:
            current=self.current()
            if current['revision']==before['revision'] and model==current['model'] and not (payload.api_key and payload.api_key.get_secret_value()):
                current['last_test']=result;write_json(self.path,current);self.path.chmod(0o600)
        return result
