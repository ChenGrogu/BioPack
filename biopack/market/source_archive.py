"""Download pinned public source bytes; execution remains in the container."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tarfile
import time
import httpx
from .oci import digest, write_json


def download_file(client,url,folder,name):
    """Stream software/data archives; the small metadata limit does not apply."""
    if not re.fullmatch(r'[A-Za-z0-9_.+-]+',name):raise ValueError('Unsafe download filename')
    folder=Path(folder);target=folder/name
    for attempt in range(3):
        partial=folder/f'{name}.{time.time_ns()}.partial'
        try:
            with client.stream('GET',url,follow_redirects=True) as response:
                response.raise_for_status();expected=int(response.headers.get('content-length',0))
                if shutil.disk_usage(folder).free<expected+1024**3:raise ValueError('Insufficient download space')
                total=0;checked=0
                with partial.open('xb') as out:
                    for block in response.iter_bytes(1024**2):
                        out.write(block);total+=len(block);checked+=len(block)
                        if checked>=64*1024**2:
                            if shutil.disk_usage(folder).free<1024**3:raise ValueError('Download reached storage reserve')
                            checked=0
                resolved=str(response.url)
                # Content-Length can refer to compressed transfer bytes.
                if expected and not response.headers.get('content-encoding') and total!=expected:
                    raise ValueError('Archive download length mismatch')
            if target.exists():raise ValueError('Refusing to replace an existing downloaded source')
            partial.replace(target)
            return {'url':url,'resolved_url':resolved,'file':name,'sha256':digest(target),'bytes':total}
        except (httpx.TransportError,httpx.HTTPStatusError) as exc:
            with (folder/'network-events.jsonl').open('a',encoding='utf8') as log:
                log.write(json.dumps({'url':url,'attempt':attempt+1,'error':type(exc).__name__,
                    'status':getattr(getattr(exc,'response',None),'status_code',None),'time':time.time(),
                    'partial':str(partial),'partial_bytes':partial.stat().st_size if partial.exists() else 0})+'\n')
            if isinstance(exc,httpx.HTTPStatusError) and exc.response.status_code<500:raise
            if attempt==2:raise
            time.sleep(attempt+1)


def download_github_archive(repository,ref,folder):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository) or not re.fullmatch(r'[A-Za-z0-9._/-]+',ref):
        raise ValueError('Invalid source repository/revision')
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    url=f'https://codeload.github.com/{repository}/tar.gz/{ref}';archive=folder/'source.tar.gz';receipt=folder/'receipt.json'
    if receipt.exists():
        record=json.loads(receipt.read_text(encoding='utf8'))
        if record['url']!=url or digest(archive)!=record['sha256']:raise ValueError('Cached source archive changed')
        return archive,record
    events=[]
    for attempt in range(3):
        partial=folder/f'{time.time_ns()}.partial';started=time.time()
        try:
            with httpx.Client(timeout=90,follow_redirects=True) as client,client.stream('GET',url) as response:
                response.raise_for_status();length=int(response.headers.get('content-length',0))
                if shutil.disk_usage(folder).free<length+30*1024**3:raise ValueError('Insufficient source download storage')
                checked=0
                with partial.open('xb') as out:
                    for chunk in response.iter_bytes(1024*1024):
                        out.write(chunk);checked+=len(chunk)
                        if checked>=64*1024**2:
                            if shutil.disk_usage(folder).free<30*1024**3:raise ValueError('Source download reached storage reserve')
                            checked=0
            with tarfile.open(partial,'r:gz') as tar:commit=tar.pax_headers.get('comment','').strip()
            if not re.fullmatch(r'[a-f0-9]{40}',commit):raise ValueError('Git archive does not provide a full commit ID')
            if re.fullmatch('[a-f0-9]{40}',ref) and commit!=ref:raise ValueError('Downloaded Git archive commit mismatch')
            partial.replace(archive)
            record={'repository':repository,'requested_ref':ref,'commit':commit,'url':url,'sha256':digest(archive),
                'bytes':archive.stat().st_size,'events':events,'execution':'Downloaded bytes only; commit read from Git global pax header'}
            write_json(receipt,record);return archive,record
        except httpx.TransportError as exc:
            events.append({'attempt':attempt+1,'started':started,'finished':time.time(),'error':type(exc).__name__,
                'reason':str(exc),'partial':str(partial),'bytes':partial.stat().st_size if partial.exists() else 0})
            write_json(folder/'network-events.json',events)
            if attempt==2:raise
            time.sleep(attempt+1)


def metadata_from_archive(path,expected_commit=None):
    """Read selected regular text members, without extracting or executing code."""
    from pathlib import PurePosixPath
    allowed={'setup.py','setup.cfg','pyproject.toml','DESCRIPTION','requirements.txt','README.md','README.rst'}
    files={};tree=[];size=0;root=None
    with tarfile.open(path,'r:gz') as tar:
        commit=tar.pax_headers.get('comment','').strip()
        if expected_commit and commit!=expected_commit:raise ValueError('Source archive commit mismatch')
        for item in tar:
            p=PurePosixPath(item.name)
            if p.is_absolute() or '..' in p.parts or '\\' in item.name:raise ValueError('Unsafe source archive member')
            if not p.parts:continue
            if root is None:root=p.parts[0]
            if p.parts[0]!=root:raise ValueError('Source archive has multiple roots')
            if len(p.parts)<2 or not item.isfile():continue
            relative=PurePosixPath(*p.parts[1:]);tree.append({'path':str(relative),'type':'blob'})
            if relative.name not in allowed or len(relative.parts)>5:continue
            if item.size>2*1024**2:continue
            size+=item.size
            if size>32*1024**2:raise ValueError('Source metadata exceeds structural inspection limit')
            files[str(relative)]=tar.extractfile(item).read().decode('utf8',errors='replace')
    return {'commit':commit,'files':files,'tree':tree,'truncated':False}


def prepare(source, root):
    if source.get('installer') not in ('python_github','r_github','python_script','r_script'):return source
    if source.get('source_archive'):
        if digest(source['source_archive'])!=source.get('source_archive_sha256'):raise ValueError('Pinned source archive changed')
        return source
    repository=source['source_repository'].lower();commit=source['commit']
    if not re.fullmatch(r'[a-z0-9_.-]+/[a-z0-9_.-]+',repository) or not re.fullmatch(r'[a-f0-9]{40}',commit):
        raise ValueError('Source archive requires verified repository and commit')
    identity=hashlib.sha256((repository+'@'+commit).encode()).hexdigest()
    folder=Path(root)/'source-archives'/identity;folder.mkdir(parents=True,exist_ok=True)
    archive,record=download_github_archive(repository,commit,folder)
    return {**source,'source_archive':str(archive),'source_archive_sha256':record['sha256']}
