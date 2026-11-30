"""Verify the stopped Docker disk copy before this host's reversible relocation.

Uses length and 64 sampled 1-MiB blocks, explicitly not a whole-disk checksum.
The original E-drive VHD is retained, never overwritten or deleted.
"""
import hashlib,json
from pathlib import Path
from biopack.common import write_json,require

SOURCE=Path('E:/DockerDesktopStorage/disk/docker_data.vhdx')
COPY=Path('D:/BioPack/paper-knowledge-20261124/host-backup/docker_data.vhdx')

if __name__=='__main__':
    size=SOURCE.stat().st_size;require(size==COPY.stat().st_size,'E_BACKUP','Disk copy length mismatch')
    block=1024**2;offsets=sorted({i*(size-block)//63 for i in range(64)});rows=[]
    with SOURCE.open('rb') as a,COPY.open('rb') as b:
        for offset in offsets:
            a.seek(offset);b.seek(offset);one=a.read(block);two=b.read(block)
            require(one==two,'E_BACKUP','Disk copy sample mismatch')
            rows.append({'offset':offset,'bytes':len(one),'sha256':hashlib.sha256(one).hexdigest()})
    record={'status':'passed','source':str(SOURCE),'copy':str(COPY),'size_bytes':size,'verification':'Equal length and 64 sampled 1-MiB blocks; not a full-file SHA256','samples':rows,'source_preserved':True}
    write_json(COPY.parent.parent/'host-copy-check.json',record);print(json.dumps({k:record[k] for k in ('status','size_bytes','verification')}))
