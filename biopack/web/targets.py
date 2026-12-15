"""Studio workspace selection. A route always identifies one service, even across tabs."""
import hashlib
import os
from pathlib import Path
import re
import sys
import threading
import time
from typing import Literal
import uuid
from zipfile import BadZipFile, ZipFile

import httpx
import psutil
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from biopack import __version__, process
from biopack.common import ROOT, BioPackError, read_json, require, write_json


class Selection(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    mode: Literal['local', 'ssh']
    sif_only: bool = False
    root: str = Field(min_length=1, max_length=1024)
    host: str = Field(default='', max_length=255)
    port: int = Field(default=22, ge=1, le=65535, strict=True)


class ConnectionRequest(Selection):
    """Ephemeral input. Only the public Selection is ever used as a workspace."""
    model_config = ConfigDict(str_strip_whitespace=False)
    password: SecretStr | None = Field(default=None, exclude=True, repr=False)


def deploy_wheel():
    name = f'biopack_rna_atac-{__version__}-py3-none-any.whl'
    configured = os.environ.get('BIOPACK_DEPLOY_WHEEL')
    if configured:
        wheel = Path(configured)
    else:
        wheel = ROOT / 'dist' / 'BioPack-Web-r10.9-public' / name
        if not wheel.is_file():
            wheel = ROOT / 'dist' / 'BioPack-Web-r10.9' / name
    require(wheel.name == name and wheel.is_file(), 'E_DEPLOY_WHEEL',
            f'请使用完整的 R10.9 启动包，或将 BIOPACK_DEPLOY_WHEEL 指向 {name}')
    try:
        with ZipFile(wheel) as package:
            # Never substitute a local working tree or an earlier build with the same version.
            for relative in ('__init__.py', 'desktop_service.py', 'web/app.py', 'web/remote.py',
                             'web/_remote_setup.py', 'web/_remote_python.py', 'web/_ssh_askpass.py',
                             'web/core_setup.py', 'web/targets.py', 'web/codex_relay.py',
                             'workbench/history.py', 'workbench/routes.py', 'workbench/store.py',
                             'packaging/image_build.py', 'packaging/controller.py', 'packaging/native_environment.py',
                             'packaging/codex_desktop.py', 'packaging/model.py', 'web/model_settings.py',
                             'web/market.py', 'web/method_library.py', 'market/pull.py', 'market/published.json'):
                require(package.read('biopack/' + relative) == (Path(__file__).parents[1] / relative).read_bytes(),
                        'E_DEPLOY_WHEEL', '当前控制端与部署包不一致，请重新构建或使用完整启动包')
    except (OSError, KeyError, BadZipFile) as exc:
        raise BioPackError('E_DEPLOY_WHEEL', '部署包不完整，请检查 wheel') from exc
    return wheel.resolve()


def local_path(value, default):
    # Reject network shares and device paths before any filesystem access.
    require(not value.startswith(('\\\\', '//')) and not re.search(r'[\x00-\x1f]', value),
            'E_WORKSPACE_PATH', '请使用本机绝对路径')
    path = Path(value)
    require(path.is_absolute() and '..' not in path.parts, 'E_WORKSPACE_PATH', '请填写完整的本机绝对路径')
    if os.name == 'nt':
        require(not any(re.search(r'[:*?"<>|]|[. ]$', p) or Path(p).is_reserved()
                        for p in path.parts[1:]), 'E_WORKSPACE_PATH', '无效的 Windows 路径')
    root = path.resolve()
    if root == default:
        return root
    require(root == path and root != Path(root.anchor) and not root.is_relative_to(ROOT)
            and not root.is_relative_to(default) and not default.is_relative_to(root),
            'E_WORKSPACE_PATH', '请选择独立目录，避开软件源码、符号链接和当前工作区')
    return root


def initialize(root):
    marker = root / '.biopack-workspace'
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != 'nt':
        require(root.stat().st_uid == os.getuid() and not root.stat().st_mode & 0o077,
                'E_WORKSPACE_PATH', '请选择仅当前用户有权访问的目录（0700）')
    if not any(root.iterdir()):
        with marker.open('x', encoding='ascii') as stream:
            stream.write('biopack-studio-v1')
    require(marker.is_file() and not marker.is_symlink() and marker.stat().st_size == len(b'biopack-studio-v1')
            and marker.read_bytes() == b'biopack-studio-v1', 'E_WORKSPACE_PATH',
            '请选择空目录或从本页面创建的 BioPack 工作区。原目录已保留。')
    for p in (root/'state', root/'state'/'token', root/'connection.json', root/'service.lock'):
        require(p.resolve() == p, 'E_WORKSPACE_PATH', '工作区不能指向外部文件')
    probe = root / ('.write-' + uuid.uuid4().hex)
    with probe.open('xb'):
        pass
    probe.unlink()


class LocalService:
    def __init__(self, root, record):
        require(record['kind'] == 'biopack-desktop-service' and record['data_dir'] == str(root)
                and re.fullmatch(r'http://127\.0\.0\.1:\d{1,5}', record['url']),
                'E_WORKSPACE_SERVICE', '工作区服务信息不匹配')
        self.pid = record['pid']
        self.created = record['created']
        self.url, self.token = record['url'], record['token']
        self.root = str(root)

    def alive(self):
        try:
            proc = psutil.Process(self.pid)
            args = proc.cmdline()
            return (proc.create_time() == self.created and 'biopack.desktop_service' in args
                    and '--workspace-only' in args and self.root in args)
        except (psutil.Error, ValueError, TypeError):
            return False

    def close(self):
        # The child alone decides if it is idle enough to stop.
        if self.alive():
            try:
                httpx.post(self.url + '/api/desktop/stop', headers=auth(self), timeout=2, trust_env=False)
            except httpx.HTTPError:
                pass


def auth(service):
    return {'Authorization': 'Bearer ' + service.token}


def check(service):
    if service.alive():
        try:
            response = httpx.get(service.url + '/api/desktop/status', headers=auth(service),
                                 timeout=4, trust_env=False)
            if response.status_code == 200:
                status = response.json()
                return (status.get('kind') == 'biopack-desktop-service'
                        and status.get('version') == __version__ and status.get('data_dir') == service.root)
        except (httpx.HTTPError, ValueError, AttributeError):
            pass
    return False


def start_local(root):
    initialize(root)
    connection = root / 'connection.json'

    def existing():
        try:
            service = LocalService(root, read_json(connection))
            if service.alive():
                return service
        except (OSError, ValueError, TypeError, KeyError):
            pass
        return None

    service = existing()
    child = None
    if service is None:
        # Never import modules from the user-selected storage directory.
        env = {k: v for k, v in os.environ.items() if k not in
               ('BIOPACK_MODEL_API_KEY', 'BIOPACK_JOB_MODEL_API_KEY', 'PYTHONPATH', 'BIOPACK_CODEX_RELAY_ROOT')}
        child = process.Popen([sys.executable, '-m', 'biopack.desktop_service',
                               '--data-dir', str(root), '--workspace-only'],
                              cwd=Path(__file__).resolve().parents[2], env=env,
                              stdin=process.DEVNULL, stdout=process.DEVNULL, stderr=process.DEVNULL,
                              creationflags=getattr(process, 'CREATE_NO_WINDOW', 0),
                              **({'umask': 0o022} if os.name == 'posix' else {}))
    # Cold Windows imports under disk contention can take over a minute.
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        service = existing()
        if service and check(service):
            return service
        if child and child.poll() is not None:
            break
        time.sleep(.25)
    raise BioPackError('E_WORKSPACE_SERVICE', '工作区服务未就绪，请检查目录权限或是否已由其他版本打开')


class Targets:
    def __init__(self, state, default):
        self.default = Path(default).resolve()
        self.file = Path(state) / 'studio-targets.json'
        self.services = {}
        self.lock = threading.Lock()
        self.initial = Selection(mode='local', root=str(self.default))
        self.selected = self.initial
        self.recent = {'local': self.initial}
        if self.file.is_file():
            try:
                data = read_json(self.file)
                self.recent.update({k: Selection.model_validate(v) for k, v in data['recent'].items()
                                    if k in ('local', 'ssh')})
                self.selected = self.recent[data['selected']]
            except (KeyError, OSError, ValueError, AttributeError, TypeError):
                # Never silently redirect writes when the persisted selection is broken.
                self.selected = None

    def key(self, selection):
        if selection == self.initial:
            return 'default'
        key=selection.model_dump_json(exclude={'sif_only'} if not selection.sif_only else set())
        return hashlib.sha256(key.encode()).hexdigest()[:24]

    def describe(self, selection):
        if selection is None:
            return None
        key = self.key(selection)
        live = key == 'default' or (key in self.services and self.services[key].alive())
        return {**selection.model_dump(), 'id': key, 'connected': live}

    def choices(self):
        return {'default': str(self.default), 'selected': self.describe(self.selected),
                'recent': {k: self.describe(v) for k, v in self.recent.items()}}

    def connect(self, selection: Selection, password: SecretStr | None = None):
        if password:
            require(selection.mode == 'ssh' and len(password.get_secret_value().encode('utf-8')) <= 1023 and
                    not re.search(r'[\x00\r\n]', password.get_secret_value()),
                    'E_REMOTE_PASSWORD', '仅远程连接可使用密码。请输入单行 SSH 账号密码，最长 1023 个 UTF-8 字节。')
        if not self.lock.acquire(blocking=False):
            raise HTTPException(409, '正在切换工作区，请稍后重试')
        try:
            if selection.mode == 'local':
                root = local_path(selection.root, self.default)
                selection = Selection(mode='local', root=str(root))
            else:
                from biopack.web.remote import validate_remote
                selection.root = validate_remote(selection.host, selection.port, selection.root)
            key = self.key(selection)
            if key != 'default':
                service = self.services.get(key)
                # An explicit password always authenticates. A failed attempt
                # must not silently reuse or tear down a working connection.
                if password or service is None or not check(service):
                    previous = service if password else None
                    if service and not password:
                        self.services.pop(key).close()
                    if selection.mode == 'ssh':
                        from biopack.web.remote import connect_remote
                        args = (selection.host, selection.port, selection.root, deploy_wheel())
                        opts={'sif_only':True} if selection.sif_only else {}
                        if password:opts['password']=password.get_secret_value()
                        service = connect_remote(*args, **opts)
                    else:
                        service = start_local(root)
                    if not check(service):
                        service.close()
                        raise BioPackError('E_WORKSPACE_SERVICE', '目标工作区未就绪或版本不一致')
                    self.services[key] = service
                    if previous and previous is not service:
                        previous.close()
            recent = {**self.recent, selection.mode: selection}
            temp = self.file.with_suffix('.tmp')
            write_json(temp, {'selected': selection.mode, 'recent': {k: v.model_dump() for k, v in recent.items()}})
            temp.chmod(0o600)
            os.replace(temp, self.file)
            self.selected, self.recent = selection, recent
            return self.describe(selection)
        except (OSError, RuntimeError, ValueError, process.SubprocessError) as exc:
            raise BioPackError('E_WORKSPACE', '工作区不可用，请检查路径、权限和服务状态') from exc
        finally:
            self.lock.release()

    def close(self):
        with self.lock:
            for service in self.services.values():
                service.close()
            self.services.clear()

    def install(self, app):
        app.get('/api/targets')(self.choices)

        @app.post('/api/targets')
        async def select(request: Request):
            # FastAPI validation details can echo invalid input, including a
            # malformed password. Validate this body without returning inputs.
            if request.headers.get('content-type','').split(';')[0].strip().lower() != 'application/json':
                raise HTTPException(415, '请使用 JSON 提交连接设置。')
            try:
                payload = ConnectionRequest.model_validate_json(await request.body())
                selection = Selection.model_validate(payload.model_dump())
            except ValueError:
                raise HTTPException(422, '请检查主机、端口、密码和工作区目录。') from None
            return await run_in_threadpool(self.connect, selection, payload.password)

        @app.delete('/api/targets/{key}')
        def disconnect(key: str):
            with self.lock:
                service = self.services.pop(key, None)
                if service:
                    service.close()
            return {'connected': False}

        @app.get('/api/targets/{key}/codex-desktop')
        def desktop(key: str):
            from biopack.packaging.codex_desktop import probe
            service = self.services.get(key)
            relay = getattr(service, 'relay', None)
            return {**probe(), 'connected': bool(relay and not relay.stop.is_set() and service.alive())}

        @app.api_route('/api/targets/{key}/{path:path}', methods=['GET', 'POST', 'PUT', 'DELETE', 'HEAD'])
        async def forward(key: str, path: str, request: Request):
            service = self.services.get(key)
            if service is None or not service.alive():
                raise HTTPException(503, '工作区已断开，请重新连接。请求未转到默认工作区。')
            from biopack.web.remote import Remote
            if isinstance(service, Remote) and (path, request.method) in (
                    ('model-settings', 'PUT'), ('model-settings/test', 'POST')):
                from biopack.web.model_settings import SettingsInput
                from biopack.packaging.codex_desktop import probe, validate_model
                from biopack.web.codex_relay import DesktopRelay
                try:
                    settings = SettingsInput.model_validate_json(await request.body())
                except ValueError:
                    raise HTTPException(422, '请检查模型设置。') from None
                enabled = settings.provider == 'codex_desktop'
                if enabled:
                    validate_model(settings.model.strip())
                    require(not settings.api_key and not settings.base_url, 'E_MODEL_CONFIG', '请移除密钥和 Base URL。')
                    status = await run_in_threadpool(probe)
                    if request.method == 'POST':
                        return status
                    require(status['available'], 'E_CODEX_DESKTOP', status['message'])
                if request.method == 'PUT':
                    response = await proxy(request, service, path)
                    if response.status_code == 200:
                        def switch():
                            with self.lock:
                                require(self.services.get(key) is service and service.alive(),
                                        'E_CODEX_RELAY', '请重新连接工作区。')
                                if service.relay:
                                    service.relay.close()
                                    service.relay = None
                                if enabled:
                                    service.relay = DesktopRelay(service, settings.model.strip())
                                    service.relay.start()
                        try:
                            await run_in_threadpool(switch)
                        except BaseException:
                            await response.background()
                            raise
                    return response
            return await proxy(request, service, path)


async def proxy(request, service, path):
    # No generic URL forwarding, cookie propagation, redirects, or remote HTML in the console origin.
    if (path.split('/')[0] not in {'health', 'methods', 'method-usage', 'model-settings', 'advisor', 'market',
            'projects', 'jobs', 'uploads', 'conversion-inputs', 'conversion-component', 'conversions',
            'artifacts', 'download-ticket', 'download'}
            or any(x in ('', '.', '..') for x in path.split('/')) or re.search(r'[\\%?#\x00-\x1f]', path)):
        raise HTTPException(404, 'Unknown workspace route')
    url = httpx.URL(service.url + '/api/' + path).copy_with(query=request.scope['query_string'])
    headers = {k: v for k, v in request.headers.items()
               if k in ('content-type', 'content-length', 'range', 'if-range')}
    client = httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(960, connect=5))
    body = request.stream() if request.method not in ('GET', 'HEAD') else None
    response = None

    async def release():
        if response is not None:
            await response.aclose()
        await client.aclose()

    try:
        upstream = client.build_request(request.method, url, headers={**auth(service), **headers,
                                         'Accept-Encoding': 'identity'}, content=body)
        response = await client.send(upstream, stream=True)
        if response.is_redirect:
            raise HTTPException(502, 'Unexpected workspace redirect')
        if path == 'download-ticket' and response.status_code == 200:
            # Give API clients a complete, target-bound path too. Only accept the
            # expected relative route from the service, never an external URL.
            try:
                await response.aread()
                ticket = response.json()
                if not isinstance(ticket['url'], str) or not ticket['url'].startswith('/api/download?'):
                    raise ValueError
                ticket['url'] = request.url.path.removesuffix('/download-ticket') + ticket['url'][4:]
                return JSONResponse(ticket)
            except (ValueError, TypeError, KeyError) as exc:
                raise HTTPException(502, 'Invalid download ticket') from exc
            finally:
                await release()
        allowed = ('content-length', 'content-range', 'accept-ranges', 'last-modified', 'etag')
        result = {k: v for k, v in response.headers.items() if k in allowed}
        if response.headers.get('content-type', '').split(';')[0] == 'application/json':
            result['content-type'] = 'application/json'
        else:
            result['content-type'] = 'application/octet-stream'
            disposition = response.headers.get('content-disposition', '')
            result['content-disposition'] = disposition if disposition.startswith('attachment;') else 'attachment'
        return StreamingResponse(response.aiter_raw(), status_code=response.status_code,
                                 headers=result, background=BackgroundTask(release))
    except httpx.HTTPError as exc:
        await release()
        raise HTTPException(502, '目标工作区连接中断。请重连并核对任务状态。') from exc
    except BaseException:
        await release()
        raise
