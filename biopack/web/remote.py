"""Provision a workspace through OpenSSH and keep only its tunnel local."""
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import threading

from biopack import __version__, process
from biopack.common import BioPackError, require
from biopack.web._ssh_askpass import askpass


# The remote shell receives only a fixed command. The installer, settings and
# wheel travel in separate frames on stdin, never in shell syntax or argv.
_BOOT = """for p in python3.11 python3.12 python3.13 python3; do
if command -v "$p" >/dev/null; then
exec "$p" -I -u -c 'import sys; exec(compile(sys.stdin.buffer.read(int(sys.stdin.buffer.readline())), "biopack-setup", "exec"))'
fi; done; exit 127"""
_READY = "printf 'BIOPACK_READY\\n'; exec cat >/dev/null"
_SSH = [
    'ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
    '-o', 'UpdateHostKeys=no', '-o', 'ConnectTimeout=12',
    '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3',
    '-o', 'ForwardAgent=no', '-o', 'ForwardX11=no', '-o', 'PermitLocalCommand=no',
    '-o', 'ControlPath=none', '-o', 'ExitOnForwardFailure=yes', '-o', 'GatewayPorts=no',
]
_ERRORS = {
    'python': '远程需要 Linux 和 Python 3.11 或更高版本。',
    'git': '远程未找到 Git，请在服务器安装 Git。',
    'docker': '远程 Docker Linux 引擎不可用，请检查服务器的 Docker 服务及当前用户权限。',
    'directory': '请使用新的绝对路径或原 BioPack 远程目录。已有目录应仅当前用户可访问（0700），不可含软链接。',
    'busy': '远程工作区正在初始化，或已有不同版本的服务在运行。请稍后重试或选择新目录。',
    'venv': '远程无法创建 Python 环境，请检查 python3-venv、目录权限和可用空间。',
    'install': '远程安装依赖失败，请检查软件源、网络和可用空间。',
    'service': '远程工作台未能启动，请检查工作区下 .biopack-remote 中的服务日志。',
}


def validate_remote(host, port, root):
    require(isinstance(host, str) and len(host) <= 320 and re.fullmatch(
        r'(?:[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}@)?[A-Za-z0-9][A-Za-z0-9_.-]{0,252}', host),
        'E_REMOTE_HOST', '请填写 SSH 主机名、别名或 user@host，端口单独填写。')
    require(type(port) is int and 1 <= port <= 65535, 'E_REMOTE_PORT', 'SSH 端口应为 1 至 65535。')
    require(isinstance(root, str) and len(root) <= 1024 and root.isprintable()
            and re.fullmatch(r'/[\w./ -]+', root) and '..' not in root.split('/')
            and len(PurePosixPath(root).parts) > 1 and not root.startswith('//'),
            'E_REMOTE_PATH', '请填写 Linux 绝对目录，使用字母、数字、空格、点、短横线或下划线。')
    return str(PurePosixPath(root))


def _payload(root, wheel):
    require(wheel.is_file() and re.fullmatch(r'biopack_rna_atac-[a-zA-Z0-9.+]+-py3-none-any\.whl', wheel.name),
            'E_REMOTE_WHEEL', '请使用含本版本 wheel 的 BioPack 安装包。')
    code = Path(__file__).with_name('_remote_setup.py').read_bytes()
    data = wheel.read_bytes()
    options = json.dumps({'root': root, 'name': wheel.name, 'sha256': hashlib.sha256(data).hexdigest(),
                          'version': __version__}).encode('ascii')
    return str(len(code)).encode() + b'\n' + code + options + b'\n' + data


def _parse(reply):
    if reply.returncode == 127:
        raise BioPackError('E_REMOTE_PYTHON', _ERRORS['python'])
    require(reply.returncode == 0, 'E_REMOTE_SSH',
            'SSH 连接失败。请检查主机、端口、登录方式以及 known_hosts 中的主机指纹。')
    try:
        # Ignore MOTD output. Never echo untrusted output or connection secrets.
        item = json.loads(reply.stdout.rsplit(b'BIOPACK_RESULT ', 1)[1])
        if isinstance(item, dict) and item.get('error') in _ERRORS:
            key = item['error']
            raise BioPackError('E_REMOTE_' + key.upper(), _ERRORS[key])
        port, token = item['port'], item['token']
        if type(port) is int and 1 <= port <= 65535 and re.fullmatch('[A-Za-z0-9_-]{32,128}', token):
            return port, token
    except (IndexError, KeyError, ValueError, TypeError):
        pass
    raise BioPackError('E_REMOTE_PROTOCOL', '远程工作台未返回有效的连接信息。')


@dataclass
class Remote:
    url: str
    root: str
    token: str = field(repr=False)
    _ssh: process.Popen = field(repr=False)

    def alive(self):
        return self._ssh.poll() is None

    def close(self):
        # Only close this client. The remote queue and workers remain independent.
        if self.alive():
            self._ssh.terminate()
            try:
                self._ssh.wait(timeout=5)
            except process.TimeoutExpired:
                self._ssh.kill()
                self._ssh.wait()
        self._ssh.stdin.close()
        self._ssh.stdout.close()


def _forward(ssh, opts, host, root, port, token):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        local = sock.getsockname()[1]
    bind = f'127.0.0.1:{local}:127.0.0.1:{port}'
    child = process.Popen([*ssh, '-L', bind, '--', host, _READY], stdin=process.PIPE,
                          stdout=process.PIPE, stderr=process.DEVNULL, **opts)
    tunnel = Remote(f'http://127.0.0.1:{local}', root, token, child)
    ready = threading.Event()

    def read_marker():
        for line in child.stdout:
            if line.strip() == b'BIOPACK_READY':
                ready.set()
                break

    # With ExitOnForwardFailure the server runs the marker only after ssh
    # actually owns the local port. Never probe an unconfirmed port with a token.
    reader = threading.Thread(target=read_marker, daemon=True)
    reader.start()
    reader.join(25)
    if not ready.is_set() or not tunnel.alive():
        tunnel.close()
        raise BioPackError('E_REMOTE_TUNNEL', 'SSH 隧道未就绪，请检查 SSH 端口转发权限。')
    return tunnel


def _ssh_args(port, password):
    if not password:
        return [*_SSH, '-p', str(port)]
    try:
        valid = (isinstance(password, str) and not re.search(r'[\x00\r\n]', password)
                 and len(password.encode('utf-8')) <= 1023)
    except UnicodeEncodeError:
        valid = False
    require(valid, 'E_REMOTE_PASSWORD', 'SSH 密码不可包含换行、空字符或超过 1023 个 UTF-8 字节。')
    # Prevent forwarding a login password to a jump host, key-passphrase
    # prompt, or keyboard-interactive challenge. Do not try a second method.
    ssh = ['BatchMode=no' if arg == 'BatchMode=yes' else arg for arg in _SSH]
    return [*ssh, '-o', 'ProxyCommand=none', '-o', 'PubkeyAuthentication=no',
            '-o', 'KbdInteractiveAuthentication=no', '-o', 'PreferredAuthentications=password',
            '-o', 'PasswordAuthentication=yes', '-o', 'NumberOfPasswordPrompts=1', '-p', str(port)]


def connect_remote(host: str, port: int, root: str, wheel: Path, password: str | None = None) -> Remote:
    root = validate_remote(host, port, root)
    ssh = _ssh_args(port, password)
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        'SYSTEMROOT', 'PROGRAMDATA', 'USERPROFILE', 'HOME', 'PATH', 'SSH_AUTH_SOCK', 'TEMP', 'TMP', 'LANG'}}
    flags = getattr(process, 'CREATE_NO_WINDOW', 0)
    payload = _payload(root, wheel)
    try:
        with askpass(env, password) as first:
            result = process.run([*ssh, '-o', 'ClearAllForwardings=yes', '--', host, _BOOT],
                                 input=payload, capture_output=True, timeout=1200, env=first, creationflags=flags)
        if password and result.returncode == 255 and b'Permission denied' in result.stderr:
            raise BioPackError('E_REMOTE_AUTH', 'SSH 密码登录失败，请确认用户名和密码，检查服务器是否允许密码登录。')
        remote_port, token = _parse(result)
        with askpass(env, password) as second:
            return _forward(ssh, {'env': second, 'creationflags': flags}, host, root, remote_port, token)
    except process.TimeoutExpired:
        raise BioPackError('E_REMOTE_TIMEOUT', '远程初始化超时，请检查网络后重连原目录。') from None
    except OSError:
        raise BioPackError('E_REMOTE_SSH', '无法启动 SSH，请检查本机 OpenSSH 客户端和可用端口。') from None
