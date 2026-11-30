"""Run full-stream audits after native QC and the MACS3 disk-cache recovery."""
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation import native_container

STUDY=Path('D:/BioPack/formal-study-20261125')
IMAGE='sha256:4435a848bd2ff0f2f14307c5e5760437fdc37958baede5eaf70f3d67d5c6eeb8'


def main():
    out=STUDY/'fragment-content-audit-01';out.mkdir(exist_ok=False)
    code=out/'code';code.mkdir();shutil.copyfile(ROOT/'evaluation/fragment_stream_audit.py',code/'audit.py')
    gates=[STUDY/'fragment-qc-original-references-01/report.json',STUDY/'macs3-heldout-original-references-03/report.json']
    record=dict(status='waiting_for_native_qc_and_macs3',driver_sha256=sha256(__file__),code_sha256=sha256(code/'audit.py'),
        gates=list(map(str,gates)),runs=[],planned=2,scope='Whole-file content and integer-count audit, not a new method or biological cohort',
        limits=dict(cpus=1,memory_mb=1024,timeout_seconds=7200),formal_heldout=False)
    write_json(out/'report.json',record);tick=time.monotonic()
    try:
        terminal={'passed','failed','incomplete','blocked'}
        while not all(p.exists() and read_json(p).get('status') in terminal for p in gates):
            require(time.monotonic()-tick<21600,'E_UPSTREAM_TIMEOUT','Native prerequisites did not finish in6h')
            time.sleep(10)
        native=read_json(gates[0]);require(native['status']=='passed','E_REFERENCE','Both complete native QC results required')
        downloads_path=STUDY/'fragments-downloads-01/downloads.json';downloads=read_json(downloads_path)
        require(downloads['status']=='passed','E_DOWNLOAD','Complete fragment/index downloads required')
        record.update(status='running',native_report_sha256=sha256(gates[0]),download_report_sha256=sha256(downloads_path))
        write_json(out/'report.json',record)
        with process.runtime_session():
            for row in native['runs']:
                name=row['dataset'];ref=Path(row['output']);dest=out/name;dest.mkdir();start=time.monotonic()
                item=dict(dataset=name,status='running',output=str(dest));record['runs'].append(item);write_json(out/'report.json',record)
                try:
                    fragment=next(x for x in downloads['files'] if x['name']==name+'.fragments.tsv.gz')
                    index=next(x for x in downloads['files'] if x['name']==name+'.fragments.tsv.gz.tbi')
                    require(sha256(index['path'])==index['sha256'],'E_CHECKSUM','Native index changed')
                    require(sha256(ref/'native_counts.tsv')==row['reference_sha256'],'E_REFERENCE','Original QC counts changed')
                    require(sha256(ref/'cells.tsv')==row['cells_sha256'],'E_ID','Called-cell mapping changed')
                    item.update(native_counts_sha256=row['reference_sha256'],fragment_sha256=fragment['sha256'],index_sha256=index['sha256'])
                    cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
                         '--security-opt','no-new-privileges','--cpus','1','--memory','1024m','--tmpfs','/tmp:rw,size=32m','-e','HOME=/tmp']
                    for src,target,ro in [(code,'/reference',True),(Path(fragment['path']),'/inputs/fragments.tsv.gz',True),
                        (Path(index['path']),'/inputs/fragments.tsv.gz.tbi',True),(ref/'cells.tsv','/inputs/cells.tsv',True),
                        (ref/'native_counts.tsv','/inputs/native_counts.tsv',True),(dest,'/outputs',False)]:
                        cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
                    cmd+=['--entrypoint','python',IMAGE,'/reference/audit.py','/inputs/fragments.tsv.gz','/inputs/fragments.tsv.gz.tbi',
                          '/inputs/cells.tsv','/inputs/native_counts.tsv','/outputs',fragment['sha256']]
                    with (dest/'runtime.log').open('w',encoding='utf8') as log:p=native_container.run(cmd,log,7200,item)
                    require(p.returncode==0,'E_CONTENT','Full-stream content/count audit failed; inspect unchanged log')
                    result=read_json(dest/'audit.json');require(result['status']=='passed','E_CONTENT','Audit did not pass')
                    item.update(status='passed',audit_sha256=sha256(dest/'audit.json'),result=result)
                except Exception as exc:item.update(status='failed',code=getattr(exc,'code','E_AUDIT'),error=str(exc))
                item['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record);print(name,item['status'],flush=True)
        record['status']='passed' if all(r['status']=='passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:record.update(status='blocked',code=getattr(exc,'code','E_AUDIT'),error=str(exc))
    write_json(out/'report.json',record)


if __name__=='__main__':main()
