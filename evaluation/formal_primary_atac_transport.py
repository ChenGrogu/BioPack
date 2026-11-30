"""Execute the declared full BAM filter with bounded, project-local SSD staging."""
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, write_json, sha256


def main():
    study=Path('D:/BioPack/formal-study-20261125')
    out=study/'bulk-atac-primary-run-02'; out.mkdir(exist_ok=False)
    work=ROOT/'.runtime/bulk-atac-stage-02'; work.mkdir(exist_ok=False)
    script=out/'formal_primary_atac_bams_v2.py'
    shutil.copyfile(ROOT/'evaluation'/script.name, script)
    image='sha256:4b6e2702032d730152320141172e4843ce66f850c1d2bf6dab3ae0cdf8da57fe'
    cmd=['docker','run','--rm','--name','biopack-primary-bams-02','--label','biopack.formal_job=primary-bams-02',
         '--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
         '--cpus','2','--memory','2048m','--tmpfs','/tmp:rw,size=64m']
    for src,target,ro in [(study,'/study',True),(out,'/output',False),(work,'/work',False),(script,'/reference.py',True)]:
        cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
    cmd+=['--entrypoint','python',image,'/reference.py','--study','/study','--output','/output/data','--work','/work']
    record=dict(status='running',command=cmd,image_id=image,script_sha256=sha256(script),driver_sha256=sha256(__file__),
        previous_attempt='bulk-atac-primary-run-01: stopped after swap I/O failure; incomplete output preserved',
        scientific_filter_changed=False,transport_change='One full BAM on SSD then whole-file hash-checked copy to D',
        limits=dict(cpus=2,memory_mb=2048,timeout_seconds=10800))
    write_json(out/'execution.json',record);start=time.monotonic()
    try:
        with process.runtime_session(),(out/'runtime.log').open('w',encoding='utf8') as log:
            r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=10800)
        record.update(returncode=r.returncode,status='finished' if r.returncode==0 else 'failed')
    except Exception as exc:
        record.update(status='failed',error=str(exc))
    record['elapsed_seconds']=time.monotonic()-start
    write_json(out/'execution.json',record);print(record,flush=True)


if __name__=='__main__': main()
