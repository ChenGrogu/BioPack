"""Opt-in OpenSSH loopback check. Run with python -m evaluation.check_remote_ssh.

Requires AsyncSSH in the disposable test interpreter only. No system daemon,
SSH profile, remote account or Docker daemon is used or changed by this test.
"""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import tempfile

import asyncssh
import httpx

from biopack import __version__, process
from biopack.common import BioPackError, sha256
from biopack.web import remote


LOOP = '127.0.0.1'


async def check(folder):
    body = bytes(range(256)) * 5000
    token = secrets.token_urlsafe(32)
    host_key = asyncssh.generate_private_key('ssh-ed25519')
    client_key = asyncssh.generate_private_key('ssh-ed25519')
    keyfile = folder / 'client'
    with keyfile.open('xb') as stream:
        keyfile.chmod(0o600)
        if os.name == 'nt':
            owner = os.environ['USERDOMAIN'] + '\\' + os.environ['USERNAME']
            process.run(['icacls', str(keyfile), '/inheritance:r', '/grant:r', owner + ':F'],
                        check=True, capture_output=True)
        stream.write(client_key.export_private_key())
    known = folder / 'known_hosts'
    known.touch()
    wheel = folder / f'biopack_rna_atac-{__version__}-py3-none-any.whl'
    wheel.write_bytes(body)
    root = '/tmp/测试 Run 1'
    events = []

    async def echo(reader, writer):
        try:
            request = await reader.readuntil(b'\r\n\r\n')
            assert request.startswith(b'POST /api/test HTTP/1.1')
            assert b'Authorization: Bearer ' + token.encode() + b'\r\n' in request
            count = str(len(body)).encode()
            assert b'Content-Length: ' + count + b'\r\n' in request
            uploaded = await reader.readexactly(len(body))
            assert uploaded == body
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: ' + count + b'\r\n\r\n' + uploaded)
            await writer.drain()
            events.append('binary_roundtrip')
        finally:
            writer.close()

    endpoint = await asyncio.start_server(echo, LOOP, 0)
    port = endpoint.sockets[0].getsockname()[1]

    class Server(asyncssh.SSHServer):
        def public_key_auth_supported(self):
            return True

        def validate_public_key(self, username, key):
            return username == 'fixture' and key == client_key.convert_to_public()

        def connection_requested(self, dest_host, dest_port, orig_host, orig_port):
            return (dest_host, dest_port) == (LOOP, port)

    async def command(proc):
        # Match two exact protocol strings. Never dispatch a shell or execute
        # any received data, even if authentication succeeds.
        if proc.command == remote._BOOT:
            data = await proc.stdin.read()
            if data != remote._payload(root, wheel):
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
    remote._SSH = [*original, '-F', 'none', '-o', 'IdentityAgent=none',
                   '-i', str(keyfile), '-o', 'IdentitiesOnly=yes',
                   '-o', f'UserKnownHostsFile="{known.as_posix()}"', '-o', 'GlobalKnownHostsFile=none']

    def exercise():
        args = ('fixture@127.0.0.1', ssh_port, root, wheel)
        try:
            remote.connect_remote(*args)
        except BioPackError as exc:
            assert exc.code == 'E_REMOTE_SSH' and not known.read_bytes() and not events
            events.append('unknown_host_rejected')
        else:
            raise AssertionError('An unknown host key must fail')
        known.write_bytes(f'[127.0.0.1]:{ssh_port} '.encode() + host_key.export_public_key())
        for _ in range(2):
            target = remote.connect_remote(*args)
            try:
                assert target.alive() and target.root == root and token == target.token
                response = httpx.post(target.url + '/api/test', content=body, trust_env=False, timeout=20,
                                      headers={'Authorization': 'Bearer ' + target.token})
                assert response.status_code == 200 and response.content == body
            finally:
                target.close()
            assert not target.alive()
            with socket.socket() as probe:
                probe.settimeout(1)
                assert probe.connect_ex((LOOP, int(target.url.rsplit(':', 1)[1]))) != 0
            events.append('forward_closed')

    try:
        await asyncio.to_thread(exercise)
    finally:
        remote._SSH = original
        server.close()
        endpoint.close()
        await server.wait_closed()
        await endpoint.wait_closed()
    assert events == ['unknown_host_rejected'] + [
        'bootstrap_frame_verified', 'forward_ready', 'binary_roundtrip', 'forward_closed'] * 2
    return {
        'status': 'passed', 'scope': 'OpenSSH loopback transport',
        'version': __version__, 'transport_sha256': sha256(remote.__file__),
        'test_sha256': sha256(__file__), 'asyncssh': asyncssh.__version__,
        'client': process.run(['ssh', '-V'], capture_output=True, text=True).stderr.strip(),
        'events': events, 'bytes_each_direction_per_http_request': len(body),
        'payload_sha256': hashlib.sha256(body).hexdigest(),
        'limitations': ('Ephemeral keys and random loopback ports. The restricted fixture only verifies '
                        'framing with synthetic wheel bytes and HTTP echo. No remote shell, Linux installation, '
                        'persistent remote task, Docker analysis or real server deployment was tested here.'),
    }


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='biopack-ssh-check-') as temporary:
        print(json.dumps(asyncio.run(check(Path(temporary))), indent=2))
