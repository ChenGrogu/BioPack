"""Host storage receipts before expensive generated builds.

This is a configurable safety margin, not a prediction of final image size.
Docker Desktop's default data directory may be a junction onto another drive.
"""
import os,shutil
from pathlib import Path
from biopack.common import require,write_json


def check_build_storage(folder,config):
    minimum=config.get('minimum_build_free_bytes',4*1024**3)
    require(isinstance(minimum,int) and not isinstance(minimum,bool) and minimum>=0,'E_RESOURCE','minimum_build_free_bytes must be a nonnegative integer')
    candidates=[('output',Path(folder).resolve())]
    local=os.environ.get('LOCALAPPDATA')
    desktop=Path(local)/'Docker/wsl/disk' if local else None
    from biopack.process import wsl_distribution,settings
    if config.get('image_format')!='sif' and os.name=='nt' and not wsl_distribution() and desktop and desktop.is_dir():candidates.append(('docker_desktop_data',desktop.resolve()))
    if wsl_distribution() and settings().get('storage_path'):
        candidates.append(('wsl_storage',Path(settings()['storage_path']).resolve()))
    extra=config.get('storage_probe_paths',[])
    require(isinstance(extra,list) and all(isinstance(p,str) for p in extra),'E_RESOURCE','storage_probe_paths must be a list of host directories')
    candidates.extend(('configured',Path(p).resolve()) for p in extra)
    rows=[]
    for role,path in candidates:
        if not path.is_dir():rows.append({'role':role,'path':str(path),'status':'blocked','reason':'directory unavailable'});continue
        usage=shutil.disk_usage(path)
        rows.append({'role':role,'path':str(path),'free_bytes':usage.free,'minimum_free_bytes':minimum,'status':'passed' if usage.free>=minimum else 'blocked'})
    record={'status':'blocked' if any(r['status']=='blocked' for r in rows) else 'passed','checks':rows,'limitation':'Margin only; does not reserve concurrent-job capacity or predict image size. Non-default daemon storage requires storage_probe_paths.'}
    write_json(Path(folder)/'storage-preflight.json',record)
    require(record['status']=='passed','E_RUNTIME_HOST','Insufficient/unavailable build storage; see storage-preflight.json. Free space or configure a suitable storage path before packaging.')
    return record
