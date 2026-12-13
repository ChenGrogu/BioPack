"""Stream one pinned public Docker Hub image to a single-platform OCI archive."""
from contextlib import ExitStack, contextmanager
import hashlib
import io
import ipaddress
import json
from pathlib import Path
import re
import socket
import tarfile
import time
from typing import Callable

import httpx

from .registry import ACCEPT


_HUB = 'registry-1.docker.io'
_DIGEST = re.compile(r'sha256:[a-f0-9]{64}')
_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
_CHUNK = 512 * 1024
_INVALID = '请输入公网 HTTPS 镜像仓库域名，可带端口和命名空间，请勿包含账号、密码或参数。'
_MANIFEST_ERROR = '镜像清单无效，或未包含唯一的 Linux/amd64 镜像。'


class PullError(Exception):
    """Only these messages may be shown to the user."""


def _check_host(host):
    labels = host.split('.')
    if (len(host) > 253 or len(labels) < 2 or not labels[-1].isalpha()
            or any(not _LABEL.fullmatch(label) for label in labels)
            or labels[-1] in ('localhost', 'local', 'internal', 'lan', 'home', 'arpa')):
        raise PullError(_INVALID)


def normalize_prefix(value: str) -> str:
    """Return host[:port][/namespace]. Resolve DNS only at download time."""
    if not isinstance(value, str) or len(value) > 384:
        raise PullError(_INVALID)
    value = value.strip(' ')
    if not value:
        return ''
    value = re.sub('^https://', '', value, flags=re.I).removesuffix('/')
    authority, *namespace = value.split('/')
    host, separator, port = authority.lower().partition(':')
    _check_host(host)
    if separator and (not re.fullmatch(r'[1-9][0-9]{0,4}', port) or int(port) > 65535):
        raise PullError(_INVALID)
    if any(not re.fullmatch(r'[a-z0-9]+(?:[._-][a-z0-9]+)*', part) for part in namespace):
        raise PullError(_INVALID)
    if host in ('docker.io', 'index.docker.io', _HUB) and port in ('', '443') and not namespace:
        return ''
    return '/'.join([host + (':' + port if port and port != '443' else ''), *namespace])


def _addresses(host, port):
    """Resolve once, check every result and use only the checked numeric addresses."""
    rows = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = list(dict.fromkeys(ipaddress.ip_address(row[4][0]) for row in rows))
    for ip in addresses:
        if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback
                or ip.is_link_local or ip.is_unspecified
                or (ip.version == 6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo))):
            raise PullError('下载来源必须解析到公网地址。')
    if not addresses:
        raise PullError('无法解析下载来源。')
    return addresses


class _Network(ExitStack):
    """No cookie jar, environment proxy, netrc or automatic redirect handling."""

    def __init__(self):
        super().__init__()
        self.transports = {}

    def _open(self, url, headers):
        if url.scheme != 'https' or url.userinfo or url.fragment:
            raise PullError(_INVALID)
        _check_host(url.host)
        # Isolate TLS connections by the original authority even if two names
        # share an IP. The Host header, SNI and certificate still use that name.
        if url.netloc not in self.transports:
            self.transports[url.netloc] = self.enter_context(httpx.HTTPTransport(trust_env=False))
        transport = self.transports[url.netloc]
        addresses = _addresses(url.host, url.port or 443)
        for ip in addresses[:3]:
            request = httpx.Request(
                'GET', url.copy_with(host=str(ip)),
                headers={'Host': url.netloc.decode('ascii'), 'Accept-Encoding': 'identity',
                         'User-Agent': 'BioPack/OCI', **headers},
                extensions={'sni_hostname': url.host, 'timeout': httpx.Timeout(60, connect=10).as_dict()})
            try:
                return transport.handle_request(request)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                continue
        raise PullError('无法连接 HTTPS 镜像源，请检查网络或更换下载前缀。')

    @contextmanager
    def get(self, url, headers=None, *, redirects=True):
        origin = httpx.URL(url)
        current = origin
        for _ in range(5):
            response = self._open(current, headers or {})
            try:
                if not response.is_redirect:
                    yield response
                    return
                if not redirects or not response.has_redirect_location:
                    break
                current = current.join(response.headers['location'])
                # Some registries offload blobs to signed CDN URLs. Never
                # forward the anonymous Hub token, even on the same domain.
                headers = {}
                if current.netloc != origin.netloc and (
                    current.port is not None or not current.host.endswith((
                        '.docker.com', '.docker.io', '.r2.cloudflarestorage.com',
                        '.cloudfront.net', '.amazonaws.com', '.aliyuncs.com', '.myqcloud.com'))
                ):
                    break
            finally:
                response.close()
        raise PullError('镜像源重定向不可用，请更换下载前缀。')


def _success(response):
    if response.status_code == 429:
        raise PullError('镜像源请求过多，请稍后重试或更换下载前缀。')
    if response.status_code != 200:
        raise PullError(f'镜像源返回 HTTP {response.status_code}，请检查前缀或更换下载来源。')


def _small(response, limit):
    _success(response)
    result = bytearray()
    for chunk in response.iter_raw():
        if len(result) + len(chunk) > limit:
            raise PullError('镜像源返回的元数据过大。')
        result.extend(chunk)
    return bytes(result)


def _json(raw):
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise PullError(_MANIFEST_ERROR) from None
    if not isinstance(data, dict):
        raise PullError(_MANIFEST_ERROR)
    return data


class _Registry:
    def __init__(self, network, prefix, repository):
        self.net = network
        self.repository = repository
        self.hub = not prefix
        host, _, namespace = (prefix or _HUB).partition('/')
        path = (namespace + '/' if namespace else '') + repository
        self.base = f'https://{host}/v2/{path}/'
        self.expires = 0

    def _authenticate(self):
        url = httpx.URL('https://auth.docker.io/token', params={
            'service': 'registry.docker.io', 'scope': f'repository:{self.repository}:pull'})
        with self.net.get(url, redirects=False) as response:
            data = _json(_small(response, 65536))
        token = data.get('token')
        if not isinstance(token, str) or not re.fullmatch(r'[a-zA-Z0-9._~+/=-]+', token):
            raise PullError('Docker Hub 匿名授权失败。')
        self.bearer = 'Bearer ' + token
        self.expires = time.monotonic() + 240

    @contextmanager
    def get(self, path):
        headers = {'Accept': ACCEPT} if path.startswith('manifests/') else {}
        for attempt in range(2):
            if self.hub:
                if time.monotonic() >= self.expires:
                    self._authenticate()
                headers['Authorization'] = self.bearer
            with self.net.get(self.base + path, headers) as response:
                if self.hub and not attempt and response.status_code == 401:
                    self.expires = 0
                    continue
                yield response
                return

    def manifest(self, digest, fallback_tag=None):
        with self.get('manifests/' + digest) as response:
            if fallback_tag and response.status_code in (400, 404, 405):
                raw = None
            else:
                raw = _small(response, 4 * 1024 * 1024)
        if raw is None:
            with self.get('manifests/' + fallback_tag) as response:
                raw = _small(response, 4 * 1024 * 1024)
        if hashlib.sha256(raw).hexdigest() != digest[7:]:
            raise PullError('镜像清单 SHA256 与发布记录不符，请更换下载来源。')
        return raw, _json(raw)


def _descriptor(item):
    if (not isinstance(item, dict) or not isinstance(item.get('digest'), str)
            or not _DIGEST.fullmatch(item['digest']) or type(item.get('size')) is not int
            or item['size'] < 0):
        raise PullError(_MANIFEST_ERROR)
    return item['digest']


def _select(registry, image):
    digest = image['digest']
    raw, data = registry.manifest(digest, image['tag'])
    if 'manifests' in data:
        # The published indexes also contain a provenance attestation. Only
        # the verified runnable Linux/amd64 child belongs in this export.
        if not isinstance(data['manifests'], list):
            raise PullError(_MANIFEST_ERROR)
        matches = [m for m in data['manifests'] if isinstance(m, dict)
                   and isinstance(m.get('platform'), dict)
                   and m['platform'].get('os') == 'linux' and m['platform'].get('architecture') == 'amd64']
        if len(matches) != 1 or data.get('schemaVersion') != 2:
            raise PullError(_MANIFEST_ERROR)
        digest = _descriptor(matches[0])
        raw, data = registry.manifest(digest)
        if len(raw) != matches[0]['size']:
            raise PullError(_MANIFEST_ERROR)
    if (data.get('schemaVersion') != 2 or not isinstance(data.get('layers'), list)
            or data.get('mediaType') not in ('application/vnd.oci.image.manifest.v1+json',
                                            'application/vnd.docker.distribution.manifest.v2+json')):
        raise PullError(_MANIFEST_ERROR)
    blobs = {}
    for item in [data.get('config'), *data['layers']]:
        key = _descriptor(item)
        if key == digest or blobs.setdefault(key, item['size']) != item['size']:
            raise PullError(_MANIFEST_ERROR)
    return digest, raw, data, blobs


def _path(digest):
    return 'blobs/sha256/' + digest[7:]


def _metadata(archive, image, digest, raw, manifest):
    tag = image['repository'] + ':' + image['tag']
    descriptor = {'mediaType': manifest['mediaType'], 'digest': digest, 'size': len(raw),
                  'platform': {'architecture': 'amd64', 'os': 'linux'},
                  'annotations': {'io.containerd.image.name': 'docker.io/' + tag,
                                  'org.opencontainers.image.ref.name': image['tag']}}
    index = {'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.index.v1+json',
             'manifests': [descriptor]}
    # Older Docker importers read manifest.json instead of the OCI index.
    legacy = [{'Config': _path(manifest['config']['digest']), 'RepoTags': [tag],
               'Layers': [_path(item['digest']) for item in manifest['layers']]}]
    for name, value in [('oci-layout', {'imageLayoutVersion': '1.0.0'}), ('index.json', index),
                        ('manifest.json', legacy), (_path(digest), raw)]:
        content = value if isinstance(value, bytes) else json.dumps(value).encode()
        entry = tarfile.TarInfo(name)
        entry.size = len(content)
        archive.addfile(entry, io.BytesIO(content))


class _Writer:
    def __init__(self, stream):
        self.stream = stream
        self.hash = hashlib.sha256()

    def write(self, data):
        self.hash.update(data)
        return self.stream.write(data)

    def tell(self):
        return self.stream.tell()


class _Blob:
    """Use matching HTTP and tar chunk sizes so an image needs no staging copy."""
    def __init__(self, response, progress, received, total):
        self.chunks = response.iter_raw(chunk_size=_CHUNK)
        self.hash = hashlib.sha256()
        self.received, self.total, self.progress = received, total, progress

    def read(self, size):
        chunk = next(self.chunks, b'')
        if len(chunk) != size:
            raise PullError('镜像层大小不符或下载中断，请更换下载来源。')
        self.hash.update(chunk)
        self.received += size
        self.progress(self.received, self.total)
        return chunk


def download(image: dict, prefix: str, destination: Path, progress: Callable[[int, int], None]) -> dict:
    """The caller owns a private staging directory and publishes only on success."""
    prefix = normalize_prefix(prefix)
    if (not isinstance(image, dict)
            or any(not isinstance(image.get(key), str) for key in ('repository', 'tag', 'digest'))
            or not re.fullmatch(r'chengrogu/biopack-[a-z0-9][a-z0-9._-]*', image['repository'])
            or not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}', image['tag'])
            or not _DIGEST.fullmatch(image['digest'])):
        raise PullError('无效的镜像发布记录。')
    try:
        with _Network() as network:
            registry = _Registry(network, prefix, image['repository'])
            digest, raw, manifest, blobs = _select(registry, image)
            received, total = 0, sum(blobs.values())
            progress(received, total)
            with Path(destination).open('xb') as output:
                writer = _Writer(output)
                with tarfile.open(fileobj=writer, mode='w', copybufsize=_CHUNK) as archive:
                    _metadata(archive, image, digest, raw, manifest)
                    for key, size in blobs.items():
                        with registry.get('blobs/' + key) as response:
                            _success(response)
                            blob = _Blob(response, progress, received, total)
                            entry = tarfile.TarInfo(_path(key))
                            entry.size = size
                            archive.addfile(entry, blob)
                            if next(blob.chunks, None) is not None or blob.hash.hexdigest() != key[7:]:
                                raise PullError('镜像配置或镜像层 SHA256 校验失败，请更换下载来源。')
                            received = blob.received
                return {'sha256': writer.hash.hexdigest(), 'bytes': writer.tell(),
                        'config_digest': manifest['config']['digest'], 'manifest_digest': digest}
    except (httpx.HTTPError, httpx.InvalidURL, socket.gaierror, UnicodeError):
        raise PullError('下载连接中断，请检查网络或更换下载前缀。') from None
    except InterruptedError:
        # The caller uses this OSError subtype to cancel the active transfer.
        raise
    except OSError:
        raise PullError('无法保存镜像，请检查目录写入权限和剩余空间。') from None
