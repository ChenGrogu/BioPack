"""Full GM12878 native calls with verified internal-SSD staging.

The frozen scientific request and original script stay byte-identical. Only
transport changes: source archive on D, one active BAM/cache on internal C,
small immutable reports and native peaks on project E. No D bind mounts.
"""
from pathlib import Path
import hashlib
import os
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation import native_container

STUDY=Path('D:/BioPack/formal-study-20261125')
SSD=ROOT/'artifacts/formal-recovery-20261126'


def stage(source,target,expected):
    source,target=Path(source),Path(target)
    require(not target.exists(),'E_OUTPUT_EXISTS','New explicit input staging required')
    require(shutil.disk_usage(target.parent).free>source.stat().st_size+2*1024**3,
            'E_HOST_STORAGE','Preserve2GiB internal-drive headroom beyond complete source copy')
    h=hashlib.sha256();size=0;start=time.monotonic()
    with source.open('rb') as src,target.open('xb') as dest:
        while block:=src.read(4*1024**2):dest.write(block);h.update(block);size+=len(block)
    require(h.hexdigest()==expected and sha256(target)==expected,'E_CHECKSUM','Complete source/SSD readback differs')
    return dict(source=str(source),copy=str(target),sha256=expected,bytes=size,elapsed_seconds=time.monotonic()-start)


def main():
    out=SSD/'macs3-heldout-original-references-03';out.mkdir(exist_ok=False)
    cache=Path(os.environ['LOCALAPPDATA'])/'BioPack/formal-native-staging-20261126/macs3-gm03';cache.mkdir(parents=True,exist_ok=False)
    code=out/'code';code.mkdir()
    for name in ['macs3_original_full.py','macs3_compare.py']:shutil.copyfile(ROOT/'evaluation'/name,code/name)
    build=read_json(STUDY/'macs3-reference-environment-03/receipt.json');require(build['status']=='passed','E_UPSTREAM','Native environment not ready')
    selected=read_json(STUDY/'macs3-heldout-reference-selection-01/report.json');require(selected['status']=='passed','E_UPSTREAM','Predeclared complete GM inputs not ready')
    # Same original script/metric as the failed D transport attempts.
    old=read_json(STUDY/'macs3-heldout-original-references-02/protocol.json')
    for path,expected in old['files'].items():require(sha256(code/Path(path).name)==expected,'E_FROZEN','Original scientific code or metric changed')
    protocol=dict(image_id=build['image_id'],source_sdist='macs3-3.0.3.tar.gz',source_sha256='ee1c892901c4010ff9e201b433c0623cbd747a3058300322386a7185623b1684',
        files={str(p):sha256(p) for p in code.iterdir()},requests={r['request']:r['request_sha256'] for r in selected['runs']},
        limits=dict(cpus=4,memory_mb=12288,timeout_seconds=3600),rtol=1e-6,atol=1e-12,coordinates='exact',
        driver_sha256=sha256(__file__),native_transport_sha256=sha256(native_container.__file__),
        compatibility_note='Native working-directory/cache fix plus complete checksum-verified SSD staging after actual USB dismount; same image, algorithm, request, parameters and comparison tolerance.',
        formal_onboarding='not_started',adapter_authored=False)
    write_json(out/'protocol.json',protocol)
    record=dict(status='waiting_for_fragment_native_call',runs=[],planned=2,protocol_sha256=sha256(out/'protocol.json'),active_storage='internal_ssd',source_archive_storage='D_USB_read_only',formal_onboarding='not_started')
    write_json(out/'report.json',record);wait=time.monotonic()
    try:
        # One additional CPU-only stream audit can overlap native preprocessing;
        # no controlled comparison timing is collected in this development batch.
        while True:
            p=SSD/'fragment-qc-recovery-02/report.json';d=read_json(p)
            if d['status'] in ('passed','failed') or any(s['stage']=='native_qc' and s['status']=='passed' for s in d['stages']):break
            require(time.monotonic()-wait<10800,'E_UPSTREAM_TIMEOUT','Bounded QC wait expired');time.sleep(10)
        record['status']='running';write_json(out/'report.json',record)
        with process.runtime_session():
            for item in selected['runs']:
                name=item['file_id'];dest=out/name;dest.mkdir();scratch=cache/name;scratch.mkdir();work=scratch/'work';work.mkdir()
                row=dict(file_id=name,status='running',output=str(dest),request=item['request'],request_sha256=item['request_sha256']);record['runs'].append(row);write_json(out/'report.json',record);start=time.monotonic()
                try:
                    req_path=Path(item['request']);req=read_json(req_path);require(sha256(req_path)==item['request_sha256'],'E_FROZEN','Task request changed')
                    require(req['execution']['timeout_seconds']==3600,'E_BUDGET','Do not alter heldout native wall budget')
                    staged_request=dest/'original-request.json';shutil.copyfile(req_path,staged_request)
                    bam=scratch/'input.bam';row['input_staging']=stage(req['inputs']['alignment']['path'],bam,req['inputs']['alignment']['sha256'])
                    write_json(out/'report.json',record)
                    cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
                         '--cpus','4','--memory','12288m','--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OPENBLAS_NUM_THREADS=4']
                    for src,target,ro in [(staged_request,'/request.json',True),(bam,'/input.bam',True),(code,'/reference',True),(dest,'/outputs',False),(work,'/work',False)]:
                        cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
                    cmd+=['--entrypoint','python',build['image_id'],'/reference/macs3_original_full.py','/request.json','/input.bam','/outputs']
                    with (dest/'runtime.log').open('w',encoding='utf8') as log:p=native_container.run(cmd,log,3600,row)
                    row['returncode']=p.returncode;require(p.returncode==0,'E_REFERENCE','Complete native MACS3 failed')
                    receipt=read_json(dest/'receipt.json');require(receipt['status']=='passed','E_REFERENCE','Native receipt did not pass')
                    row.update(status='passed',receipt=receipt)
                    # Only this job's regenerable full-input cache is released.
                    # The downloaded/prepared original, peaks and failure evidence remain.
                    require(bam.resolve().is_relative_to(cache.resolve()) and bam.name=='input.bam','E_PATH','Wrong cache cleanup target')
                    bam.unlink();row['input_staging']['active_copy_released_after_success']=True
                except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
                row['elapsed_seconds_including_staging']=time.monotonic()-start;write_json(out/'report.json',record);print(name,row['status'],flush=True)
        record['status']='passed' if all(r['status']=='passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:record.update(status='blocked',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
    write_json(out/'report.json',record)


if __name__=='__main__':main()
