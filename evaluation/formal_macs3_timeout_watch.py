"""One-shot cleanup for one already-running legacy native reference.

The legacy driver predates ownership-labelled reference cleanup. This watcher
does not change its budget or result and never stops a live, in-budget fit.
"""
from pathlib import Path
import json
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require


def main():
    root=Path('D:/BioPack/formal-study-20261125')
    report=root/'macs3-streamed-original-references-01/report.json'
    out=root/'macs3-streamed-timeout-ownership-check-01';out.mkdir(exist_ok=False)
    cid='b9036310e5d67f94692d0bf923a9ad8cc39f89f1d248ceb7a883a67fd3cf6601'
    expected='sha256:1909354e63d50e744b4a94c73e3e168243de55e641709edb4976aef44ef3717c'
    r=dict(status='waiting_for_legacy_driver',container_id=cid,driver_sha256=sha256(__file__),
           changed_scientific_result=False,timeout_seconds=3600)
    write_json(out/'receipt.json',r);start=time.monotonic()
    try:
        while not report.exists() or read_json(report).get('status')=='running':
            require(time.monotonic()-start<900,'E_WAIT_TIMEOUT','Legacy driver did not finish; do not stop a live fit')
            time.sleep(5)
        result=read_json(report);r['analysis_report_sha256']=sha256(report)
        row=next(x for x in result['runs'] if x['file_id']=='ENCFF128WZG')
        if row['status']=='passed':r['status']='not_needed_analysis_passed'
        elif 'timed out' not in row.get('error','').lower():r['status']='not_needed_not_timeout'
        else:
            with process.runtime_session():
                p=process.run(['docker','inspect',cid],capture_output=True,timeout=45)
                if p.returncode:r.update(status='container_absent_or_unavailable',inspect_returncode=p.returncode)
                else:
                    info=json.loads(p.stdout)[0]
                    mounts=[m for m in info['Mounts'] if m['Destination']=='/outputs']
                    require(info['Id']==cid and info['Image']==expected and len(mounts)==1,'E_OWNERSHIP','Container identity mismatch')
                    path=mounts[0]['Source'].replace('\\','/').lower()
                    require(path.endswith('/formal-study-20261125/macs3-streamed-original-references-01/encff128wzg'),'E_OWNERSHIP','Output mount mismatch')
                    require(info['Config']['Cmd']==['/reference/macs3_original_full.py','/request.json','/input.bam','/outputs'],'E_OWNERSHIP','Original command mismatch')
                    r['verified_identity']=dict(image_id=info['Image'],output_mount=path,command=info['Config']['Cmd'],running=info['State']['Running'])
                    if info['State']['Running']:
                        p=process.run(['docker','stop','--time','10',cid],capture_output=True,timeout=45)
                        r.update(status='owned_timed_out_container_stopped' if p.returncode==0 else 'stop_failed',stop_returncode=p.returncode)
                    else:r['status']='already_stopped'
    except Exception as exc:r.update(status='failed',code=getattr(exc,'code','E_CLEANUP'),error=str(exc))
    r['elapsed_seconds']=time.monotonic()-start;write_json(out/'receipt.json',r);print(r,flush=True)


if __name__=='__main__':main()
