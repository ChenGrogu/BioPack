"""Explicit serial native recoveries after the observed WSL interruption.

No algorithm/request/tolerance changes. Large BAMs are mounted read-only from
their verified retained source; outputs are internal SSD and no C BAM is copied.
"""
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation import native_container

STUDY=Path('D:/BioPack/formal-study-20261125')
SSD=ROOT/'artifacts/formal-recovery-20261126'


def count_reference():
    out=SSD/'bulk-atac-count-original-recovery-01';out.mkdir(exist_ok=False)
    sel=read_json(SSD/'bulk-atac-count-selection-01/report.json')
    case=next(r for r in sel['runs'] if r['file_id']=='ENCFF646NWY')
    req_path=Path(case['request']);require(sha256(req_path)==case['request_sha256'],'E_FROZEN','Original request changed')
    for path,expected in sel['reference_files'].items():require(sha256(path)==expected,'E_FROZEN','Original code changed')
    req=read_json(req_path);code=Path(next(iter(sel['reference_files']))).parent
    dest=out/case['file_id'];dest.mkdir();work=dest/'work';work.mkdir()
    row=dict(file_id=case['file_id'],status='running',output=str(dest),request_sha256=case['request_sha256'],stage='independent_original')
    record=dict(status='running',runs=[row],driver_sha256=sha256(__file__),algorithm_changed=False,request_changed=False,
        reason='Second full native call interrupted with other jobs during WSL restart; first native reference retained and not rerun.')
    write_json(out/'report.json',record);start=time.monotonic()
    try:
        cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cpus','1','--memory','2048m',
            '--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,size=128m','--workdir','/work']
        for src,target,ro in [(code,'/reference',True),(req_path,'/request.json',True),
            (Path(req['inputs']['alignment']['path']),'/input.bam',True),(Path(req['inputs']['regions']['path']),'/regions.bed',True),
            (dest,'/outputs',False),(work,'/work',False)]:
            cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
        cmd+=['--entrypoint','python',sel['native_image_id'],'/reference/featurecounts_original_full.py','/request.json','/input.bam','/regions.bed','/outputs']
        with process.runtime_session(),(dest/'runtime.log').open('w',encoding='utf8') as log:z=native_container.run(cmd,log,3600,row)
        row['returncode']=z.returncode;require(z.returncode==0,'E_REFERENCE','Interrupted full native count retry failed')
        row.update(status='passed',receipt_sha256=sha256(dest/'receipt.json'))
    except Exception as exc:row.update(status='failed',error=str(exc),code=getattr(exc,'code','E_REFERENCE'))
    row['elapsed_seconds']=time.monotonic()-start;record['status']=row['status'];write_json(out/'report.json',record)
    return record


def k562():
    out=SSD/'macs3-k562-original-references-05';out.mkdir(exist_ok=False)
    old=read_json(SSD/'macs3-k562-original-references-04/protocol.json')
    selected=read_json(STUDY/'macs3-k562-reference-selection-02/report.json')
    code=out/'code';code.mkdir()
    for src,expected in old['files'].items():
        target=code/Path(src).name;shutil.copyfile(src,target);require(sha256(target)==expected,'E_FROZEN','MACS3 original/comparator changed')
    protocol=dict(old);protocol.update(files={str(p):sha256(p) for p in code.iterdir()},driver_sha256=sha256(__file__),
        storage='Serial, retained complete D primary BAM mounted read-only; E outputs; native8GiB RAM work within same12GiB cap; no C duplicate',
        previous_attempt_report_sha256=sha256(SSD/'macs3-k562-original-references-04/report.json'))
    write_json(out/'protocol.json',protocol)
    record=dict(status='running',runs=[],planned=2,protocol_sha256=sha256(out/'protocol.json'),algorithm_modified=False,formal_heldout=False)
    write_json(out/'report.json',record)
    with process.runtime_session():
        for case in selected['runs']:
            dest=out/case['file_id'];dest.mkdir();start=time.monotonic()
            row=dict(file_id=case['file_id'],status='running',output=str(dest),request=case['request'],request_sha256=case['request_sha256'])
            record['runs'].append(row);write_json(out/'report.json',record)
            try:
                request=Path(case['request']);require(sha256(request)==case['request_sha256'],'E_FROZEN','Same7200s request required')
                req=read_json(request);require(req['execution']['timeout_seconds']==7200,'E_BUDGET','Unchanged development timeout')
                cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cpus','4','--memory','12288m',
                    '--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,size=128m','--tmpfs','/work:rw,size=8g,mode=1777',
                    '--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OPENBLAS_NUM_THREADS=4']
                for src,target,ro in [(request,'/request.json',True),(Path(req['inputs']['alignment']['path']),'/input.bam',True),(code,'/reference',True),(dest,'/outputs',False)]:
                    cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
                cmd+=['--entrypoint','python',old['image_id'],'/reference/macs3_original_full.py','/request.json','/input.bam','/outputs']
                with (dest/'runtime.log').open('w',encoding='utf8') as log:z=native_container.run(cmd,log,7200,row)
                row['returncode']=z.returncode;require(z.returncode==0,'E_REFERENCE','Full K562 original failed')
                receipt=read_json(dest/'receipt.json');require(receipt['status']=='passed','E_REFERENCE','Native result incomplete')
                row.update(status='passed',receipt=receipt)
            except Exception as exc:row.update(status='failed',error=str(exc),code=getattr(exc,'code','E_REFERENCE'))
            row['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record);print(case['file_id'],row['status'],flush=True)
    record['status']='passed' if all(r['status']=='passed' for r in record['runs']) else 'incomplete'
    write_json(out/'report.json',record);return record
