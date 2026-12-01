"""Finish local delivery only after the recorded scientific gates pass.

This queue never repairs a method, reruns a failed attempt, or changes acceptance.
It watches this explicit finite batch and assembles actual successful artifacts.
"""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'artifacts/gpb-capability-execution-20261130'
BASE=Path('D:/BioPack/gpb-capability-study-20261130')
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    out=ART/'remaining-delivery-queue-01';out.mkdir(exist_ok=False)
    jobs=[
      ('deeptools',BASE/'deeptools-attempt-02/report.json','passed_complete_workflow',
       ['evaluation/deliver_remaining_capabilities_20261130_v2.py','--method','deeptools','--attempt','02','--selection','03','--delivery','01'],ART/'deeptools-delivery-01/report.json'),
      ('historical_paper',BASE/'historical-paper-attempt-03/report.json','passed_selected_paper_route',
       ['evaluation/deliver_paper_case_20261130_v2.py','--case','historical','--attempt','03','--selection','03','--delivery','01'],ART/'historical-paper-delivery-01/report.json'),
      ('wnn',BASE/'wnn-attempt-03/report.json','passed_complete_workflow',
       ['evaluation/deliver_remaining_capabilities_20261130_v2.py','--method','wnn','--attempt','03','--selection','03','--delivery','01'],ART/'wnn-delivery-01/report.json')]
    frozen={str(ROOT/args[0]):sha(ROOT/args[0]) for _,_,_,args,_ in jobs}
    report=dict(status='waiting_for_terminal_analysis',started_utc=datetime.now(timezone.utc).isoformat(),supervisor_sha256=sha(Path(__file__)),delivery_driver_hashes=frozen,items=[],max_seconds=28800)
    def save():(out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    save();remaining=list(jobs);start=time.monotonic()
    while remaining and time.monotonic()-start<28800:
        for job in list(remaining):
            name,path,expected,args,receipt=job
            if not path.exists():continue
            try:r=read(path)
            except (json.JSONDecodeError,PermissionError):continue  # report may be atomically replaced by its owner
            if r['status'] in ('running','queued'):continue
            item=dict(method=name,analysis_report=str(path),analysis_status=r['status'],analysis_report_sha256=sha(path));remaining.remove(job)
            if r['status']!=expected:item.update(status='not_run',reason='Scientific delivery prerequisites failed; original report retained')
            else:
                try:
                    assert sha(ROOT/args[0])==frozen[str(ROOT/args[0])],'Delivery driver changed'
                    assert not receipt.exists(),'Existing delivery must not be overwritten'
                    tick=time.monotonic()
                    with (out/(name+'.log')).open('wb') as log:
                        code=subprocess.run([sys.executable,'-X','utf8',*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=10800).returncode
                    d=read(receipt);item.update(status=d['status'],returncode=code,elapsed_seconds=time.monotonic()-tick,delivery_report=str(receipt),delivery_report_sha256=sha(receipt))
                    assert code==0 and d['status'] in ('passed','passed_artifact_assembly'),'Delivery did not pass'
                except Exception as exc:item.update(status='failed',error=str(exc))
            report['items'].append(item);save();print(name,item['status'],flush=True)
        if remaining:time.sleep(20)
    report.update(status='passed_local_delivery_batch' if not remaining and all(x['status'] in ('passed','passed_artifact_assembly') for x in report['items']) else 'partial',
                  unresolved=[x[0] for x in remaining],ended_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds=time.monotonic()-start)
    save();print(report['status'],flush=True)

if __name__=='__main__':main()
