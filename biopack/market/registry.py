"""Credential-free public Docker Hub import through the controller network.

The controller downloads bytes only. Layer contents are executed by Docker.
Anonymous registry bearer tokens are kept in memory, never saved in receipts.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import tarfile
import time
import httpx
from .oci import digest, write_json

ACCEPT = ', '.join(['application/vnd.oci.image.index.v1+json',
    'application/vnd.oci.image.manifest.v1+json', 'application/vnd.docker.distribution.manifest.list.v2+json',
    'application/vnd.docker.distribution.manifest.v2+json'])


def archive_public_layout(source, destination, expected_digest):
    """Archive an already downloaded layout, checking blobs while streaming.

    This is a new transport attempt: source files and any older incomplete
    archive remain untouched. Larger copies avoid thousands of alternating
    small reads/writes on external disks. No registry access or code execution.
    """
    source=Path(source).resolve(); destination=Path(destination)
    index_bytes=(source/'index.json').read_bytes(); index=json.loads(index_bytes)
    manifests=index.get('manifests',[])
    if len(manifests)!=1 or manifests[0].get('digest')!=expected_digest:
        raise ValueError('Downloaded layout differs from the pinned manifest')
    if not re.fullmatch(r'sha256:[a-f0-9]{64}',expected_digest):
        raise ValueError('Invalid pinned manifest digest')
    selected=manifests[0]
    manifest_path=source/'blobs/sha256'/expected_digest[7:]
    raw=manifest_path.read_bytes()
    if len(raw)!=selected['size'] or hashlib.sha256(raw).hexdigest()!=expected_digest[7:]:
        raise ValueError('Downloaded manifest checksum mismatch')
    manifest=json.loads(raw)
    descriptors=[selected,manifest['config'],*manifest['layers']]
    unique={}
    for item in descriptors:
        key=item.get('digest','')
        if not re.fullmatch(r'sha256:[a-f0-9]{64}',key) or type(item.get('size')) is not int or item['size']<0:
            raise ValueError('Invalid downloaded blob descriptor')
        if key in unique and unique[key]['size']!=item['size']:
            raise ValueError('Conflicting downloaded blob descriptors')
        unique[key]=item
        path=source/'blobs/sha256'/key[7:]
        if path.is_symlink() or not path.is_file() or path.stat().st_size!=item['size']:
            raise ValueError('Missing, linked or truncated downloaded blob')
    layout_bytes=(source/'oci-layout').read_bytes()
    if json.loads(layout_bytes).get('imageLayoutVersion')!='1.0.0':
        raise ValueError('Unsupported downloaded OCI layout')
    destination.mkdir(parents=True,exist_ok=False)
    archive=destination/'image.oci.tar'; progress={'status':'archiving','started':time.time(),'source':str(source),
        'expected_digest':expected_digest,'copy_buffer_bytes':8*1024*1024,'blobs':[]}
    write_json(destination/'progress.json',progress)

    class CheckedReader:
        def __init__(self,stream):self.stream=stream;self.checksum=hashlib.sha256()
        def read(self,size=-1):
            data=self.stream.read(size);self.checksum.update(data);return data

    try:
        with tarfile.open(archive,'x',copybufsize=8*1024*1024) as tar:
            for name,data in [('oci-layout',layout_bytes),('index.json',index_bytes)]:
                entry=tarfile.TarInfo(name);entry.size=len(data);entry.mode=0o644
                tar.addfile(entry,io.BytesIO(data))
            for key,item in unique.items():
                progress['current_blob']=key;write_json(destination/'progress.json',progress)
                entry=tarfile.TarInfo('blobs/sha256/'+key[7:]);entry.size=item['size'];entry.mode=0o644
                with (source/'blobs/sha256'/key[7:]).open('rb') as stream:
                    reader=CheckedReader(stream);tar.addfile(entry,reader)
                if reader.checksum.hexdigest()!=key[7:]:raise ValueError('Downloaded blob checksum mismatch: '+key)
                progress['blobs'].append({'digest':key,'bytes':item['size'],'sha256_check':'passed'})
        progress['status']='checking_archive';write_json(destination/'progress.json',progress)
        receipt={'archive':str(archive),'sha256':digest(archive),'selected_descriptor':selected,
            'source_layout':str(source),'source_index_sha256':hashlib.sha256(index_bytes).hexdigest(),
            'bytes':archive.stat().st_size,'blobs':progress['blobs'],'finished':time.time(),
            'meaning':'Reused downloaded bytes, all referenced blobs rechecked; not a new download or installation'}
        write_json(destination/'receipt.json',receipt)
        progress.update(status='finished',finished=receipt['finished']);write_json(destination/'progress.json',progress)
        return receipt
    except Exception as exc:
        progress.update(status='failed',reason=f'{type(exc).__name__}: {exc}',finished=time.time())
        write_json(destination/'progress.json',progress);raise


def fetch_blob(client,url,headers,item,target,events,record,previous=None,refresh_auth=None):
    """Resume a bounded network retry; trust a blob only after full SHA256."""
    identity=item['digest'];size=item['size'];temporary=target.with_suffix('.partial')
    if previous:
        complete=Path(previous)/identity[7:];partial=complete.with_suffix('.partial')
        if complete.is_file() and complete.stat().st_size==size and digest(complete)==identity[7:]:
            shutil.copyfile(complete,target)
            events.append({'digest':identity,'status':'reused_verified_blob','bytes':size,'source':str(complete)})
            record();return
        if partial.is_file() and 0<partial.stat().st_size<size:
            shutil.copyfile(partial,temporary)
            events.append({'digest':identity,'status':'copied_unverified_partial','bytes':partial.stat().st_size,'source':str(partial)})
            record()
    for attempt in range(1,4):
        offset=temporary.stat().st_size if temporary.exists() else 0
        if offset==size:break
        if offset>size:raise ValueError('Partial registry blob exceeds declared size')
        event={'digest':identity,'attempt':attempt,'requested_offset':offset,'started':time.time()};events.append(event);record()
        try:
            if refresh_auth:refresh_auth(False)
            request_headers={**headers,**({'Range':f'bytes={offset}-'} if offset else {})}
            with client.stream('GET',url,headers=request_headers) as response:
                response.raise_for_status();event['http_status']=response.status_code
                if response.status_code==206:
                    expected=f'bytes {offset}-{size-1}/{size}'
                    if response.headers.get('content-range')!=expected:raise ValueError('Registry resume range mismatch')
                    mode='ab' if offset else 'wb'
                elif response.status_code==200:
                    mode='wb';event['range_ignored_restart']=bool(offset)
                else:raise ValueError('Unexpected registry blob response')
                with temporary.open(mode) as out:
                    for chunk in response.iter_bytes(1024*1024):out.write(chunk)
            if temporary.stat().st_size!=size:raise httpx.RemoteProtocolError('Incomplete registry blob')
            event.update(status='downloaded',finished=time.time(),bytes=temporary.stat().st_size);record();break
        except (httpx.TransportError,httpx.HTTPStatusError) as exc:
            event.update(status='network_failed',error_type=type(exc).__name__,finished=time.time(),bytes=temporary.stat().st_size if temporary.exists() else 0);record()
            if isinstance(exc,httpx.HTTPStatusError) and exc.response.status_code==401 and refresh_auth:
                refresh_auth(True);event['anonymous_authorization_refreshed']=True;record()
            elif isinstance(exc,httpx.HTTPStatusError) and exc.response.status_code not in (408,429,500,502,503,504):raise
            if attempt==3:raise
            time.sleep(attempt)
    if temporary.stat().st_size!=size or digest(temporary)!=identity[7:]:raise ValueError('Registry blob checksum mismatch')
    temporary.replace(target)


def _share_verified_blob(path, shared_root):
    """Deduplicate immutable source-image blobs, never accept a corrupt cache."""
    path=Path(path);shared_root=Path(shared_root)
    if not re.fullmatch(r'[0-9a-f]{64}',path.name):raise ValueError('Invalid shared blob identity')
    if path.is_symlink() or not path.is_file() or digest(path)!=path.name:
        raise ValueError('Source blob checksum mismatch before sharing')
    shared_root.mkdir(parents=True,exist_ok=True);target=shared_root/path.name
    if target.exists() or target.is_symlink():
        if target.is_symlink() or not target.is_file() or digest(target)!=path.name:
            raise ValueError('Shared source blob is corrupt')
        if os.path.samefile(path,target):return 'already_shared'
        # The local path was created by this download attempt. Link first, then
        # atomically replace that duplicate; other layouts and evidence remain.
        replacement=path.with_name(path.name+'.shared-link')
        try:
            os.link(target,replacement)
        except OSError:
            return 'verified_copy_retained'
        try:os.replace(replacement,path)
        finally:
            if replacement.exists():replacement.unlink()
        return 'linked_existing_blob'
    try:os.link(path,target)
    except FileExistsError:return _share_verified_blob(path,shared_root)
    except OSError:
        # Cross-volume storage cannot share an inode. Keep the complete local
        # layout instead of pretending it provides physical deduplication.
        return 'verified_local_blob_only'
    return 'linked_new_blob'


def public_image(repository, tag, folder, reuse_blobs_from=None, *,
                 materialize_archive=True, shared_blob_root=None, expected_digest=None):
    if not re.fullmatch(r'[a-z0-9._-]+/[a-z0-9._-]+', repository): raise ValueError('Explicit public org/repository required')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', tag): raise ValueError('Invalid image tag')
    if type(materialize_archive) is not bool:raise ValueError('Archive selection must be boolean')
    if expected_digest is not None and not re.fullmatch(r'sha256:[0-9a-f]{64}',expected_digest):
        raise ValueError('Invalid expected image manifest digest')
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=False)
    blobs = folder/'blobs/sha256'; blobs.mkdir(parents=True)
    events=[]
    def record():write_json(folder/'blob-transfers.json',{'events':events})
    with httpx.Client(timeout=90, follow_redirects=True) as client:
        headers={'Accept':ACCEPT};authorization_expires=0.0
        def refresh_auth(force=False):
            nonlocal authorization_expires
            if not force and time.monotonic()<authorization_expires:return
            auth=client.get('https://auth.docker.io/token',params={'service':'registry.docker.io','scope':f'repository:{repository}:pull'})
            auth.raise_for_status();data=auth.json();headers['Authorization']='Bearer '+data['token']
            authorization_expires=time.monotonic()+max(1,int(data.get('expires_in',300))-30)
        refresh_auth()
        base = f'https://registry-1.docker.io/v2/{repository}/'
        def manifest(reference):
            response = client.get(base+'manifests/'+reference, headers=headers); response.raise_for_status()
            identity = 'sha256:' + hashlib.sha256(response.content).hexdigest()
            if reference.startswith('sha256:') and reference != identity: raise ValueError('Manifest digest mismatch')
            if response.headers.get('Docker-Content-Digest',identity) != identity: raise ValueError('Registry digest mismatch')
            record = response.json(); (blobs/identity[7:]).write_bytes(response.content)
            return record, {'mediaType': record.get('mediaType',response.headers['Content-Type']),
                            'digest':identity,'size':len(response.content)}
        root, original = manifest(tag)
        if 'manifests' in root:
            selected = [m for m in root['manifests'] if m.get('platform',{}).get('os')=='linux'
                        and m.get('platform',{}).get('architecture')=='amd64']
            if len(selected) != 1: raise ValueError('Expected one Linux amd64 manifest')
            root, selected_descriptor = manifest(selected[0]['digest'])
        else: selected_descriptor = original
        if expected_digest is not None and selected_descriptor['digest']!=expected_digest:
            raise ValueError('Public image differs from the pinned selected manifest')
        for item in [root['config'], *root['layers']]:
            identity = item['digest']
            if not re.fullmatch(r'sha256:[0-9a-f]{64}',identity): raise ValueError('Unsupported blob digest')
            target = blobs/identity[7:]
            if target.exists() or target.is_symlink():
                if target.is_symlink() or not target.is_file() or target.stat().st_size!=item['size'] or digest(target)!=identity[7:]:
                    raise ValueError('Repeated source blob descriptor conflicts with local bytes')
                events.append({'digest':identity,'status':'reused_verified_local_blob','bytes':item['size']});record();continue
            shared=Path(shared_blob_root)/identity[7:] if shared_blob_root is not None else None
            if shared is not None and (shared.exists() or shared.is_symlink()):
                if shared.is_symlink() or not shared.is_file() or shared.stat().st_size!=item['size'] or digest(shared)!=identity[7:]:
                    raise ValueError('Shared source blob is corrupt')
                try:
                    os.link(shared,target);storage='hardlink'
                except OSError:
                    shutil.copyfile(shared,target);storage='copy'
                events.append({'digest':identity,'status':'reused_verified_shared_blob','bytes':item['size'],'storage':storage});record()
            else:
                fetch_blob(client,base+'blobs/'+identity,headers,item,target,events,record,reuse_blobs_from,refresh_auth)
                if shared_blob_root is not None:
                    events.append({'digest':identity,'status':_share_verified_blob(target,shared_blob_root),'bytes':item['size']});record()
    index = {'schemaVersion':2,'mediaType':'application/vnd.oci.image.index.v1+json',
             'manifests':[{**selected_descriptor,'annotations':{'org.opencontainers.image.ref.name':f'docker.io/{repository}:{tag}'}}]}
    write_json(folder/'oci-layout',{'imageLayoutVersion':'1.0.0'}); write_json(folder/'index.json',index)
    archive = folder/'image.oci.tar' if materialize_archive else None
    if archive is not None:
        with tarfile.open(archive,'x',copybufsize=8*1024*1024) as tar:
            for name in ('oci-layout','index.json'): tar.add(folder/name,arcname=name)
            for path in blobs.iterdir(): tar.add(path,arcname='blobs/sha256/'+path.name)
    receipt = {'source':f'docker.io/{repository}:{tag}','selected_platform':'linux/amd64',
               'tag_descriptor':original,'selected_descriptor':selected_descriptor,
               'archive':str(archive) if archive else None,'sha256':digest(archive) if archive else None,
               'layout':str(folder),'index_sha256':digest(folder/'index.json'),
               'shared_blob_root':str(shared_blob_root) if shared_blob_root is not None else None,
               'transport':'public Registry V2 HTTPS via controller; no credentials saved'}
    receipt['blob_transfer_log']=str(folder/'blob-transfers.json')
    write_json(folder/'receipt.json',receipt)
    return receipt
