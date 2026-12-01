"""Execute two separately frozen post-failure development attempts; preserve the original four rows."""
from datetime import datetime,timezone
from pathlib import Path
import copy
import os
import shutil
import sys
import time
ORIGIN=Path(__file__).resolve().parents[1]
CONTROLLER=ORIGIN/'.development/gpb-prospective-084rc3'
sys.path.insert(0,str(CONTROLLER));os.environ['BIOPACK_ROOT']=str(CONTROLLER)
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from biopack import process
from evaluation.experiment_supervisor_prospective import supervise
from evaluation.experiment_judge import judge


def archive_completed_images(attempt):
    """Move only complete image files after judging, with verified Windows copies."""
    attempt=Path(attempt).resolve();allowed=(ORIGIN/'artifacts/gpb-prospective-20261129/inherited-replay-batch-01').resolve()
    require(attempt.parent==allowed,'E_PATH','Unexpected attempt directory')
    source=(attempt/'images').resolve();require(source.parent==attempt,'E_PATH','Images cannot redirect outside attempt')
    destination=(Path('D:/BioPack/gpb-prospective-inherited-20261129')/attempt.name/'images').resolve()
    require(destination.is_relative_to(Path('D:/BioPack/gpb-prospective-inherited-20261129').resolve()),'E_PATH','Unexpected archive destination')
    rows=[]
    for name in ('image.docker.tar','image.sif'):
        path=source/name
        if not path.is_file():continue
        require(path.resolve().parent==source and not path.is_symlink(),'E_PATH','Image path redirected')
        destination.mkdir(parents=True,exist_ok=True);target=destination/name
        require(not target.exists(),'E_OUTPUT_EXISTS','Do not overwrite an archived image')
        require(shutil.disk_usage('D:/').free>path.stat().st_size+5*1024**3,'E_HOST_STORAGE','Archive volume reserve insufficient')
        digest=sha256(path);shutil.copyfile(path,target)
        require(sha256(target)==digest and sha256(path)==digest,'E_CHECKSUM','Image copy changed; preserve both on error')
        rows.append(dict(original_path=str(path),path=str(target),sha256=digest,bytes=target.stat().st_size))
        write_json(attempt/'image-storage-migration.json',dict(status='copy_verified_source_retained',files=rows))
        path.unlink()  # One exact verified file; never a recursive deletion.
    if rows:write_json(attempt/'image-storage-migration.json',dict(status='passed',files=rows,
        policy='Complete image files moved after external judging; logs/receipts/results unchanged; no WSL D bind required'))
    return rows


def main():
    base=ORIGIN/'artifacts/gpb-prospective-20261129';lock_path=base/'inherited-replay-selection-01/lock.json'
    lock=read_json(lock_path);verify_files(lock['files'])
    folder=base/'inherited-replay-batch-01';folder.mkdir(exist_ok=False)
    record=dict(status='running',created_utc=datetime.now(timezone.utc).isoformat(),lock=str(lock_path),
        lock_sha256=sha256(lock_path),driver_sha256=sha256(__file__),attempts=copy.deepcopy(lock['execution_order']),
        planned_rows=2,actual_generation_attempts=0,primary_results_changed=False,
        monetary_cost=None,human_controls='not_run',independent_review='not_run',
        archive_policy='After external judging, checksum-copy complete OCI/SIF files to D:/BioPack/gpb-prospective-inherited-20261129 and remove only identical E copies; append migration receipt')
    save=lambda:write_json(folder/'batch.json',record);save()
    with process.runtime_session():
        for row in record['attempts']:
            require(sha256(__file__)==record['driver_sha256'],'E_FROZEN','Batch driver changed')
            verify_files(lock['files'])
            require(shutil.disk_usage('E:/').free>12*1024**3,'E_HOST_STORAGE','Keep 12 GiB reserve before another attempt')
            require(not process.check_output(['docker','ps','-q'],text=True,timeout=30).strip(),'E_ACTIVE_JOB','Do not overlap container analyses')
            name=row['case']+'__'+row['arm'];out=folder/name
            row.update(status='running',output=str(out),started_utc=datetime.now(timezone.utc).isoformat())
            record['actual_generation_attempts']+=1;save();tick=time.monotonic()
            try:
                supervised=supervise(lock_path,row['case'],row['arm'],out)
                row['supervision']=supervised['status']
                verdict_path=folder/(name+'.external-judge.json')
                verdict=judge(lock_path,row['case'],out,verdict_path)
                row.update(status=verdict['status'],external_judge=str(verdict_path),
                    external_judge_sha256=sha256(verdict_path),fidelity=verdict['fidelity'],budget_compliant=verdict['budget_compliant'])
            except Exception as exc:
                row.update(status='failed',code=getattr(exc,'code','E_EXPERIMENT'),error=str(exc))
                if row['code']=='E_FROZEN':save();raise
            row.update(elapsed_seconds=time.monotonic()-tick,ended_utc=datetime.now(timezone.utc).isoformat());save()
            try:row['archived_images']=archive_completed_images(out)
            except Exception as exc:row['archive_error']=dict(code=getattr(exc,'code','E_ARCHIVE'),error=str(exc))
            save()
            print(name,row['status'],flush=True)
    record.update(status='completed_two_development_attempts',ended_utc=datetime.now(timezone.utc).isoformat(),
        passed=sum(r['status']=='passed' for r in record['attempts']),failed=sum(r['status']=='failed' for r in record['attempts']))
    save();print(record['status'],flush=True)


if __name__=='__main__':main()
