"""Import real OCI archives without flattening their shared layers."""
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import tarfile
import uuid
import time


# D-drive status files may remain locked while Windows flushes an atomic write.
# Retry only sharing/permission failures; missing and malformed evidence fail.
STATE_IO_ATTEMPTS = 20


def _sharing_delay(attempt):
    time.sleep(min(0.1 * (attempt + 1), 1.0))


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_json(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')
    for attempt in range(STATE_IO_ATTEMPTS):
        try:temporary.replace(path);break
        except PermissionError:
            if attempt==STATE_IO_ATTEMPTS-1:raise
            _sharing_delay(attempt)


def read_json(path):
    """Retry short Windows sharing locks, never hide corrupt/missing records."""
    for attempt in range(STATE_IO_ATTEMPTS):
        try:return json.loads(Path(path).read_text(encoding='utf8'))
        except PermissionError:
            if attempt==STATE_IO_ATTEMPTS-1:raise
            _sharing_delay(attempt)


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        (self.root / 'blobs/sha256').mkdir(parents=True, exist_ok=True)
        (self.root / 'receipts').mkdir(exist_ok=True)

    def receipt_path(self, reference):
        # OCI tags contain colons, which must not become NTFS stream names.
        return self.root / 'receipts' / (hashlib.sha256(reference.encode()).hexdigest() + '.json')

    def blob(self, identity):
        if not re.fullmatch(r'sha256:[a-f0-9]{64}', identity):
            raise ValueError('Unsupported or unsafe OCI digest')
        return self.root / 'blobs/sha256' / identity.split(':')[1]

    def closure(self, descriptor, visited=None, verified=None):
        visited = {} if visited is None else visited
        identity = descriptor['digest']; path = self.blob(identity)
        if identity in visited: return visited
        if not path.is_file() or path.stat().st_size != descriptor['size'] or (
            (verified or {}).get(identity) != descriptor['size'] and digest(path) != identity[7:]):
            raise ValueError('Missing/corrupt OCI descriptor: ' + identity)
        visited[identity] = path.stat().st_size
        kind = descriptor['mediaType']
        if 'manifest' in kind or 'index' in kind or 'manifest.list' in kind:
            record = json.loads(path.read_text(encoding='utf8'))
            for child in record.get('manifests', []): self.closure(child, visited,verified)
            if 'config' in record: self.closure(record['config'], visited,verified)
            for child in record.get('layers', []): self.closure(child, visited,verified)
        return visited

    def import_archive(self, archive, reference, provenance=None):
        with Path(archive).open('rb') as stream:
            return self.import_stream(stream,reference,provenance)

    def import_stream(self, stream, reference, provenance=None, finish=None):
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,180}', reference):
            raise ValueError('Invalid OCI reference')
        class HashedReader:
            def __init__(self, original):self.original=original;self.hash=hashlib.sha256();self.bytes=0
            def read(self,n=-1):
                data=self.original.read(n);self.hash.update(data);self.bytes+=len(data);return data
        reader=HashedReader(stream);new_bytes = 0; index = None; layout = None;verified={}
        with tarfile.open(fileobj=reader, mode='r|*') as source:
            for member in source:
                name = member.name.removeprefix('./').rstrip('/')
                if member.isdir() and name in ('blobs', 'blobs/sha256'): continue
                if not member.isfile(): raise ValueError('OCI archive contains a non-regular member')
                if name in ('index.json', 'oci-layout', 'manifest.json', 'repositories'):
                    if member.size > 16 * 1024 * 1024: raise ValueError('Oversized OCI metadata')
                    if name == 'index.json': index = json.load(source.extractfile(member))
                    if name == 'oci-layout': layout = json.load(source.extractfile(member))
                    continue
                if not re.fullmatch(r'blobs/sha256/[a-f0-9]{64}', name):
                    raise ValueError('Unsafe/unknown OCI archive member: ' + name)
                identity = 'sha256:' + name.split('/')[-1]; target = self.blob(identity)
                temporary = target.with_name(target.name + '.' + uuid.uuid4().hex + '.tmp')
                h = hashlib.sha256()
                try:
                    from contextlib import nullcontext
                    existing = target.exists()
                    with source.extractfile(member) as inp, (nullcontext(None) if existing else temporary.open('xb')) as out:
                        for chunk in iter(lambda: inp.read(1024 * 1024), b''):
                            h.update(chunk)
                            if out is not None: out.write(chunk)
                    if h.hexdigest() != identity[7:]: raise ValueError('OCI blob checksum mismatch')
                    if existing:
                        if digest(target) != identity[7:]: raise ValueError('Existing OCI store is corrupt')
                    else:
                        temporary.replace(target); new_bytes += member.size
                    verified[identity]=member.size
                finally:
                    if temporary.exists(): temporary.unlink()
        if layout != {'imageLayoutVersion': '1.0.0'} or not index or index.get('schemaVersion') != 2:
            raise ValueError('Archive is not an OCI image layout; no synthetic digest is substituted')
        descriptors = index['manifests']
        if len(descriptors) != 1: raise ValueError('Select one image/index per imported reference')
        descriptor = dict(descriptors[0]); closure = self.closure(descriptor,verified=verified)
        while reader.read(1024*1024):pass
        if finish is not None:finish()
        receipt = {'reference': reference, 'descriptor': descriptor, 'archive_sha256': reader.hash.hexdigest(),
                   'archive_bytes': reader.bytes, 'blobs': closure,
                   'unique_bytes_added': new_bytes, 'provenance': provenance or {}, 'status': 'passed'}
        return self.register(receipt)

    def import_descriptor(self, descriptor, reference, fetch_blob, provenance=None):
        """Fetch only absent content-addressed blobs; verify every reused blob."""
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,180}',reference):raise ValueError('Invalid OCI reference')
        verified={};new_bytes=0;reused_bytes=0
        def visit(item):
            nonlocal new_bytes,reused_bytes
            identity=item['digest'];target=self.blob(identity)
            if identity in verified:
                if verified[identity]!=item['size']:raise ValueError('Conflicting OCI descriptor sizes')
                return
            if target.exists():
                if target.stat().st_size!=item['size'] or digest(target)!=identity[7:]:raise ValueError('Existing OCI store is corrupt')
                reused_bytes+=item['size']
            else:
                temporary=target.with_name(target.name+'.'+uuid.uuid4().hex+'.tmp')
                try:
                    fetch_blob(identity,temporary)
                    if not temporary.is_file() or temporary.stat().st_size!=item['size'] or digest(temporary)!=identity[7:]:
                        raise ValueError('Fetched OCI blob checksum/size mismatch')
                    temporary.replace(target);new_bytes+=item['size']
                finally:
                    if temporary.exists():temporary.unlink()
            verified[identity]=item['size']
            kind=item['mediaType']
            if 'manifest' in kind or 'index' in kind or 'manifest.list' in kind:
                if item['size']>16*1024*1024:raise ValueError('Oversized OCI metadata')
                record=json.loads(target.read_text(encoding='utf8'))
                for child in record.get('manifests',[]):visit(child)
                if 'config' in record:visit(record['config'])
                for child in record.get('layers',[]):visit(child)
        visit(descriptor)
        closure=self.closure(descriptor,verified=verified)
        return self.register({'reference':reference,'descriptor':descriptor,'archive_sha256':None,'archive_bytes':None,
            'blobs':closure,'unique_bytes_added':new_bytes,'transferred_blob_bytes':new_bytes,
            'reused_blob_bytes_verified':reused_bytes,'provenance':provenance or {},'status':'passed',
            'archive_status':'not_created; export_archive creates a separately checksummed OCI archive on request'})

    def register(self, receipt):
        reference=receipt['reference'];descriptor=receipt['descriptor']
        # Serialize reference/index updates; blobs are immutable and atomic.
        with sqlite3.connect(self.root / 'local-index.sqlite3', timeout=120) as db:
            db.execute('CREATE TABLE IF NOT EXISTS images (reference TEXT PRIMARY KEY, receipt TEXT)')
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT receipt FROM images WHERE reference=?', (reference,)).fetchone()
            if old and json.loads(old[0])['descriptor']['digest'] != descriptor['digest']:
                raise ValueError('An immutable market reference cannot be replaced')
            if old:
                return json.loads(old[0])
            db.execute('INSERT OR IGNORE INTO images VALUES (?,?)', (reference, json.dumps(receipt)))
            entries = [json.loads(r[0]) for r in db.execute('SELECT receipt FROM images ORDER BY reference')]
            write_json(self.root / 'oci-layout', {'imageLayoutVersion': '1.0.0'})
            write_json(self.root / 'index.json', {'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.index.v1+json',
                'manifests': [{**r['descriptor'], 'annotations': {'org.opencontainers.image.ref.name': r['reference']}} for r in entries]})
            write_json(self.receipt_path(reference), receipt)
        return receipt

    def statistics(self):
        receipts = [json.loads(p.read_text(encoding='utf8')) for p in (self.root / 'receipts').glob('*.json')]
        unique = {}; total = 0
        for row in receipts:
            total += sum(row['blobs'].values()); unique.update(row['blobs'])
        return {'images': len(receipts), 'separate_image_blob_bytes': total,
                'shared_store_blob_bytes': sum(unique.values()), 'duplicate_blob_bytes_avoided': total - sum(unique.values()),
                'measurement': 'Actual stored OCI descriptor/blob bytes; not measured network transfer time or SIF savings'}

    def export_archive(self, reference, destination):
        receipt = json.loads(self.receipt_path(reference).read_text(encoding='utf8'))
        closure = self.closure(receipt['descriptor']); destination = Path(destination)
        # Docker's containerd store requires a normalized image name. A bare
        # OCI reference can be reported as loaded yet be unresolvable by Docker.
        tag=re.sub(r'[^a-zA-Z0-9_.-]','-',reference)
        if len(tag)>110:tag=tag[:80]+'-'+hashlib.sha256(reference.encode()).hexdigest()[:20]
        image_tag='docker.io/biopack/market-export:'+tag
        import io
        with tarfile.open(destination, 'x') as tar:
            def metadata(name, data):
                raw = json.dumps(data).encode(); info = tarfile.TarInfo(name); info.size = len(raw); tar.addfile(info, io.BytesIO(raw))
            metadata('oci-layout', {'imageLayoutVersion': '1.0.0'})
            metadata('index.json', {'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.index.v1+json',
                'manifests': [{**receipt['descriptor'], 'annotations': {'org.opencontainers.image.ref.name': image_tag,
                    'io.containerd.image.name':image_tag}}]})
            for identity in closure: tar.add(self.blob(identity), arcname='blobs/sha256/' + identity[7:], recursive=False)
        return {'path': str(destination), 'sha256': digest(destination), 'bytes': destination.stat().st_size,'image_tag':image_tag}
