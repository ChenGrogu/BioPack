"""Authenticated loopback API. Source inspection/building is an explicit queued action."""
import hashlib
import copy
import hmac
import json
import os
import re
import secrets
import shutil
from biopack import process as subprocess
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path, PureWindowsPath
from typing import Literal
from urllib.parse import urlencode, urlparse

import yaml
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from biopack.common import ROOT, BioPackError, catalog, contract, read_json, sha256, tools_registry, write_json, require
from biopack.web.queue import JobQueue
from biopack.web.store import Store
from biopack.web.workflows import workflows, bundle_sif_issue
from biopack.web.model_settings import ModelSettings, SettingsInput, WorkBuddyTest
from biopack.interfaces.registry import default_pack, validate_config, interface_scope, compile_definition
from biopack.web import library, method_library, data_prep
from biopack.advisor.service import Consultations
from biopack.advisor.schemas import ConversationInput, MessageInput
from biopack.advisor.knowledge import metadata as advisor_metadata
from biopack import __version__

DEFAULT_STATE = Path.home() / '.biopack' / 'console'
DEFAULT_CONNECTION = Path.home() / '.biopack' / 'connection.json'
SESSION_COOKIE = 'biopack_browser_session'
SESSION_SECONDS = 7 * 24 * 60 * 60
ALLOWED_UPLOADS = {'.pdf', '.json', '.h5ad', '.h5mu', '.rds', '.qs', '.tsv', '.csv', '.bed', '.gz', '.bam', '.bai', '.tbi', '.fasta', '.fa', '.fai', '.zip'}


def _runtime_helper(runtime):
    """Resolve the server's fallback once per submission and record it in job.json."""
    if runtime == 'docker' or subprocess.runtime_available(runtime):
        return None
    if runtime == 'apptainer':
        return os.environ.get('BIOPACK_APPTAINER_HELPER', '').strip() or 'biopack/sif-builder:1.5.5'
    return os.environ.get('BIOPACK_SINGULARITY_HELPER', '').strip() or 'biopack/singularity-helper:4.6.0'


class Repository(BaseModel):
    model_config = ConfigDict(extra='forbid')
    url: str = Field(pattern=r'^https://(?:github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?|git\.bioconductor\.org/packages/[A-Za-z][A-Za-z0-9.]*)$', max_length=240)
    revision: str = Field(default='HEAD', pattern=r'^[A-Za-z0-9_./-]+$', max_length=150)


class Submission(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mode: Literal['package', 'classify', 'environment', 'run', 'workflow'] = 'package'
    goal: str = Field(default='', max_length=12000)
    repositories: list[Repository] = Field(default_factory=list, max_length=8)
    pdf_ids: list[str] = Field(default_factory=list, max_length=4)
    validation: Literal['builtin', 'uploaded'] = 'builtin'
    data_ids: list[str] = Field(default_factory=list, max_length=30)
    request_ids: list[str] = Field(default_factory=list, max_length=8)
    tool_id: str | None = Field(default=None, max_length=150)
    bundle_id: str | None = Field(default=None, pattern=r'^[0-9a-f]{24}$')
    workflow_id: str | None = Field(default=None, max_length=150)
    runtime: Literal['docker', 'apptainer', 'singularity'] = 'docker'
    image_format: Literal['both','docker','sif'] = 'both'
    environment_reuse: Literal['compatible','off'] = 'compatible'
    interfaces: dict = Field(default_factory=lambda: {'version':'1.0.0','mode':'auto','contracts':[]})


class EnvironmentQuery(BaseModel):
    model_config = ConfigDict(extra='forbid')
    python: str = Field(default='3.11',max_length=100)
    pip: list[str] = Field(default_factory=list,max_length=100)
    r_packages: list[str] = Field(default_factory=list,max_length=100)
    apt_packages: list[str] = Field(default_factory=list,max_length=100)
    device: Literal['cpu','gpu'] = 'cpu'
    python_environment: Literal['isolated','inherited'] = 'isolated'


class KnowledgeQuery(BaseModel):
    model_config=ConfigDict(extra='forbid')
    query:str=Field(default='',max_length=12000)
    domains:list[str]=Field(default_factory=list,max_length=6)
    limit:int=Field(default=12,ge=1,le=100)


def within(root, path):
    root, path = Path(root).resolve(), Path(path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(404, 'File unavailable')
    return path


def read_tail(path, limit=18000):
    if not path.is_file():
        return ''
    with path.open('rb') as stream:
        stream.seek(max(0, path.stat().st_size - limit))
        return stream.read(limit).decode('utf-8', errors='replace')


def bundle_files(path):
    root = path.parent
    files = []
    for name in ('bundle.json', 'interface.json', 'README.md', 'INPUT_OUTPUT.md', 'input-output-specification.json', 'run-slurm.sh', 'run.py', 'convert.py', 'run-formats.py', 'conversion.json', 'CONVERSION.md', 'conversion/runtime.json', 'conversion/engine.py', 'conversion/bridge.R', 'environment.lock', 'software-inventory.json', 'execution-plan.json', 'input-preflight.json', 'delivery.json', 'Dockerfile', 'Apptainer.def', 'build-context.zip', 'image.docker.tar', 'image.sif'):
        if (root / name).is_file():
            files.append(root / name)
    if (root / 'assets').is_dir():
        files.extend(p for p in (root / 'assets').rglob('*') if p.is_file())
    if (root / 'evidence').is_dir():
        files.extend(p for p in (root / 'evidence').glob('*.json') if p.is_file())
    for example in library.examples(path,read_json(path)):
        files.extend(example['files'])
    return list(dict.fromkeys(within(root, p) for p in files))


def native_delivery_job(store, row):
    """Only link an exact native receipt owned by this console and image."""
    receipt = row.get('native_environment_receipt')
    if not receipt:
        return None
    try:
        path = Path(receipt).resolve()
        key, output, _, name = path.relative_to(store.root / 'jobs').parts
        if output != 'output' or name != 'environment-receipt.json' or not re.fullmatch(r'[0-9a-f]{32}', key):
            return None
        job = store.get(key)
        if job['payload'].get('mode') != 'environment' or job['status'] not in ('passed', 'partial'):
            return None
        record = read_json(path)
        if not isinstance(record, dict) or record.get('image_id') != row['image_id'] or record.get('status') != 'passed':
            return None
        if any(e.get('image_id') == row['image_id'] and e.get('status') == 'passed'
               for e in job['summary'].get('native_environments', []) if isinstance(e, dict)):
            return key
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return None


def create_app(state_dir=None, token=None, config_file=None, start_worker=True, *,
               enable_targets=True, workspace_root=None):
    store = Store(state_dir or DEFAULT_STATE)
    token_file = store.root / 'token'
    if token is None:
        token = token_file.read_text().strip() if token_file.exists() else secrets.token_urlsafe(32)
        token_file.write_text(token, encoding='utf-8')
        token_file.chmod(0o600)
    cfg = yaml.safe_load(Path(config_file).read_text(encoding='utf-8')) if config_file else {
        'model': {'provider': 'codex', 'max_calls': None, 'timeout_seconds': 420, 'max_prompt_chars': None},
        'max_repairs': 2, 'build_timeout_seconds': 900, 'base_image': 'biopack/core:0.1.0',
        'export': True, 'sif_builder_image': 'biopack/sif-builder:1.5.5',
    }
    cfg=cfg or {}
    queue = JobQueue(store)
    model_settings = ModelSettings(store.root, cfg.get('model', {'provider':'codex'}))
    consultations = Consultations(store, model_settings)
    from biopack.web.method_usage import MethodUsage, mount_routes as mount_usage_routes
    method_usage = MethodUsage(store, model_settings)
    from biopack.web.conversions import Conversions, mount_routes as mount_conversion_routes
    conversions = Conversions(store, model_settings)
    from biopack.web.market import ImageMarket
    market = ImageMarket(store, workspace_root or store.root)

    @asynccontextmanager
    async def lifespan(app):
        if start_worker:
            queue.start()
            workbench.records.recover()
        try:
            yield
        finally:
            if targets:
                targets.close()
            workbench.close()
            if start_worker:
                queue.close()
            consultations.close()
            method_usage.close()
            conversions.close()
            market.close()

    app = FastAPI(title='BioPack local console', version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.store, app.state.queue = store, queue
    app.state.model_settings = model_settings
    targets = None
    if enable_targets:
        from biopack.web.targets import Targets
        targets = Targets(store.root, workspace_root or store.root)
        targets.install(app)
        app.state.targets = targets
    app.state.consultations = consultations
    app.state.method_usage = method_usage
    mount_usage_routes(app, method_usage)
    app.state.conversions = conversions
    app.state.market = market
    market.install(app)
    mount_conversion_routes(app, conversions)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost', '127.0.0.1', '[::1]', 'testserver'])

    def sign(key, filename, expires):
        return hmac.new(token.encode(), f'{key}\n{filename}\n{expires}'.encode(), hashlib.sha256).hexdigest()

    def browser_signature(expires):
        return hmac.new(token.encode(), f'biopack-browser-session-v1:{expires}'.encode(), hashlib.sha256).hexdigest()

    def browser_session_valid(value):
        try:
            expiry, signature = value.split('.', 1)
            expires = int(expiry)
            return time.time() < expires <= time.time() + SESSION_SECONDS and hmac.compare_digest(signature, browser_signature(expires))
        except (ValueError, AttributeError, TypeError):
            return False

    @app.middleware('http')
    async def security(request, call_next):
        if request.url.path.startswith('/api/'):
            origin = request.headers.get('origin')
            if origin and origin != f'{request.url.scheme}://{request.headers.get("host")}':
                return JSONResponse({'detail': 'Cross-origin API access rejected'}, 403)
            if request.headers.get('sec-fetch-site') == 'cross-site':
                return JSONResponse({'detail': 'Cross-site API access rejected'}, 403)
            ticket_ok = False
            if request.url.path == '/api/download' and request.method in ('GET', 'HEAD'):
                q = request.query_params
                try:
                    expires = int(q.get('expires', '0'))
                    ticket_ok = time.time() < expires <= time.time() + 310 and hmac.compare_digest(q.get('signature', ''), sign(q.get('owner', ''), q.get('file', ''), expires))
                except ValueError:
                    pass
            authenticated = hmac.compare_digest(request.headers.get('authorization', '').encode(), ('Bearer ' + token).encode()) or browser_session_valid(request.cookies.get(SESSION_COOKIE, ''))
            if not ticket_ok and not authenticated:
                return JSONResponse({'detail': 'A local connection token is required'}, 401)
        response = await call_next(request)
        response.headers.update({'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-store', 'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({'detail': 'Unknown job, upload or tool'}, 404)

    @app.exception_handler(BioPackError)
    async def invalid(request, exc):
        return JSONResponse({'detail': str(exc), 'code': exc.code}, 422)

    @app.post('/api/session')
    def browser_session(request: Request):
        expires = int(time.time()) + SESSION_SECONDS
        response = JSONResponse({'status': 'connected', 'expires_in_seconds': SESSION_SECONDS})
        response.set_cookie(SESSION_COOKIE, f'{expires}.{browser_signature(expires)}', max_age=SESSION_SECONDS,
                            httponly=True, samesite='strict', secure=request.url.scheme == 'https', path='/api')
        return response

    @app.get('/api/health')
    def health():
        docker = {'status': 'not_requested', 'version': None}
        if not getattr(app.state,'sif_only',False):
            try:
                result = subprocess.run(['docker', 'version', '--format', '{{.Server.Version}}'], capture_output=True, text=True, timeout=5)
                docker = {'status': 'ready' if result.returncode == 0 else 'unavailable', 'version': result.stdout.strip()}
            except (OSError, subprocess.TimeoutExpired):
                docker = {'status': 'unavailable', 'version': None}
        selected=model_settings.public();provider=selected['provider']
        return {'version': __version__, 'sif_only':getattr(app.state,'sif_only',False), 'deployment': 'local-single-operator', 'core': getattr(app.state, 'core_setup', None), 'queue': {'enabled':start_worker,'alive':bool(getattr(queue,'thread',None) and queue.thread.is_alive()),'active_job':queue.active,'last_error':queue.last_error}, 'docker': docker, 'model': {'provider': provider,'model':selected['model'],'base_url':selected['base_url'],'has_api_key':selected['has_api_key'], 'availability': 'command_found_login_not_checked' if provider in ('codex', 'workbuddy') and shutil.which('codex' if provider == 'codex' else 'codebuddy') else 'configured_not_probed'}, 'target': {'os': 'linux', 'architecture': 'amd64', 'device': 'cpu', 'offline_execution': True}, 'max_upload_bytes': 512 * 1024 * 1024}

    @app.get('/api/codex-desktop')
    def desktop_probe():
        from biopack.packaging.codex_desktop import probe
        return probe()

    @app.get('/api/model-settings')
    def get_model_settings():
        return model_settings.public()

    @app.put('/api/model-settings')
    def save_model_settings(settings: SettingsInput):
        return model_settings.save(settings)

    @app.post('/api/model-settings/test')
    def test_model_settings(settings: SettingsInput):
        return model_settings.test(settings)

    @app.post('/api/model-settings/workbuddy-turn')
    def workbuddy_turn(settings: WorkBuddyTest):
        if not settings.use_credits:
            raise HTTPException(422, '请明确选择使用积分进行一次测试。')
        from biopack.packaging.workbuddy import test_turn
        return test_turn(settings.model)

    @app.get('/api/catalog')
    def list_catalog():
        return [{**{k: s.get(k) for k in ('contract_id', 'name', 'domains', 'priority', 'lifecycle', 'objective', 'validation_gaps', 'examples')},
                 'executable_checks':all(s.get('validators',{}).get(k) for k in ('input','output'))} for s in catalog()]

    @app.get('/api/advisor/catalog')
    def consultation_catalog():
        return advisor_metadata()

    @app.get('/api/advisor/conversations')
    def list_consultations():
        return consultations.list()

    @app.post('/api/advisor/conversations', status_code=201)
    def create_consultation(payload: ConversationInput):
        return consultations.create(payload.title)

    @app.get('/api/advisor/conversations/{key}')
    def get_consultation(key: str):
        return consultations.get(key)

    @app.post('/api/advisor/conversations/{key}/messages', status_code=202)
    def consultation_message(key: str, payload: MessageInput):
        try:return consultations.submit(key,payload)
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc

    @app.post('/api/advisor/conversations/{key}/handoff/{method_id}')
    def consultation_handoff(key: str, method_id: str):
        return consultations.handoff(key,method_id)

    @app.get('/api/interfaces/defaults')
    def interface_defaults():
        return default_pack()

    @app.post('/api/interfaces/check')
    def check_interfaces(payload: dict):
        text=payload.get('text','')
        if not isinstance(text,str) or len(text)>160000:raise HTTPException(422,'接口配置文本过大')
        try:
            config=yaml.safe_load(text) if text.strip() else {'version':'1.0.0','contracts':[]}
            if not isinstance(config,dict):raise ValueError('Interface configuration must be a YAML/JSON object')
            config={**config,'mode':payload.get('mode',config.get('mode','auto')),'description':payload.get('description',config.get('description',''))}
            config=validate_config(config)
        except (TypeError,ValueError,yaml.YAMLError) as exc:raise HTTPException(422,str(exc)) from exc
        return {'status':'passed','configuration':config,'contracts':[{'contract_id':s['contract_id'],'sha256':s['interface_sha256'],'input_roles':[x['role'] for x in s['inputs']],'output':s['outputs']['core'],'lifecycle':'draft'} for s in [compile_definition(d) for d in config.get('contracts',[])]],'scope':'结构与声明式规则检查通过；方法兼容性和实际执行另行验证'}

    @app.get('/api/contract')
    def get_contract(contract_id: str):
        return contract(contract_id)

    def bundles():
        return [library.public(row) for row in library.inventory(store)]

    @app.get('/api/bundles')
    def list_bundles():
        return bundles()

    @app.get('/api/environments')
    def environments(software: str = ''):
        from biopack.packaging.environments import list_environments
        require(len(software)<=200,'E_PARAMETER','Software filter too long')
        rows = list_environments(software)
        for row in rows:
            row['delivery_job_id'] = native_delivery_job(store, row)
        return rows

    @app.post('/api/environments/match')
    def match_environment(query: EnvironmentQuery):
        from biopack.packaging.environments import find_candidates
        requested=query.model_dump();requested['target']={'os':'linux','architecture':'amd64','device':requested.pop('device'),'python_environment':requested.pop('python_environment')}
        return {'candidates':find_candidates(requested),'scope':'Metadata matching only; availability, versions and new analysis must be verified before reuse'}

    @app.put('/api/bundles/{key}/organization')
    def organize_bundle(key: str, organization: library.Organization):
        if library.select(store,entry=key) is None:raise HTTPException(404,'Unknown library entry')
        return store.organize(key,organization.model_dump())

    @app.get('/api/methods')
    def list_methods():
        return method_library.studio_inventory(store, market.imported_images())

    def studio_method(key):
        return next((method for method in list_methods() if method['method_id'] == key), None)

    @app.put('/api/methods/{key}/organization')
    def organize_method(key: str, organization: method_library.MethodOrganization):
        method=studio_method(key)
        if method is None:raise HTTPException(404,'Unknown method')
        if organization.preferred_tool and organization.preferred_tool not in {c['tool_id'] for c in method['capabilities']}:
            raise HTTPException(422,'Preferred usage does not belong to this method')
        if organization.preferred_usage and organization.preferred_usage not in {u['usage_id'] for u in method.get('usages',[])}:
            raise HTTPException(422,'Preferred workflow does not belong to this method')
        return store.organize('method:'+key,organization.model_dump())

    @app.get('/api/methods/{key}/guide')
    def method_guide(key: str):
        method=studio_method(key)
        if method is None:raise HTTPException(404,'Unknown method')
        return {'markdown':method_library.guide(method)}

    @app.get('/api/data/inspect/{key}')
    def inspect_data(key: str):
        try:return data_prep.inspect(store,key)
        except (ValueError,OSError) as exc:raise HTTPException(422,str(exc)) from exc

    @app.post('/api/data/prepare')
    def prepare_data(payload: data_prep.Preparation):
        try:return data_prep.prepare(store,payload)
        except (ValueError,OSError) as exc:raise HTTPException(422,str(exc)) from exc

    @app.post('/api/data/request')
    def prepare_request(payload: data_prep.MatchRequest):
        try:return data_prep.create_request(store,payload)
        except (ValueError,OSError) as exc:raise HTTPException(422,str(exc)) from exc

    @app.get('/api/data/preparations')
    def prepared_history():
        paths=sorted((store.root/'prepared').glob('*/conversion.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:20]
        return [{'prepared_id':r['prepared_id'],'goal':r['goal'],'status':r['status'],'datasets':[{'id':d['id'],'name':d['name'],'shape':d['shape']} for d in r['datasets']]} for r in map(read_json,paths)]

    @app.get('/api/data/preparations/{key}')
    def prepared_detail(key: str):
        if not re.fullmatch('[0-9a-f]{32}',key):raise HTTPException(404,'Unknown preparation')
        path=within(store.root/'prepared',store.root/'prepared'/key/'conversion.json');report=read_json(path)
        if report['status']!='passed':raise HTTPException(422,'This preparation failed; create a corrected one')
        return {**report,'matches':data_prep.match(store,report)}

    @app.get('/api/data/preparations/{key}/recommendations')
    def prepared_recommendations(key: str):
        if not re.fullmatch('[0-9a-f]{32}',key):raise HTTPException(404,'Unknown preparation')
        report=read_json(within(store.root/'prepared',store.root/'prepared'/key/'conversion.json'))
        require(report['status']=='passed','E_CONVERSION','Preparation must pass first')
        for item in report['datasets']:
            path=within(store.root/'prepared'/key,store.root/'prepared'/key/item['descriptor']['path'])
            require(sha256(path)==item['descriptor']['sha256'],'E_CHECKSUM','Prepared dataset changed')
        return data_prep.recommendations(store,report)

    @app.get('/api/knowledge/index')
    def knowledge_index():
        from biopack.advisor.vector_index import MethodIndex
        return MethodIndex(store.root/'knowledge').ensure()[1]

    @app.post('/api/knowledge/refresh')
    def refresh_knowledge():
        from biopack.advisor.vector_index import MethodIndex
        from biopack.packaging.environments import list_environments
        index=MethodIndex(store.root/'knowledge')
        ingested=index.ingest_environments(list_environments())
        return {'ingested':ingested,'index':index.ensure()[1]}

    @app.post('/api/knowledge/search')
    def knowledge_search(payload: KnowledgeQuery):
        from biopack.advisor.vector_index import MethodIndex
        return MethodIndex(store.root/'knowledge').search(payload.query,payload.domains,payload.limit)

    @app.get('/api/workflows')
    def list_workflows():
        return [{**{k: w[k] for k in ('id', 'name', 'scope', 'validation', 'nodes')},
                 'sif_issue': bundle_sif_issue(w)} for w in workflows()]

    @app.post('/api/uploads', status_code=201)
    async def upload(file: UploadFile = File(...)):
        name = file.filename or ''
        if not name or len(name) > 180 or re.search(r'[\\/:\x00-\x1f]', name) or name.endswith((' ', '.')) or PureWindowsPath(name).is_reserved() or name in ('.', '..') or Path(name).suffix.lower() not in ALLOWED_UPLOADS:
            raise HTTPException(422, 'Unsupported or unsafe file name')
        key = uuid.uuid4().hex
        folder = store.root / 'uploads' / key
        folder.mkdir(parents=True)
        path = folder / name
        size = 0
        digest = hashlib.sha256()
        try:
            with path.open('wb') as output:
                while chunk := await file.read(1024 * 1024):
                    size += len(chunk)
                    if size > 512 * 1024 * 1024:
                        raise HTTPException(413, 'File exceeds 512 MiB local-console limit')
                    digest.update(chunk)
                    output.write(chunk)
            if not size:
                raise HTTPException(422, 'Empty upload')
            if path.suffix.lower() == '.pdf':
                with path.open('rb') as stream:
                    if not stream.read(1024).lstrip().startswith(b'%PDF-'):
                        raise HTTPException(422, 'File is not a PDF')
            record = {'id': key, 'name': name, 'sha256': digest.hexdigest(), 'size': size}
            store.add_upload(record)
            return record
        except Exception:
            path.unlink(missing_ok=True)
            raise
        finally:
            await file.close()

    @app.get('/api/uploads/{key}')
    def upload_metadata(key: str):
        return store.upload(key)

    def materialize(ids, folder):
        folder.mkdir(parents=True, exist_ok=True)
        result = {}
        names = set()
        for key in dict.fromkeys(ids):
            record = store.upload(key)
            if record['name'].casefold() in names:
                raise HTTPException(422, 'Duplicate uploaded filename; preserve unique request-relative names')
            names.add(record['name'].casefold())
            path = within(store.root / 'uploads', store.root / 'uploads' / key / record['name'])
            if sha256(path) != record['sha256']:
                raise HTTPException(422, 'Uploaded file checksum changed')
            target = folder / record['name']
            shutil.copyfile(path, target)
            result[key] = target
        return result

    def custom_requests(submission, folder):
        if not submission.request_ids:
            raise HTTPException(422, 'Upload at least one standard request JSON and its input files')
        paths = materialize(submission.data_ids + submission.request_ids, folder)
        requests = {}
        for key in submission.request_ids:
            path = paths[key]
            if path.suffix != '.json':
                raise HTTPException(422, 'A test request must be JSON')
            try:
                req = read_json(path)
                # Console upload layout is flat. It never follows a request to another host file.
                for descriptor in req['inputs'].values():
                    for field in ('path', 'index'):
                        if field not in descriptor:
                            continue
                        value = descriptor[field]
                        if not isinstance(value, str) or Path(value).name != value or re.search(r'[\\/:]', value):
                            raise HTTPException(422, 'Uploaded request input paths and indices must be plain relative filenames')
                        within(folder, folder / value)
                resources = req['execution']
                if resources.get('network') is not False or not 1 <= resources['cpus'] <= 8 or not 256 <= resources['memory_mb'] <= 16384 or not 1 <= resources['timeout_seconds'] <= 3600:
                    raise HTTPException(422, 'Local job limits: offline, 1–8 CPUs, 256–16384 MiB, 1–3600 seconds')
                from biopack.validation import validate_inputs
                validate_inputs(req, folder)
                requests.setdefault(req['contract_id'], []).append(str(path))
            except (KeyError, TypeError, ValueError) as exc:
                raise HTTPException(422, f'Invalid standard request: {exc}') from exc
        return requests

    @app.post('/api/jobs', status_code=201)
    def submit(submission: Submission):
        return submit_internal(submission)

    def submit_internal(submission, reserved_job_id=None):
        if getattr(app.state,'sif_only',False):
            if submission.mode in ('package','environment') and submission.image_format!='sif':
                raise HTTPException(422, '此工作区仅支持 SIF 构建')
            if submission.mode in ('run','workflow') and submission.runtime=='docker':
                raise HTTPException(422, '此工作区仅支持 Apptainer 或 Singularity')
        if submission.mode == 'package' and submission.image_format!='sif' and getattr(app.state, 'core_setup', {}).get('status', 'ready') != 'ready':
            raise HTTPException(409, '服务器基础镜像尚未就绪，请在运行位置查看状态')
        config=validate_config(submission.interfaces)
        if submission.mode=='run':
            selected_bundle=library.select(store,entry=submission.bundle_id,tool=submission.tool_id)
            if selected_bundle:config=read_json(selected_bundle['_bundle_path']).get('interface_configuration',config)
        with interface_scope(config):return submit_scoped(submission, reserved_job_id)

    def submit_scoped(submission, reserved_job_id=None):
        data = submission.model_dump()
        selected = model_settings.snapshot() if submission.mode in ('package','classify','environment') else None
        if selected:
            data['selected_model']={k:selected['model'].get(k) for k in ('provider','model','base_url','response_mode')}
            data['model_settings_revision']=selected['revision']
            data['model_credential_id']=selected.get('credential_id')
        if submission.mode not in ('run', 'workflow') and (not submission.goal.strip() or not (submission.repositories or submission.pdf_ids)):
            raise HTTPException(422, 'A goal and at least one PDF or GitHub repository are required')
        if submission.mode == 'workflow' and (submission.validation != 'builtin' or submission.data_ids or submission.request_ids or submission.repositories or submission.pdf_ids):
            raise HTTPException(422, 'This workflow action runs its registered small-data example; use standard per-node requests for other inputs')
        if submission.validation == 'builtin' and (submission.data_ids or submission.request_ids):
            raise HTTPException(422, 'Select uploaded validation to use uploaded data')
        base = cfg.get('base_image', 'biopack/core:0.1.0')
        if submission.mode == 'package' and submission.image_format!='sif' and os.environ.get('BIOPACK_OFFLINE_SHA256') and base == 'biopack/core:0.1.0':
            from biopack.web.core_setup import local_core
            app.state.core_setup = local_core(store.root)
            base = app.state.core_setup['tag']
        job = store.get(reserved_job_id) if reserved_job_id else store.create(data)
        if reserved_job_id:
            require(job['status']=='preparing','E_CANCELLED','Preparation is no longer active')
            data={**job['payload'],**data}
            store.update_payload(job['id'],data)
        folder = store.root / 'jobs' / job['id']
        folder.mkdir(parents=True)
        try:
            requests = custom_requests(submission, folder / 'inputs') if submission.validation == 'uploaded' else {}
            if submission.mode == 'workflow':
                choices = [w for w in workflows() if w['id'] == submission.workflow_id]
                if len(choices) != 1: raise HTTPException(422, 'Select a registered workflow')
                item = choices[0]
                if submission.runtime in ('apptainer', 'singularity'):
                    issue = bundle_sif_issue(item, verify=True)
                    if issue:
                        raise HTTPException(422, f"{issue['code']} · {issue['node']} · SIF missing or inconsistent. Restore the verified delivery before retrying.")
                data.update(manifest=item['manifest'], manifest_sha256=item['manifest_sha256'], workflow_scope=item['scope'])
            elif submission.mode == 'run':
                tool=library.select(store,entry=submission.bundle_id,tool=submission.tool_id)
                if tool is None:
                    raise HTTPException(422, 'Select a delivered bundle from the library')
                if submission.tool_id and submission.tool_id!=tool['tool_id']:raise HTTPException(422,'Selected tool and bundle do not match')
                bundle_path=Path(tool['_bundle_path'])
                data.update(tool_id=tool['tool_id'],bundle_id=tool['entry_id'],bundle=str(bundle_path),bundle_sha256=sha256(bundle_path))
                store.update_payload(job['id'],{**job['payload'],'mode':data['mode'],'tool_id':tool['tool_id'],'bundle_id':tool['entry_id'],
                    'tool_title':tool['organization'].get('title') or tool['default_title'],'contract_id':tool['contract_id']})
                if submission.runtime=='docker' and tool.get('image_format')=='sif':
                    raise HTTPException(422,'SIF-only delivery requires Apptainer or Singularity')
                if submission.runtime!='docker' and not tool['has_sif']:raise HTTPException(422,'This delivery has no native SIF')
                if requests:
                    matching = requests.get(tool['contract_id'], [])
                    if len(matching) != 1 or sum(map(len, requests.values())) != 1:
                        raise HTTPException(422, 'Run mode needs exactly one request matching the selected contract')
                    data['request'] = matching[0]
                else:
                    examples = library.examples(bundle_path,read_json(bundle_path))
                    if not examples:
                        raise HTTPException(422, 'No builtin test for this contract; upload a standard request')
                    data['request'] = str(examples[0]['path'])
            else:
                pdfs = materialize(submission.pdf_ids, folder / 'papers')
                if any(p.suffix.lower() != '.pdf' for p in pdfs.values()):
                    raise HTTPException(422, 'Paper sources must be PDF files')
                sources = [{'id': f'repository{i}', 'kind': 'repository', 'url': r.url, 'revision': r.revision, 'transport': 'git' if r.url.startswith('https://git.bioconductor.org/') else 'archive'} for i, r in enumerate(submission.repositories)]
                sources += [{'id': f'paper{i}', 'kind': 'pdf', 'path': str(path)} for i, path in enumerate(pdfs.values())]
                manifest = {'goal': submission.goal, 'target': {'os': 'linux', 'architecture': 'amd64', 'device': 'cpu', 'offline': True}, 'sources': sources, 'validation_requests': requests}
                (folder / 'sources.yaml').write_text(yaml.safe_dump(manifest, allow_unicode=True), encoding='utf-8')
                job_config=copy.deepcopy(cfg);job_config['model']=selected['model'];job_config['interfaces']=submission.interfaces;job_config['environment_reuse']=submission.environment_reuse
                job_config['image_format']=submission.image_format
                if submission.image_format=='sif':
                    job_config.update(shared_images='off',environment_reuse='off')
                if submission.mode == 'package':
                    job_config['base_image'] = base
                job_config['knowledge_index_root']=str(store.root/'knowledge')
                if data.get('benchmark_study_id'):
                    job_config['benchmark_cross_source']=bool(data.get('benchmark_cross_source'))
                    job_config['shared_images']='compatible' if data.get('benchmark_cross_source') else 'off'
                (folder / 'agent.yaml').write_text(yaml.safe_dump(job_config, sort_keys=False), encoding='utf-8')
            if submission.mode in ('run', 'workflow'):
                helper = None if submission.mode=='run' and tool.get('image_format')=='sif' else _runtime_helper(submission.runtime)
                if helper:
                    data['runtime_helper'] = helper
            write_json(folder / 'job.json', data)
            store.transition(job['id'], 'preparing', 'queued')
        except Exception as exc:
            store.transition(job['id'], 'preparing', 'rejected', {'error': {'code': getattr(exc, 'code', 'E_SUBMISSION'), 'message': str(getattr(exc, 'detail', exc))}})
            raise
        return store.get(job['id'])

    @app.get('/api/jobs')
    def list_jobs():
        result=[]
        for j in store.list():
            row={k:j[k] for k in ('id','created','updated','status','payload')}
            row['contracts']=[j['payload']['contract_id']] if j['payload'].get('contract_id') else []
            row['title']=j['payload'].get('tool_title') or j['payload'].get('goal') or j['payload'].get('tool_id') or '分析任务'
            path=store.root/'jobs'/j['id']/'output/classification.json'
            if path.is_file():
                try:
                    caps=read_json(path).get('capabilities',[])
                    row['contracts']=list(dict.fromkeys(c['contract_id'] for c in caps if c.get('contract_id')))
                    if caps:row['title']=' / '.join(c.get('name') or c['capability_id'] for c in caps)
                except (OSError,ValueError,KeyError,TypeError):pass
            result.append(row)
        return result

    @app.get('/api/jobs/{key}')
    def get_job(key: str):
        job = store.get(key)
        folder = store.root / 'jobs' / key
        events = []
        for line in read_tail(folder / 'output/events.jsonl').splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
        job['events'] = events
        job['log'] = read_tail(folder / 'worker.log')
        for filename in ('state.json', 'classification.json', 'environment-plan.json', 'diagnostics.json', 'workflow.json', 'evidence-index.json', 'contract-plans.json'):
            try:
                job[filename.removesuffix('.json')] = read_json(folder / 'output' / filename)
            except (OSError, ValueError):
                pass
        try:
            job['method_knowledge']=read_json(folder/'output/sources/sources.json').get('method_knowledge',[])
        except (OSError,ValueError):pass
        if 'diagnostics' not in job and 'classification' in job:
            from biopack.packaging.diagnostics import diagnose
            try:
                source_report = read_json(folder / 'output/sources/sources.json')
            except (OSError, ValueError):
                source_report = {}
            job['diagnostics'] = diagnose(job['classification'], source_report, job.get('state'))
        if 'classification' in job or job.get('payload',{}).get('mode')=='environment':
            from biopack.packaging.readiness import readiness
            try: source_report=read_json(folder/'output/sources/sources.json')
            except (OSError,ValueError):source_report={}
            job['readiness']=readiness(job.get('classification'),source_report,job.get('state'))
        # Model traces can contain submitted paper text. Only operational metadata is exposed here.
        model_root=folder/'model' if job['payload'].get('mode') in ('workbench_plan','benchmark_plan') else folder/'output/model'
        calls = sorted(model_root.glob('*/response.json'))
        job['model_responses'] = 0
        try:
            job['model_usage'] = read_json(model_root / 'usage.json')
            job['model_responses'] = sum(c.get('status') == 'passed' for c in job['model_usage'].get('calls', []))
        except (OSError, ValueError):
            pass
        log_paths = []
        for pattern in ('model/*/stderr.log', 'methods/*/attempt-*/build.log', 'methods/*/attempt-*/test-*/logs/error.log', 'methods/*/sif.log', '*/build.log', '*/probe-*.log', '*/sif.log'):
            log_paths.extend((folder / 'output').glob(pattern))
        recent = sorted(log_paths, key=lambda p: p.stat().st_mtime)[-3:]
        job['operational_logs'] = [{'path': p.relative_to(folder / 'output').as_posix(), 'tail': read_tail(within(folder, p), 6000)} for p in recent]
        if job['status'] == 'running':
            output = folder / 'output'
            job['stage'] = events[-1]['stage'] if events else 'starting'
            if job['payload']['mode'] == 'workbench_plan':
                job['stage']='model_planning'
            elif job['payload']['mode'] == 'workbench_check':
                job['stage']='checking_inputs'
            elif job['payload']['mode'] == 'workflow':
                job['stage'] = 'running_workflow'
            elif (output / 'classification.json').exists():
                job['stage'] = 'generating_building_testing'
            elif (output / 'sources/sources.json').exists():
                job['stage'] = 'classifying'
            elif output.exists():
                job['stage'] = 'resolving_sources'
        else:
            job['stage'] = job['status']
        return job

    @app.get('/api/jobs/{key}/evidence')
    def job_evidence(key: str, q: str, source: str | None = None, revision: str | None = None, limit: int = 8):
        store.get(key)
        require(0 < len(q) <= 2000, 'E_PARAMETER', 'Evidence query must contain 1..2000 characters')
        from biopack.packaging.evidence import query_index
        folder=within(store.root/'jobs',store.root/'jobs'/key/'output'/'evidence.sqlite3').parent
        return query_index(folder,q,source,revision,limit)

    @app.post('/api/jobs/{key}/cancel')
    def cancel_job(key: str):
        return queue.cancel(key)

    @app.get('/api/jobs/{key}/relations')
    def job_relations(key: str, node: str, depth: int = 1, limit: int = 40):
        store.get(key)
        from biopack.packaging.evidence import related_records
        folder=within(store.root/'jobs',store.root/'jobs'/key/'output'/'evidence.sqlite3').parent
        return related_records(folder,node,depth,limit)

    def artifact_map(owner):
        if owner.startswith('prepared:'):
            key=owner[9:]
            if not re.fullmatch('[0-9a-f]{32}',key):raise HTTPException(404,'Unknown prepared data')
            folder=store.root/'prepared'/key
            if not folder.is_dir():raise HTTPException(404,'Unknown prepared data')
            return {p.name:within(folder,p) for p in folder.iterdir() if p.is_file() and p.suffix in ('.json','.h5ad')}
        if owner.startswith('entry:'):
            entry=library.select(store,entry=owner[6:])
            if entry is None:raise HTTPException(404,'Unknown library entry')
            path=Path(entry['_bundle_path'])
            return {p.relative_to(path.parent).as_posix():p for p in bundle_files(path)}
        if owner.startswith('workflow:'):
            item = next((w for w in workflows() if w['id'] == owner[9:]), None)
            if item is None: raise HTTPException(404, 'Unknown workflow')
            # Only local-operator registry entries can declare delivery paths.
            # HTTP requests select a registered ID, never a filesystem path.
            paths = [Path(p).resolve() for p in item.get('delivery_files', [])]
            return {p.name: p for p in paths if p.is_file()}
        if owner.startswith('bundle:'):
            tool = next((t for t in tools_registry() if t['tool_id'] == owner[7:] and t.get('bundle')), None)
            if tool is None:
                raise HTTPException(404, 'Unknown bundle')
            path = Path(tool['bundle']).resolve()
            return {p.relative_to(path.parent).as_posix(): p for p in bundle_files(path)}
        store.get(owner)
        folder = store.root / 'jobs' / owner
        result = {}
        for name in ('completion.json', 'output/result.json', 'output/provenance.json', 'output/classification.json', 'output/environment-plan.json', 'output/state.json', 'output/diagnostics.json', 'output/interface-resolution.json', 'output/interface-configuration.json', 'output/method-manual.json', 'output/METHODS.md'):
            if (folder / name).is_file():
                result[name] = within(folder, folder / name)
        output = folder / 'output'
        if store.get(owner)['payload'].get('mode')=='environment':
            plan=output/'native-environment-plan.json'
            if plan.is_file():result[plan.relative_to(folder).as_posix()]=within(folder,plan)
            for receipt in output.glob('*/environment-receipt.json'):
                for name in ('environment-receipt.json','software-inventory.json','image-artifacts.json','export.json','Dockerfile','Apptainer.def','build-context.zip','image.docker.tar','image.sif','USAGE.md','native-request.example.json','build.log','sif.log'):
                    p=receipt.parent/name
                    if p.is_file():result[p.relative_to(folder).as_posix()]=within(folder,p)
                for p in receipt.parent.glob('probe-*.log'):result[p.relative_to(folder).as_posix()]=within(folder,p)
        for p in output.glob('sources/*/method-knowledge.json'):
            result[p.relative_to(folder).as_posix()]=within(folder,p)
        if (output / 'workflow.json').is_file():
            result['output/workflow.json'] = within(folder, output / 'workflow.json')
            for node in read_json(output / 'workflow.json')['nodes']:
                if not re.fullmatch('[a-zA-Z][a-zA-Z0-9_-]*', node): continue
                for p in (output / node / 'result').glob('*'):
                    if p.is_file() and p.suffix in ('.h5ad', '.tsv', '.json'):
                        result[p.relative_to(folder).as_posix()] = within(folder, p)
        for p in output.glob('task_proposals/*.json'):
            result[p.relative_to(folder).as_posix()] = within(folder, p)
        for path in output.glob('methods/*/bundle.json'):
            for p in bundle_files(path):
                result[p.relative_to(folder).as_posix()] = within(folder, p)
        for reference in output.glob('methods/*/reuse.json'):
            result[reference.relative_to(folder).as_posix()]=within(folder,reference)
            receipt=read_json(reference)
            if receipt.get('status')=='reused_capability':
                from biopack.packaging.environments import resolve_reused_bundle
                try:
                    path=resolve_reused_bundle(receipt)
                    for p in bundle_files(path):
                        result['reused/'+reference.parent.name+'/'+p.relative_to(path.parent).as_posix()]=p
                except (OSError,BioPackError,KeyError):pass
        for p in output.glob('methods/*/attempt-*/environment-reuse.json'):
            result[p.relative_to(folder).as_posix()]=within(folder,p)
        if (output / 'result.json').is_file():
            for p in output.iterdir():
                if p.is_file() and p.suffix in ('.h5ad', '.tsv', '.csv', '.json', '.bed'):
                    result[p.relative_to(folder).as_posix()] = within(folder, p)
        return result

    @app.get('/api/artifacts')
    def artifacts(owner: str):
        return [{'name': name, 'size': p.stat().st_size} for name, p in artifact_map(owner).items()]

    @app.post('/api/download-ticket')
    def ticket(owner: str, file: str):
        if file not in artifact_map(owner):
            raise HTTPException(404, 'Artifact unavailable')
        expires = int(time.time()) + 300
        return {'url': '/api/download?' + urlencode({'owner': owner, 'file': file, 'expires': expires, 'signature': sign(owner, file, expires)}), 'expires': expires}

    @app.get('/api/download')
    def download(owner: str, file: str):
        mapping = artifact_map(owner)
        if file not in mapping:
            raise HTTPException(404, 'Artifact unavailable')
        return FileResponse(mapping[file], filename=mapping[file].name, media_type='application/octet-stream')

    from biopack.web.benchmark_prep import Benchmarks,Preparation as BenchmarkPreparation
    benchmarks=Benchmarks(store,lambda body,folder:custom_requests(Submission(mode='run',validation='uploaded',request_ids=body.request_ids,data_ids=body.data_ids),folder))
    app.state.benchmarks=benchmarks

    @app.get('/api/benchmarks')
    def benchmark_list():return benchmarks.list()

    @app.post('/api/benchmarks',status_code=201)
    def benchmark_prepare(payload: BenchmarkPreparation):return benchmarks.prepare(payload)

    @app.get('/api/benchmarks/{key}')
    def benchmark_get(key: str):return benchmarks.get(key)

    @app.get('/api/benchmarks/{key}/export')
    def benchmark_export(key: str):return FileResponse(benchmarks.export(key),filename='biopack-benchmark-'+key[:8]+'.zip',media_type='application/zip')

    from biopack.web.benchmark_studies import Studies,StudyInput
    studies=Studies(store,queue,model_settings,cfg,submit_internal,Submission,materialize,
        lambda body,folder:custom_requests(Submission(mode='run',validation='uploaded',request_ids=body.request_ids,data_ids=body.data_ids),folder))
    app.state.benchmark_studies=studies

    @app.get('/api/benchmark-studies')
    def study_list():return studies.list()

    @app.post('/api/benchmark-studies',status_code=201)
    def study_create(payload: StudyInput):return studies.create(payload)

    @app.get('/api/benchmark-studies/{key}')
    def study_get(key: str):return studies.get(key)

    @app.post('/api/benchmark-studies/{key}/build')
    def study_build(key: str):return studies.build(key)

    @app.post('/api/benchmark-studies/{key}/cancel')
    def study_cancel(key: str):return studies.cancel(key)

    @app.get('/api/benchmark-studies/{key}/export')
    def study_export(key: str):
        from biopack.web.benchmark_export import export_study
        path=export_study(studies,key)
        return FileResponse(path,filename='biopack-method-set-'+key[:8]+'.tar',media_type='application/x-tar')

    from biopack.workbench.service import Workbench
    from biopack.workbench.routes import install
    workbench=Workbench(store,queue,model_settings,cfg,submit_internal,Submission,custom_requests,get_job,job_evidence,artifacts,ticket)
    app.state.workbench=workbench
    install(app,workbench,upload,artifact_map)
    @app.get('/')
    @app.get('/index.html')
    @app.get('/workbench.html')
    @app.get('/preparation.html')
    def studio():
        return FileResponse(Path(__file__).parent / 'static' / 'studio.html')
    app.mount('/', StaticFiles(directory=Path(__file__).parent / 'static', html=True), name='console')
    return app
