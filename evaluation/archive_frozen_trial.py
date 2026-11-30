"""Copy and verify a recorded trial's frozen files without changing its verdict.

This local evidence snapshot is not the public source-release exporter. Its
selection is the exact lock file, including scientific inputs and reference data.
"""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require


def archive(lock,destination):
    lock=Path(lock).resolve();destination=Path(destination).resolve()
    require(not destination.exists(),'E_OUTPUT_EXISTS','Frozen archive already exists; never overwrite evidence')
    doc=read_json(lock);destination.mkdir(parents=True);rows=[]
    report=dict(status='running',created_utc=datetime.now(timezone.utc).isoformat(),original_lock_sha256=sha256(lock),
        scope='Exact frozen trial evidence; not a public release or a new experiment',files=rows)
    try:
        for name,expected in doc['files'].items():
            original=Path(name).resolve()
            require(sha256(original)==expected,'E_FROZEN','Live file changed before archival: '+name)
            # Resolve absolute input paths to distinct drive/root trees inside the snapshot.
            relative=Path(original.drive.rstrip(':') or 'root').joinpath(*original.parts[1:])
            target=(destination/relative).resolve()
            require(target.is_relative_to(destination),'E_PATH','Snapshot path escapes destination')
            target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(original,target)
            require(sha256(target)==expected,'E_CHECKSUM','Archived bytes differ: '+name)
            rows.append(dict(original=str(original),path=target.relative_to(destination).as_posix(),sha256=expected,bytes=target.stat().st_size))
        shutil.copyfile(lock,destination/'original-lock.json')
        require(sha256(destination/'original-lock.json')==report['original_lock_sha256'],'E_FROZEN','Lock changed during archival')
        report['status']='passed'
    except Exception as exc:
        report.update(status='failed',code=getattr(exc,'code','E_ARCHIVE'),error=str(exc));raise
    finally:
        report['ended_utc']=datetime.now(timezone.utc).isoformat();write_json(destination/'index.json',report)
    return dict(status=report['status'],files=len(rows),index=str(destination/'index.json'),sha256=sha256(destination/'index.json'))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--lock',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    print(archive(a.lock,a.output))
