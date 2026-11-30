"""Checksum-verified, deduplicated protection of selected completed evidence.

Does not move originals, copy private controller state, or claim to back up the
large raw inputs/images. Reports preserve logical source locations per blob.
"""
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from evaluation.formal_checkpoint import REPORTS


def main(attempt=1):
    study=Path('D:/BioPack/formal-study-20261125').resolve()
    out=Path('E:/paper2container/artifacts/formal-recovery-20261126')/f'protected-evidence-{attempt:02d}';out.mkdir(exist_ok=False)
    blobs=out/'blobs';blobs.mkdir();selected={};rows=[];skipped=[]
    def select(path,expected=None):
        p=Path(path).resolve()
        require(p.is_relative_to(study),'E_PATH','Evidence outside study')
        if p.is_file(): selected[str(p)]=expected or selected.get(str(p))
    for relative in REPORTS.values():
        p=study/relative
        if not p.is_file():continue
        select(p);data=read_json(p)
        # Main scientific method outputs; application normalization matrices
        # remain in the original archive, not silently included in this backup.
        if relative.startswith('application'):continue
        for row in data.get('runs',[]):
            dest=row.get('output') or row.get('adapter_output')
            if not dest:continue
            folder=Path(dest).resolve()
            if not folder.is_relative_to(study):
                skipped.append(dict(report=relative,output=dest,reason='Container-local or outside-study output, not a host result directory; report itself is copied'))
                continue
            for name in ['result.json','provenance.json','runtime.log','reference.tsv','native_counts.tsv','record.json']:
                select(folder/name,row.get('reference_sha256') if name in ('reference.tsv','native_counts.tsv') else row.get('result_sha256') if name=='result.json' else None)
            for log in (folder/'logs').glob('*.log'):select(log)
            if (folder/'result.json').is_file():
                result=read_json(folder/'result.json')
                for descriptor in result.get('outputs',{}).values():
                    core=(folder/descriptor['path']).resolve()
                    require(core.is_relative_to(folder),'E_PATH','Core escaped output folder')
                    select(core,descriptor['sha256'])
        for name in ['protocol.json','fidelity.json','comparison.json']:
            select(p.parent/name)
    record=dict(status='running',scope='Selected report/core/native-reference/log evidence; not a backup of all raw data, images or every historical attempt',
        original_files_moved=False,files=rows,unmapped_output_paths=skipped,driver_sha256=sha256(__file__))
    write_json(out/'index.json',record)
    for original,expected in selected.items():
        p=Path(original);row=dict(original=original,status='not_run');rows.append(row)
        try:
            digest=sha256(p);require(expected is None or digest==expected,'E_CHECKSUM','Existing scientific evidence differs from recorded checksum')
            target=blobs/digest
            if not target.exists():
                require(shutil.disk_usage(out).free>p.stat().st_size+768*1024**2,'E_HOST_STORAGE','Preserve SSD runtime headroom')
                shutil.copyfile(p,target);require(sha256(target)==digest,'E_CHECKSUM','SSD evidence copy differs')
            row.update(status='passed',sha256=digest,blob=str(target.relative_to(out)),bytes=p.stat().st_size)
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_BACKUP'),error=str(exc))
        write_json(out/'index.json',record)
    record.update(status='passed_selected_evidence_backup' if all(r['status']=='passed' for r in rows) else 'incomplete_backup',
        source_files=len(rows),unique_blobs=len(list(blobs.iterdir())),stored_bytes=sum(p.stat().st_size for p in blobs.iterdir()))
    write_json(out/'index.json',record);print({k:record[k] for k in ['status','source_files','unique_blobs','stored_bytes']})


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--attempt',type=int,default=1);a=p.parse_args();main(a.attempt)
