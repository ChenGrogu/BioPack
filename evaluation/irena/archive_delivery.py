"""Create a portable tar that preserves the shared image hard links."""
from pathlib import Path, PurePosixPath
import tarfile,time
from biopack.common import read_json,write_json,sha256
root=Path(__file__).resolve().parents[2]
folder=root/'artifacts/irena-delivery';archive=root/'artifacts/irena-scrna-offline.tar'
started=time.monotonic()
with tarfile.open(archive,'w',dereference=False) as stream:stream.add(folder,arcname='irena-scrna')
with tarfile.open(archive) as stream:
    members=stream.getmembers()
    for item in members:
        assert not PurePosixPath(item.name).is_absolute() and '..' not in PurePosixPath(item.name).parts
        if item.islnk():assert item.linkname.startswith('irena-scrna/') and '..' not in PurePosixPath(item.linkname).parts
    links=sum(m.islnk() for m in members)
    assert links>=10,'Shared images were duplicated instead of hard-linked'
receipt={'status':'passed','path':str(archive),'size_bytes':archive.stat().st_size,'sha256':sha256(archive),'hardlinks':links,'elapsed_seconds':time.monotonic()-started,'contents':'Standalone workflow, standard requests, real small-data example, five task bundles, one shared Docker archive and native SIF, actual evidence'}
write_json(root/'artifacts/irena-offline-archive.json',receipt)
registry=Path.home()/'.biopack/workflows.json';data=read_json(registry)
for w in data['workflows']:
    if w['id']=='irena-scrna-chr20-development':w['delivery_files']=[str(archive),str(root/'artifacts/irena-offline-archive.json'),str(folder/'README.md')]
write_json(registry,data)
print(receipt)
