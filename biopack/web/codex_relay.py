"""Opt-in, single-owner desktop model relay over the existing SSH HTTP tunnel."""
import asyncio
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import uuid

from fastapi import HTTPException, Request
import httpx

from biopack.common import BioPackError, read_json, require
from biopack.packaging.codex_desktop import validate_model

OFFLINE = '本机 Codex 回传已断开。请重新连接 SSH 并在模型设置中保存 Codex Desktop。未自动重试。'
MAX_BYTES = 16 * 1024 * 1024
LEASE = 15


def request_model(system, payload, schema, config):
    """Workers (including separate processes) talk only to their own controller."""
    timeout = config.get('timeout_seconds', 420)
    try:
        endpoint = read_json(Path(os.environ['BIOPACK_CODEX_RELAY_ROOT']) / 'connection.json')
        require(endpoint['kind'] == 'biopack-desktop-service' and
                re.fullmatch(r'http://127\.0\.0\.1:[0-9]+', endpoint['url']), 'E_CODEX_RELAY', OFFLINE)
        body = dict(system=system, payload=payload, schema=schema, model=config.get('model') or '', timeout=timeout)
        with httpx.Client(trust_env=False, timeout=timeout + 10) as client:
            response = client.post(endpoint['url'] + '/api/relay/request', json=body,
                                   headers={'Authorization': 'Bearer ' + endpoint['token']})
            response.raise_for_status()
            reply = response.json()
        if 'error' in reply:
            raise BioPackError(reply['error'], '本机 Codex 调用失败。请检查登录、模型名称和超时设置。未自动重试。')
        return reply['result'], reply.get('usage')
    except (OSError, ValueError, KeyError, TypeError, httpx.HTTPError) as exc:
        raise BioPackError('E_CODEX_RELAY', OFFLINE) from exc


def install(app):
    """All state below belongs to one workspace event loop. Never requeue a claim."""
    jobs = {}
    owner = None
    last = 0

    def authorize(request):
        # The API middleware checks the bearer value. Disallow cookie-only calls.
        if not request.headers.get('authorization', '').startswith('Bearer ') or request.cookies:
            raise HTTPException(403)
        if int(request.headers.get('content-length', '0')) > MAX_BYTES:
            raise HTTPException(413)

    @app.post('/api/relay/request')
    async def enqueue(request: Request):
        authorize(request)
        body = await request.json()
        session = owner
        if not session or time.monotonic() - last > LEASE or len(jobs) >= 16:
            raise HTTPException(503)
        key = uuid.uuid4().hex
        future = asyncio.get_running_loop().create_future()
        end = time.monotonic() + min(900, int(body['timeout']))
        jobs[key] = [session, body, future, end]
        try:
            while time.monotonic() < end and owner == session and time.monotonic() - last <= LEASE:
                if await request.is_disconnected():
                    break
                if future.done():
                    return future.result()
                await asyncio.sleep(.2)
            raise HTTPException(504)
        finally:
            jobs.pop(key, None)

    @app.post('/api/relay/poll')
    async def poll(request: Request):
        nonlocal owner, last
        authorize(request)
        data = await request.json()
        session = data['session']
        now = time.monotonic()
        if session != owner and owner and now - last <= LEASE:
            raise HTTPException(409)
        if data.get('stop'):
            owner = None
            return {}
        owner, last = session, now
        if 'answer' in data:
            job = jobs.get(data['id'])
            if job and job[0] == owner and job[1] is None and not job[2].done():
                job[2].set_result(data['answer'])
        if not data.get('busy'):
            for key, job in jobs.items():
                if job[0] == owner and job[1] is not None and job[3] - now > 2:
                    value, job[1] = job[1], None
                    value['timeout'] = int(job[3] - now)
                    return {'id': key, 'body': value}
        return {}


def execute(body, model):
    """Only fixed engine options and disposable local paths, never remote commands."""
    from biopack.packaging.model import Model
    validate_model(model)
    require(body['model'] == model and isinstance(body['system'], str) and
            isinstance(body['schema'], dict) and 1 <= body['timeout'] <= 900,
            'E_MODEL_CONFIG', 'Invalid desktop request')
    # Reject references that could ask the local JSON validator to load a resource.
    def check(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in ('$ref', '$dynamicRef', '$recursiveRef'):
                    require(isinstance(child, str) and child.startswith('#'), 'E_MODEL_SCHEMA', 'External reference')
                check(child)
        elif isinstance(value, list):
            for child in value:
                check(child)
    check(body['schema'])
    with tempfile.TemporaryDirectory(prefix='biopack-desktop-') as folder:
        engine = Model(dict(provider='codex_desktop', model=model, timeout_seconds=body['timeout']),
                       folder, system_prompt=body['system'])
        result = engine.ask('response', body['payload'], body['schema'])
        usage = engine.usage['calls'][-1]['usage'] or {}
        return {'result': result, 'usage': {k: v for k, v in usage.items() if type(v) is int and k.endswith('_tokens')}}


class DesktopRelay:
    def __init__(self, service, model):
        self.service = service
        self.model = model
        self.session = uuid.uuid4().hex
        self.stop = threading.Event()
        self.started = threading.Event()
        self.thread = threading.Thread(target=self.run, name='biopack-codex', daemon=True)

    def start(self):
        self.thread.start()
        if not self.started.wait(8):
            self.close()
            raise BioPackError('E_CODEX_RELAY', '无法启用回传。请确认 SSH 在线，其他连接已关闭，等待 15 秒后重新保存。')

    def close(self):
        self.stop.set()
        self.thread.join(timeout=2)

    def run(self):
        answers = []
        work = None

        def compute(body):
            try:
                answers.append(execute(body, self.model))
            except Exception as exc:
                # No logs, local paths, credentials or process output cross the tunnel.
                answers.append({'error': getattr(exc, 'code', 'E_MODEL')})

        try:
            with httpx.Client(trust_env=False, timeout=6, headers={
                    'Authorization': 'Bearer ' + self.service.token, 'Accept-Encoding': 'identity'}) as client:
                while self.service.alive():
                    data = {'session': self.session, 'stop': self.stop.is_set()}
                    if work and not work.is_alive():
                        data.update(id=key, answer=answers.pop())
                        work = None
                    data['busy'] = bool(work) or not self.started.is_set()
                    with client.stream('POST', self.service.url + '/api/relay/poll', json=data) as response:
                        response.raise_for_status()
                        raw = bytearray()
                        for chunk in response.iter_raw():
                            raw.extend(chunk)
                            if len(raw) > MAX_BYTES:
                                return
                        item = json.loads(raw)
                    if data['stop']:
                        return
                    self.started.set()
                    if 'body' in item and not work and not self.stop.is_set():
                        key = item['id']
                        work = threading.Thread(target=compute, args=(item['body'],), daemon=True)
                        work.start()
                    self.stop.wait(1)
        except (httpx.HTTPError, ValueError, KeyError, OSError, TypeError):
            return
        finally:
            self.stop.set()
