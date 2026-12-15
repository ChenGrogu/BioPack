"""Provision a workspace through OpenSSH and keep only its tunnel local."""
from dataclasses import dataclass, field
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import tempfile
import threading

from biopack import __version__, process
from biopack.common import BioPackError, require
from biopack.web import _remote_python as runtime
from biopack.web._ssh_askpass import askpass


# The remote shell receives only a fixed command. The installer, settings and
# wheel travel in separate frames on stdin, never in shell syntax or argv.
_BOOT = runtime.BOOT
_BOOT_PORTABLE = runtime.BOOT_PORTABLE
_READY = "printf 'BIOPACK_READY\\n'; exec cat >/dev/null"
_SSH = [
    'ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
    '-o', 'UpdateHostKeys=no', '-o', 'ConnectTimeout=12',
    '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3',
    '-o', 'ForwardAgent=no', '-o', 'ForwardX11=no', '-o', 'PermitLocalCommand=no',
    '-o', 'ControlPath=none', '-o', 'ExitOnForwardFailure=yes', '-o', 'GatewayPorts=no',
]
_ERRORS = {
    'platform': '远程工作区需要 Linux 服务器。',
    'python': '远程解释器无法运行安装程序，请检查 Linux、Python 3.11+ 和 venv。',
    'python_unsupported': '未找到可用的 Python。自动补装支持 x86_64 Linux（glibc）。其他架构请准备 Python 3.11+ 和 venv。',
    'python_storage': '无法写入远程用户的 ~/.biopack-python，请检查可用空间、所有者和目录权限（0700，非软链接）。',
    'python_tools': '自动准备 Python 需要服务器提供 tar、gzip 和 GNU coreutils。也可自行准备 Python 3.11+ 和 venv。',
    'python_runtime': '独立 Python 无法启动，请检查服务器的 glibc 兼容性和家目录执行权限，或准备 Python 3.11+ 和 venv。',
    'python_integrity': '独立 Python 校验失败，已停止安装。请重新解压完整启动包后重试。',
    'git': '远程未找到 Git，请在服务器安装 Git。',
    'sif': '仅 SIF 工作区需要服务器安装 Apptainer 或 SingularityCE。',
    'docker': '远程 Docker Linux 引擎不可用，请检查服务器的 Docker 服务及当前用户权限。',
    'directory': '请使用新的绝对路径或原 BioPack 远程目录。已有目录应仅当前用户可访问（0700），不可含软链接。',
    'busy': '远程工作区正在初始化，或已有不同版本的服务在运行。请稍后重试或选择新目录。',
    'venv': '远程无法创建 Python 环境，请检查 python3-venv、目录权限和可用空间。',
    'install': '远程安装失败，请查看 .biopack-remote/install-*/setup-*.log。软件源不可用时请使用完整离线包。',
    'offline': '离线文件缺失、版本不匹配或校验失败，请重新解压同一版完整安装包。',
    'space': '工作区可用空间不足，请预留至少 2 GB，并检查 Docker 存储目录。',
    'import_core': '核心镜像导入失败。检查 Docker 空间、同名镜像和 .biopack-remote/import-*.log 后重连。',
    'catalog': '安装后目录检查失败，请查看 .biopack-remote/install-*/setup-*.log。',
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


def offline_manifest(wheel):
    expected = os.environ.get('BIOPACK_OFFLINE_SHA256')
    if not expected:
        return None
    try:
        path = wheel.parent / 'offline.json'
        if path.is_symlink() or path.stat().st_size > 4096:
            raise ValueError()
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError()
        info = json.loads(raw)
        if info['version'] != __version__ or info['wheel'] != hashlib.sha256(wheel.read_bytes()).hexdigest():
            raise ValueError()
        return info
    except (OSError, KeyError, ValueError, TypeError):
        raise BioPackError('E_REMOTE_OFFLINE', _ERRORS['offline']) from None


def _payload(root, wheel, offline=None, transfer=None, *, sif_only=False):
    require(wheel.is_file() and re.fullmatch(r'biopack_rna_atac-[a-zA-Z0-9.+]+-py3-none-any\.whl', wheel.name),
            'E_REMOTE_WHEEL', '请使用含本版本 wheel 的 BioPack 安装包。')
    code = Path(__file__).with_name('_remote_setup.py').read_bytes()
    data = wheel.read_bytes()
    config = {'root': root, 'name': wheel.name, 'sha256': hashlib.sha256(data).hexdigest(),
              'version': __version__}
    if sif_only:config['sif_only']=True
    if offline:
        config.update(offline=offline, transfer=transfer, length=len(data))
    options = json.dumps(config).encode('ascii')
    return str(len(code)).encode() + b'\n' + code + options + b'\n' + data


def stage_upload(stream, wheel, info, kind, header):
    # The peer may only request these fixed release assets, never a path.
    name = {'deps': 'linux-wheels.zip', 'core': 'linux-core.tar'}[kind]
    path = wheel.parent / name
    require(not path.is_symlink() and path.is_file(), 'E_REMOTE_OFFLINE', _ERRORS['offline'])
    stream.write(header)
    sha = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            sha.update(block)
            stream.write(block)
    require(sha.hexdigest() == info[kind], 'E_REMOTE_OFFLINE', _ERRORS['offline'])
    stream.seek(0)


def portable_archive(wheel: Path) -> bytes:
    try:
        return runtime.read_archive(wheel.parent)
    except ValueError:
        raise BioPackError('E_REMOTE_PYTHON_INTEGRITY', _ERRORS['python_integrity']) from None
    except (OSError, http.client.HTTPException):
        raise BioPackError('E_REMOTE_PYTHON_DOWNLOAD',
                           '本机无法读取或下载 Linux Python。请使用完整启动包，或将官方 Python 归档放在 wheel 旁。') from None


def _parse(reply, *, allow_bootstrap=False, pending=()):
    if reply.returncode == 127:
        raise BioPackError('E_REMOTE_SHELL', '服务器无法启动初始化命令，请检查 SSH 远程命令权限和 sh。')
    require(reply.returncode == 0, 'E_REMOTE_SSH',
            'SSH 连接失败。请检查主机、端口、登录方式以及 known_hosts 中的主机指纹。')
    try:
        # Ignore MOTD output. Never echo untrusted output or connection secrets.
        item = json.loads(reply.stdout.rsplit(b'BIOPACK_RESULT ', 1)[1])
        if allow_bootstrap and item == {'error': 'need_python'}:
            return None
        for kind in pending:
            if item == {'error': 'need_' + kind}:
                return kind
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
    relay: object = field(default=None, repr=False)

    def alive(self):
        return self._ssh.poll() is None

    def close(self):
        if self.relay:
            self.relay.close()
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


def connect_remote(host: str, port: int, root: str, wheel: Path, password: str | None = None, *, sif_only=False) -> Remote:
    root = validate_remote(host, port, root)
    ssh = _ssh_args(port, password)
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        'SYSTEMROOT', 'PROGRAMDATA', 'USERPROFILE', 'HOME', 'PATH', 'SSH_AUTH_SOCK', 'TEMP', 'TMP', 'LANG'}}
    flags = getattr(process, 'CREATE_NO_WINDOW', 0)
    offline = offline_manifest(wheel)
    boot = runtime.BOOT_OFFLINE if offline else _BOOT
    payload = _payload(root, wheel, offline, sif_only=sif_only)
    pending = {'deps', 'core'} if offline else set()
    def setup(command, data):
        with askpass(env, password) as login:
            result = process.run([*ssh, '-o', 'ClearAllForwardings=yes', '--', host, command],
                                 capture_output=True, timeout=1800, env=login, creationflags=flags,
                                 **({'input': data} if isinstance(data, bytes) else {'stdin': data}))
        if password and result.returncode == 255 and b'Permission denied' in result.stderr:
            raise BioPackError('E_REMOTE_AUTH', 'SSH 密码登录失败，请确认用户名和密码，检查服务器是否允许密码登录。')
        return _parse(result, allow_bootstrap=command == boot, pending=pending)

    try:
        ready = setup(boot, payload)
        if ready is None:
            ready = setup(_BOOT_PORTABLE, portable_archive(wheel) + payload)
        while isinstance(ready, str):
            pending.remove(ready)
            with tempfile.TemporaryFile() as stream:
                stage_upload(stream, wheel, offline, ready, _payload(root, wheel, offline, ready, sif_only=sif_only))
                ready = setup(boot, stream)
            require(ready is not None, 'E_REMOTE_PROTOCOL', '远程 Python 环境在安装时发生变化。')
        remote_port, token = ready
        with askpass(env, password) as tunnel:
            return _forward(ssh, {'env': tunnel, 'creationflags': flags}, host, root, remote_port, token)
    except process.TimeoutExpired:
        raise BioPackError('E_REMOTE_TIMEOUT', '远程初始化超时，请检查网络后重连原目录。') from None
    except OSError:
        raise BioPackError('E_REMOTE_SSH', '无法启动 SSH，请检查本机 OpenSSH 客户端和可用端口。') from None
