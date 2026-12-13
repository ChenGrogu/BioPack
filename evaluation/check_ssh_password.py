"""End-to-end password/key SSH regression for an independently installed wheel.

Run from the repository or extracted sources with an isolated interpreter
containing the matching wheel[web,agent], plus asyncssh. Example:

    python -P evaluation/check_ssh_password.py --wheel /path/to/biopack.whl

The SSH server accepts only fixture data on loopback, with no shell access.
This tests the real client, tunnel and HTTP proxy, not Linux installation.
"""
import argparse
import asyncio
import gc
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import time

import asyncssh
import uvicorn
from fastapi.testclient import TestClient
from starlette.routing import Mount

from biopack import __version__, process
from biopack.common import sha256
from biopack.desktop_service import configure_paths
from biopack.web import remote, targets
from biopack.web.app import create_app


LOOP = '127.0.0.1'


def client_identity(folder, key):
    path = folder / 'client'
    with path.open('xb') as stream:
        path.chmod(0o600)
        if os.name == 'nt':
            owner = os.environ['USERDOMAIN'] + '\\' + os.environ['USERNAME']
            process.run(['icacls', str(path), '/inheritance:r', '/grant:r', owner + ':F'],
                        check=True, capture_output=True)
        stream.write(key.export_private_key())
    return path


async def check(folder, wheel, *, portable=False):
    archive = remote.portable_archive(wheel) if portable else None
    configure_paths(folder / 'isolation')
    os.environ.pop('BIOPACK_CONVERSION_COMPONENT', None)
    os.environ.pop('BIOPACK_MODEL_API_KEY', None)
    local_token, token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    host_key = asyncssh.generate_private_key('ssh-ed25519')
    client_key = asyncssh.generate_private_key('ssh-ed25519')
    keyfile = client_identity(folder, client_key)
    known = folder / 'known_hosts'
    known.touch()
    local, other = folder / 'local', folder / 'other'
    root = '/tmp/SSH fixture'
    marker = secrets.token_hex(24)
    # Distinctive synthetic value tests whitespace preservation and shell metacharacters.
    password = '  ' + marker + ' &%!^$#"\'+() 中文  '
    events, tunnels = [], []
    report = {}

    def check_no_marker(value):
        if marker.encode() in value or marker.encode('utf-16-le') in value:
            raise AssertionError('Temporary password exposed outside SSH authentication')

    def audit(event, args):
        if event == 'subprocess.Popen':
            # Audit only the CLI argument and environment fields, without recording them.
            check_no_marker(repr(args).encode())

    sys.addaudithook(audit)
    gateway = create_app(local, token=local_token, start_worker=False)
    backend = create_app(other, token=token, start_worker=False, enable_targets=False)
    owner = '1' * 32
    for data, content in [(local, b'{"source":"local"}'), (other, b'{"source":"other"}')]:
        prepared = data / 'prepared' / owner
        prepared.mkdir(parents=True)
        (prepared / 'fixture.json').write_bytes(content)

    @backend.get('/api/desktop/status')
    def status():
        return {'kind': 'biopack-desktop-service', 'version': __version__, 'data_dir': root}

    backend.router.routes.sort(key=lambda route: isinstance(route, Mount))

    @backend.middleware('http')
    async def cut_on_request(request, call_next):
        if request.query_params.get('fault') == 'drop':
            assert request.headers['authorization'] == 'Bearer ' + token
            events.append('aborted_authenticated_inflight_get')
            tunnels[-1].abort()
            await asyncio.sleep(.12)
        return await call_next(request)

    sock = socket.socket()
    sock.bind((LOOP, 0))
    port = sock.getsockname()[1]
    webserver = uvicorn.Server(uvicorn.Config(backend, log_level='error', access_log=False))
    task = asyncio.create_task(webserver.serve(sockets=[sock]))
    while not webserver.started:
        if task.done():
            raise RuntimeError('Fixture HTTP service failed')
        await asyncio.sleep(.1)

    class Server(asyncssh.SSHServer):
        def connection_made(self, conn):
            tunnels.append(conn)

        def public_key_auth_supported(self):
            return True

        def password_auth_supported(self):
            return True

        def validate_public_key(self, username, key):
            ok = username == 'fixture' and key == client_key.convert_to_public()
            events.append('public_key' if ok else 'unexpected_key')
            return ok

        def validate_password(self, username, value):
            ok = username == 'fixture' and value == password
            events.append('password_match' if ok else 'password_rejected')
            return ok

        def connection_requested(self, dest_host, dest_port, orig_host, orig_port):
            return (dest_host, dest_port) == (LOOP, port)

    async def command(proc):
        if proc.command in (remote._BOOT, remote._BOOT_PORTABLE):
            data = await proc.stdin.read()
            check_no_marker(data)
            payload = remote._payload(root, wheel)
            if archive and 'python_requested' not in events:
                if proc.command != remote._BOOT or data != payload:
                    proc.exit(1)
                    return
                events.append('python_requested')
                proc.stdout.write(b'BIOPACK_RESULT {"error":"need_python"}\n')
                proc.exit(0)
                return
            if archive and 'python_verified' not in events:
                if proc.command != remote._BOOT_PORTABLE or data != archive + payload:
                    proc.exit(1)
                    return
                events.append('python_verified')
            elif proc.command != remote._BOOT or data != payload:
                proc.exit(1)
                return
            events.append('bootstrap_frame_verified')
            proc.stdout.write(b'BIOPACK_RESULT ' + json.dumps(dict(port=port, token=token)).encode() + b'\n')
            proc.exit(0)
        elif proc.command == remote._READY:
            events.append('forward_ready')
            proc.stdout.write(b'BIOPACK_READY\n')
            await proc.stdin.read()
            proc.exit(0)
        else:
            proc.exit(1)

    server = await asyncssh.create_server(Server, LOOP, 0, server_host_keys=[host_key],
                                         process_factory=command, encoding=None)
    ssh_port = server.get_port()
    original = remote._SSH
    # Restrict identities and host trust to the temporary fixture, on both auth paths.
    remote._SSH = [*original, '-F', 'none', '-o', 'IdentityAgent=none',
                   '-i', str(keyfile), '-o', 'IdentitiesOnly=yes',
                   '-o', f'UserKnownHostsFile="{known.as_posix()}"', '-o', 'GlobalKnownHostsFile=none']

    def exercise():
        choice = dict(mode='ssh', host='fixture@127.0.0.1', port=ssh_port, root=root)
        params = dict(owner='prepared:' + owner, file='fixture.json')
        with TestClient(gateway, headers={'Authorization': 'Bearer ' + local_token}) as client:
            def choices():
                res = client.get('/api/targets')
                assert res.status_code == 200
                check_no_marker(res.content)
                assert b'"password"' not in res.content
                return res.json()

            def select(expected=200, **fields):
                res = client.post('/api/targets', json={**choice, **fields})
                check_no_marker(res.content)
                assert res.status_code == expected, (res.status_code, res.json().get('code'))
                if expected != 200:
                    return res.status_code
                assert res.json()['connected'] and res.json()['mode'] == 'ssh'
                assert 'password' not in res.json()
                persisted = (local / 'studio-targets.json').read_bytes()
                check_no_marker(persisted)
                assert json.loads(persisted)['recent']['ssh'] == choice
                assert choices()['selected'] == res.json()
                return '/api/targets/' + res.json()['id']

            def titles(prefix):
                res = client.get(prefix + '/projects')
                assert res.status_code == 200
                return [e['title'] for e in res.json()]

            assert client.post('/api/projects', json={'title': 'local'}).status_code == 201
            initial = choices()
            report['invalid_password'] = select(422, password=password + '\n')
            report['malformed_password'] = select(422, password=[password])
            report['password_on_local'] = select(422, mode='local', root=str(local), password=password)
            assert not tunnels
            report['unknown_host'] = select(422, password=password)
            assert tunnels and not events and not known.read_bytes()
            report['unknown_host_auth_attempts'] = 0
            known.write_bytes(f'[{LOOP}]:{ssh_port} '.encode() + host_key.export_public_key())
            report['wrong_password'] = select(422, password=password + 'wrong')
            assert events == ['password_rejected'] and choices() == initial, events

            path = select(password=password)
            assert events.count('password_match') == 2 + int(portable) and 'public_key' not in events
            assert titles(path) == []
            assert client.post(path + '/projects', json={'title': 'remote-1'}).status_code == 201
            assert titles(path) == ['remote-1'] and titles('/api') == ['local']
            ticket = client.post(path + '/download-ticket', params=params)
            assert ticket.status_code == 200
            url = ticket.json()['url']
            assert url.startswith(path + '/download?')
            assert client.get(url).content == b'{"source":"other"}'
            assert client.get('/api/download', params=params).content == b'{"source":"local"}'
            report['password'] = {'select': 200, 'read': 200, 'create': 201, 'download': 200,
                                  'edge_spaces_symbols_unicode_preserved': True}

            res = client.get(path + '/projects?fault=drop')
            assert res.status_code == 502, res.status_code
            report['inflight_get'] = res.status_code
            end = time.monotonic() + 10
            while time.monotonic() < end and choices()['selected']['connected']:
                time.sleep(.1)
            state = choices()['selected']
            assert not state['connected'] and state['mode'] == 'ssh'
            report['retained_disconnected_selection'] = True
            report['after_drop'] = {
                'read': client.get(path + '/projects').status_code,
                'create': client.post(path + '/projects', json={'title': 'must-not-be-created'}).status_code,
                'upload': client.post(path + '/uploads', files={'file': ('sample.csv', b'a,b')}).status_code,
                'download_ticket': client.post(path + '/download-ticket', params=params).status_code,
                'prior_ticket_download': client.get(url).status_code,
            }
            assert set(report['after_drop'].values()) == {503}
            assert titles('/api') == ['local'] and not (local / 'uploads').exists()
            assert not (other / 'uploads').exists()
            assert select(password=password) == path
            assert events.count('password_match') == 4 + int(portable) and 'public_key' not in events
            assert titles(path) == ['remote-1']
            assert client.get(url).content == b'{"source":"other"}'
            assert client.post(path + '/projects', json={'title': 'remote-2'}).status_code == 201
            assert set(titles(path)) == {'remote-1', 'remote-2'} and titles('/api') == ['local']
            report['reconnected'] = {'same_target_id': True, 'read': 200, 'create': 201,
                                     'prior_ticket_download': 200, 'unexpected_writes': 0}
            # A failed retry must not silently reuse or invalidate an active tunnel.
            report['wrong_password_while_connected'] = select(422, password=password + 'wrong')
            assert events[-1] == 'password_rejected'
            assert choices()['selected']['connected'] and client.get(url).content == b'{"source":"other"}'
            for fields in ({'password': ''}, {}):
                assert client.delete(path).status_code == 200
                assert not choices()['selected']['connected']
                prior = events.count('public_key')
                assert select(**fields) == path
                assert events.count('public_key') > prior and events.count('password_match') == 4 + int(portable)
                assert client.get(url).content == b'{"source":"other"}'
            report['key_login'] = {'empty_password': 200, 'omitted_password': 200, 'same_target_id': True}

    try:
        await asyncio.to_thread(exercise)
    finally:
        remote._SSH = original
        server.close()
        webserver.should_exit = True
        await server.wait_closed()
        await task
        sock.close()
    assert events.count('forward_ready') == events.count('bootstrap_frame_verified') == 4
    assert events.count('python_verified') == events.count('python_requested') == int(portable)
    assert events.count('password_rejected') == 2
    for path in folder.rglob('*'):
        if path.is_file():
            check_no_marker(path.read_bytes())
    report['password_marker_absent'] = ['responses', 'workspace_files', 'bootstrap_frames',
                                        'controller_subprocess_argv_and_environment']
    ssh = process.run(['ssh', '-V'], capture_output=True, text=True)
    return {
        'status': 'passed', 'version': __version__, 'wheel_sha256': sha256(wheel),
        'transport_sha256': sha256(remote.__file__), 'proxy_sha256': sha256(targets.__file__),
        'test_sha256': sha256(__file__), 'asyncssh': asyncssh.__version__,
        'client': (ssh.stderr or ssh.stdout).strip(), 'events': events, 'results': report,
        'scope': ('Installed gateway with TestClient and two isolated stores. Real OpenSSH client, '
                  'loopback forwarding, server-side abort, ephemeral host keys and synthetic credentials. '
                  'Restricted fixture verifies bootstrap frames and supplies remote identity. '
                  'No remote shell execution, Linux deployment, Docker execution or long-task survival claim.')
    }


def main():
    if not __debug__:
        raise RuntimeError('Run with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wheel', type=Path, required=True)
    parser.add_argument('--portable', action='store_true', help='Request and verify one complete CPython upload')
    parser.add_argument('--output', type=Path, default=Path('results/web-r10.2-cua/ssh-password.json'))
    args = parser.parse_args()
    os.environ['BIOPACK_DEPLOY_WHEEL'] = str(args.wheel.resolve())
    assert 'site-packages' in Path(remote.__file__).parts
    assert targets.deploy_wheel() == args.wheel.resolve()
    if args.output.exists():
        raise FileExistsError('Choose a new report path')
    with tempfile.TemporaryDirectory(prefix='biopack-ssh-password-') as folder:
        report = asyncio.run(check(Path(folder), args.wheel.resolve(), portable=args.portable))
        gc.collect()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open('x', encoding='utf8') as output:
        json.dump(report, output, indent=2)
        output.write('\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
