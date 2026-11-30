"""Retry the interrupted complete-fragment call entirely on internal SSD."""
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation import native_container

SSD=ROOT/'artifacts/formal-recovery-20261126'
IMAGE='sha256:4435a848bd2ff0f2f14307c5e5760437fdc37958baede5eaf70f3d67d5c6eeb8'


def main():
    out=SSD/'fragment-qc-recovery-02';out.mkdir(exist_ok=False)
    staging=SSD/'fragment-staging-01';prior=read_json(SSD/'prior-evidence/fragment-qc-original-references-01/report.json')
    code=out/'code';code.mkdir()
    for source,target in [('signac_fragment_qc_original.R','original.R'),('fragment_stream_audit.py','audit.py')]:
        shutil.copyfile(ROOT/'evaluation'/source,code/target)
    require(sha256(code/'original.R')==prior['native_script_sha256'],'E_FROZEN','Original scientific script changed')
    record=dict(status='waiting_for_complete_ssd_staging',driver_sha256=sha256(__file__),image_id=IMAGE,stages=[],
        prior_failure='D-drive native reference01 multiome_10970 exit1 during USB volume dismount',
        input_not_subsampled=True,original_method_changed=False,formal_heldout=False,new_independent_datasets=0,
        code={p.name:sha256(p) for p in code.iterdir()},active_storage='E internal SSD only; D retains original source and failed evidence')
    write_json(out/'report.json',record);wait=time.monotonic()
    try:
        while read_json(staging/'receipt.json')['status']=='running':
            require(time.monotonic()-wait<1800,'E_COPY_TIMEOUT','Complete SSD input copy did not finish in30min');time.sleep(5)
        copied=read_json(staging/'receipt.json');require(copied['status']=='passed','E_CHECKSUM','SSD copy/readback validation failed')
        record.update(status='running',staging_receipt_sha256=sha256(staging/'receipt.json'));write_json(out/'report.json',record)
        with process.runtime_session():
            for stage in ['native_qc','independent_stream_audit']:
                dest=out/stage;dest.mkdir();row=dict(stage=stage,status='running',output=str(dest));record['stages'].append(row);write_json(out/'report.json',record);start=time.monotonic()
                cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
                     '--cpus','1','--memory','2048m' if stage=='native_qc' else '1024m','--tmpfs','/tmp:rw,size=64m','-e','HOME=/tmp','-e','OPENBLAS_NUM_THREADS=1']
                mounts=[(code,'/reference',True),(staging,'/inputs',True),(dest,'/outputs',False)]
                if stage!='native_qc':mounts.append((out/'native_qc','/original',True))
                for src,target,ro in mounts:cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
                if stage=='native_qc':
                    cmd+=['--entrypoint','Rscript',IMAGE,'--vanilla','/reference/original.R','/inputs/multiome_10970.fragments.tsv.gz','/inputs/cells.tsv','/outputs/native_counts.tsv']
                else:
                    cmd+=['--entrypoint','python',IMAGE,'/reference/audit.py','/inputs/multiome_10970.fragments.tsv.gz','/inputs/multiome_10970.fragments.tsv.gz.tbi',
                          '/inputs/cells.tsv','/original/native_counts.tsv','/outputs',copied['copy_sha256']]
                with (dest/'runtime.log').open('w',encoding='utf8') as log:p=native_container.run(cmd,log,7200,row)
                row['returncode']=p.returncode;row['elapsed_seconds']=time.monotonic()-start
                require(p.returncode==0,'E_REFERENCE' if stage=='native_qc' else 'E_CONTENT',stage+' failed; prior and new logs retained')
                artifact=dest/('native_counts.tsv' if stage=='native_qc' else 'audit.json')
                row.update(status='passed',artifact=str(artifact),artifact_sha256=sha256(artifact));write_json(out/'report.json',record);print(stage,'passed',flush=True)
        record['status']='passed'
    except Exception as exc:
        if record['stages'] and record['stages'][-1]['status']=='running':record['stages'][-1].update(status='failed',error=str(exc))
        record.update(status='failed',code=getattr(exc,'code','E_RECOVERY'),error=str(exc))
    write_json(out/'report.json',record)


if __name__=='__main__':main()
