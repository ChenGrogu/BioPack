"""Optional read-only export from an explicitly configured containerd store."""
import json
import os
from pathlib import Path
import re
import time
from biopack import process
from .oci import Store,write_json


def configuration():
    path=os.environ.get('BIOPACK_RUNTIME_CONFIG')
    if not path or not Path(path).is_file():return None
    return json.loads(Path(path).read_text(encoding='utf8')).get('containerd_export')


def export(root,image,reference,attempt,settings):
    descriptor=image.get('Descriptor')
    if not descriptor or descriptor.get('digest')!=image['Id']:
        raise ValueError('Docker did not expose a matching OCI descriptor; use archive transport for this runtime')
    address=settings.get('address');namespace=settings.get('namespace')
    if not isinstance(address,str) or not re.fullmatch(r'/[A-Za-z0-9_./-]+\.sock',address):raise ValueError('Invalid containerd socket')
    if not isinstance(namespace,str) or not re.fullmatch(r'[a-zA-Z0-9_.-]+',namespace):raise ValueError('Invalid containerd namespace')
    prefix=['ctr','--address',address,'--namespace',namespace,'content','get']
    distro=process.wsl_distribution()
    if distro:prefix=['wsl.exe','--distribution',distro,'--',*prefix]
    attempt=Path(attempt);events=[]
    def fetch(identity,destination):
        event={'digest':identity,'started':time.time(),'command':[*prefix,identity]};events.append(event)
        write_json(attempt/'content-transfer.json',{'transport':'containerd read-only content get','events':events})
        with destination.open('xb') as out,(attempt/'content-transfer.stderr.log').open('ab') as errors:
            p=process.Popen([*prefix,identity],stdout=out,stderr=errors)
            event['client_pid']=p.pid;event['exit_code']=p.wait()
        event.update(finished=time.time(),seconds=time.time()-event['started'],bytes=destination.stat().st_size)
        write_json(attempt/'content-transfer.json',{'transport':'containerd read-only content get','events':events})
        if event['exit_code']:raise RuntimeError('Containerd content read failed; see content-transfer.json')
    return Store(Path(root)/'oci-store').import_descriptor(descriptor,reference,fetch,
        provenance={'attempt':str(attempt),'image_id':image['Id'],'scientific_analysis':'not_run',
                    'transport':'containerd content get; existing blobs rehashed locally','runtime':distro or 'native',
                    'containerd_address':address,'namespace':namespace})
