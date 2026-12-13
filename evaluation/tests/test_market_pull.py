"""Synthetic transport tests, no Docker daemon, network or operator credentials."""
import hashlib
import json
import socket
import tarfile

import httpx
import pytest

from biopack.market import pull
from biopack.market.oci import Store


@pytest.mark.parametrize('value,expected', [
    ('', ''), ('https://docker.io/', ''), ('registry-1.docker.io', ''),
    ('  HTTPS://MIRROR.Example:443/  ', 'mirror.example'),
    ('mirror.example:8443/acme/docker.io', 'mirror.example:8443/acme/docker.io'),
])
def test_prefix(value, expected):
    assert pull.normalize_prefix(value) == expected


@pytest.mark.parametrize('value', [
    'http://hub.example', 'httpS://user:pwd@hub.example', '127.0.0.1', '0x7f.0.0.1',
    'localhost', 'registry.localhost', 'server.local', '[::1]:8080', 'x.example:65536',
    'x.example:0', 'x.example/../v2', 'x.example/foo//bar', 'x.example/file?token=x',
    'x.example/file#fragment', r'x.example\foo', 'x.example/%2e%2e', 'x.example\n',
])
def test_reject_prefix(value):
    with pytest.raises(pull.PullError) as exc:
        pull.normalize_prefix(value)
    assert value not in str(exc.value)


def response(data=b'', status=200, **headers):
    return httpx.Response(status, stream=httpx.ByteStream(data), headers=headers)


def test_https_pin_and_redirect(monkeypatch):
    calls = []

    def resolve(host, port, type):
        assert type == socket.SOCK_STREAM
        return [(None, None, None, '', ('8.8.4.4', port))]

    def handle(self, request):
        assert request.url.host == '8.8.4.4'
        assert request.headers['host'] == request.extensions['sni_hostname']
        assert 'cookie' not in request.headers
        calls.append(request)
        if len(calls) == 1:
            return response(status=307, location='https://cdn.docker.com/blobs/x?signature=test',
                            **{'set-cookie': 'key=value'})
        return response(b'data')

    monkeypatch.setattr(socket, 'getaddrinfo', resolve)
    monkeypatch.setattr(httpx.HTTPTransport, 'handle_request', handle)
    with pull._Network() as network:
        with network.get('https://registry-1.docker.io/v2/a', {'Authorization': 'Bearer temporary'}) as r:
            assert r.read() == b'data'
    assert len(calls) == 2
    assert 'Authorization' in calls[0].headers and 'Authorization' not in calls[1].headers


@pytest.mark.parametrize('address', ['127.0.0.1', '10.1.1.1', '169.254.169.254', '::1', 'fc00::1'])
def test_block_unsafe_dns_even_with_public_answer(monkeypatch, address):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **kw: [
        (None, None, None, '', (ip, 443)) for ip in ('8.8.4.4', address)])
    monkeypatch.setattr(httpx.HTTPTransport, 'handle_request', lambda *a: pytest.fail('should not connect'))
    with pull._Network() as network, pytest.raises(pull.PullError, match='公网'):
        with network.get('https://mirror.example/x'):
            pytest.fail('unsafe DNS result')


@pytest.mark.parametrize('url', [
    'http://mirror.example/signed', 'https://third.example/private',
    'https://127.0.0.1/x', 'https://user:secret@cdn.docker.com/x',
])
def test_block_redirects(monkeypatch, url):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **kw: [(None, None, None, '', ('8.8.4.4', 443))])
    calls = []

    def handle(self, request):
        calls.append(request)
        return response(status=302, location=url)

    monkeypatch.setattr(httpx.HTTPTransport, 'handle_request', handle)
    with pull._Network() as network, pytest.raises(pull.PullError) as exc:
        with network.get('https://mirror.example/v2/x'):
            pytest.fail('unsafe redirect')
    assert len(calls) == 1 and 'secret' not in str(exc.value)


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def descriptor(data, **fields):
    return {'digest': digest(data), 'size': len(data), **fields}


def fixture_image(monkeypatch, *, bad_platform=False, conflict=False, fallback=False, direct=False):
    config = b'{"os":"linux","architecture":"amd64"}'
    layer = b'x' * (pull._CHUNK + 725)
    layer_item = descriptor(layer, mediaType='application/vnd.oci.image.layer.v1.tar')
    child = json.dumps({'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.manifest.v1+json',
                        'config': descriptor(config, mediaType='application/vnd.oci.image.config.v1+json'),
                        'layers': [layer_item, {**layer_item, 'size': len(layer) + int(conflict)}]}).encode()
    root = json.dumps({'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.index.v1+json',
                       'manifests': [descriptor(b'attestation', platform={'os': 'unknown'}),
                                     descriptor(child, platform={'os': 'linux',
                                                                 'architecture': 'arm64' if bad_platform else 'amd64'})]}).encode()
    image = {'repository': 'chengrogu/biopack-fixture', 'tag': '1-cpu', 'digest': digest(root)}
    objects = {'index': root, 'child': child, 'config': config, 'layer': layer}
    manifests = {digest(root): 'index', image['tag']: 'index', digest(child): 'child'}
    blobs = {digest(config): 'config', digest(layer): 'layer'}
    seen = []

    def get(self, url, headers):
        if url.host == 'auth.docker.io':
            assert direct and 'Authorization' not in headers
            assert url.params['scope'] == 'repository:chengrogu/biopack-fixture:pull'
            return response(b'{"token":"temporary"}')
        if direct:
            assert url.host == 'registry-1.docker.io' and headers['Authorization'] == 'Bearer temporary'
            assert url.path.startswith('/v2/chengrogu/biopack-fixture/')
        else:
            assert url.host == 'mirror.example' and 'Authorization' not in headers
            assert url.path.startswith('/v2/team/chengrogu/biopack-fixture/')
        kind, key = url.path.split('/')[-2:]
        seen.append(key)
        if fallback and key == digest(root):
            return response(status=404)
        return response(objects[(manifests if kind == 'manifests' else blobs)[key]])

    monkeypatch.setattr(pull._Network, '_open', get)
    return image, objects, seen


@pytest.mark.parametrize('direct,fallback', [(False, True), (True, False)])
def test_single_platform_archive(monkeypatch, tmp_path, direct, fallback):
    image, objects, seen = fixture_image(monkeypatch, direct=direct, fallback=fallback)
    path = tmp_path / 'image.oci.tar'
    events = []
    receipt = pull.download(image, '' if direct else 'mirror.example/team', path,
                            lambda n, total: events.append((n, total)))
    total = len(objects['config']) + len(objects['layer'])
    assert events == sorted(events) and events[0] == (0, total) and events[-1] == (total, total)
    assert seen[0] == image['digest'] and (image['tag'] in seen) == fallback
    assert seen.count(digest(objects['layer'])) == 1
    assert receipt['bytes'] == path.stat().st_size
    assert receipt['sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert receipt['manifest_digest'] == digest(objects['child'])
    assert receipt['config_digest'] == digest(objects['config'])
    with tarfile.open(path) as archive:
        index = json.load(archive.extractfile('index.json'))
        entry, = index['manifests']
        tag = image['repository'] + ':' + image['tag']
        assert entry['annotations']['io.containerd.image.name'] == 'docker.io/' + tag
        legacy, = json.load(archive.extractfile('manifest.json'))
        assert legacy['RepoTags'] == [tag]
        assert legacy['Layers'] == ['blobs/sha256/' + digest(objects['layer'])[7:]] * 2
        assert len(set(archive.getnames())) == len(archive.getnames())
    imported = Store(tmp_path / 'store').import_archive(path, 'test')
    assert imported['descriptor']['digest'] == receipt['manifest_digest']


@pytest.mark.parametrize('part', ['index', 'child', 'config', 'layer', 'bad_platform', 'conflict', 'short', 'extra'])
def test_reject_corruption(monkeypatch, tmp_path, part):
    image, objects, seen = fixture_image(monkeypatch, bad_platform=part == 'bad_platform',
                                         conflict=part == 'conflict', fallback=True)
    if part in objects:
        objects[part] = b'Z' + objects[part][1:]
    if part == 'short':
        objects['layer'] = objects['layer'][:-1]
    if part == 'extra':
        objects['layer'] += b'x'
    with pytest.raises(pull.PullError):
        pull.download(image, 'mirror.example/team', tmp_path / 'private.tmp', lambda *a: None)
    if part in ('index', 'bad_platform', 'conflict'):
        assert digest(objects['config']) not in seen


def test_cancel_and_refuse_existing(monkeypatch, tmp_path):
    image, objects, seen = fixture_image(monkeypatch)
    path = tmp_path / 'staging.tmp'

    def cancel(n, total):
        if n:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        pull.download(image, 'mirror.example/team', path, cancel)
    assert digest(objects['layer']) not in seen
    existing = path.read_bytes()
    with pytest.raises(pull.PullError):
        pull.download(image, 'mirror.example/team', path, lambda *a: None)
    assert path.read_bytes() == existing


@pytest.mark.parametrize('field,value', [
    ('digest', None), ('digest', 'sha256:../../bad'), ('repository', 'elsewhere/example'),
    ('tag', 'release?hidden=value'),
])
def test_invalid_record_before_network(monkeypatch, tmp_path, field, value):
    image, _, seen = fixture_image(monkeypatch)
    image[field] = value
    with pytest.raises(pull.PullError):
        pull.download(image, 'mirror.example/team', tmp_path / 'staging.tmp', lambda *a: None)
    assert seen == []
