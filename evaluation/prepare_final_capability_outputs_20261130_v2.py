"""Prepare terminal tables and the final figure only after all method deliveries.

Stops for visual review; never assigns a visual-review verdict automatically.
"""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess,sys,time

ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'artifacts/gpb-capability-execution-20261130'
BASE=Path('D:/BioPack/gpb-capability-study-20261130')


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    out=ART/'final-tables-queue-02';out.mkdir(exist_ok=False)
    names=['collect_gpb_capability_results_20261130_v7.py','index_capability_delivery_20261130_v2.py',
        'export_capability_interfaces_20261130.py','export_capability_discovery_20261130.py','index_capability_completion_20261130_v2.py']
    files=[Path(__file__),*(ROOT/'evaluation'/name for name in names),ROOT/'figures/gpb-capability-20261130/build_figure2.py']
    frozen={str(p):sha(p) for p in files}
    wait=ART/'wnn-finalization-01/report.json'
    record=dict(status='queued',started_utc=datetime.now(timezone.utc).isoformat(),frozen=frozen,wait_report=str(wait),steps=[],new_scientific_runs=0,new_model_calls=0)
    save=lambda:(out/'report.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf8')
    save();start=time.monotonic()
    try:
        while not wait.is_file() or read(wait)['status'] in ('running','queued'):
            assert time.monotonic()-start<18000,'Method delivery remains unresolved'
            time.sleep(20)
        assert read(wait)['status']=='passed_recovery_and_delivery','Method recovery did not complete'
        for path,expected in frozen.items():assert sha(path)==expected,'Reporting program changed after queueing'
        assert read(ART/'legacy-example-delivery-02/report.json')['status']=='passed_artifact_assembly'
        record.update(status='running',queue_wait_seconds=time.monotonic()-start);save()
        summary=ART/'capability-summary-08';index=BASE/'method-delivery-index-02'
        interfaces=ART/'interface-tables-01';discovery=ART/'discovery-supplement-01'
        completion=ART/'completion-01';figure=ROOT/'figures/gpb-capability-20261130/figure2-final-01'
        jobs=[
            ('summary',ROOT/'evaluation'/names[0],['--wnn-attempt','04','--deeptools-attempt','02','--output',summary],summary/'summary.json','measured_capability_snapshot'),
            ('method-index',ROOT/'evaluation'/names[1],['--summary',summary/'summary.json','--output',index],index/'index.json','indexed_actual_delivery'),
            ('interfaces',ROOT/'evaluation'/names[2],['--index',index/'index.json','--output',interfaces],interfaces/'report.json','exported_descriptive_interface_tables'),
            ('discovery',ROOT/'evaluation'/names[3],['--summary',summary/'summary.json','--output',discovery],discovery/'report.json',None),
            ('completion',ROOT/'evaluation'/names[4],['--summary',summary/'summary.json','--delivery-index',index/'index.json',
                '--recent-report',BASE/'recent-paper-attempt-05/report.json','--recent-delivery',ART/'recent-paper-delivery-02/report.json',
                '--historical-report',BASE/'historical-paper-attempt-05/report.json','--historical-delivery',ART/'historical-paper-delivery-02/report.json',
                '--output',completion],completion/'acceptance.json','passed_local_capability_delivery'),
            ('figure2',ROOT/'figures/gpb-capability-20261130/build_figure2.py',['--summary',summary,'--output',figure],figure/'qa.json','rendered_pending_editorial_review')]
        for name,script,args,receipt,expected in jobs:
            tick=time.monotonic()
            with (out/(name+'.log')).open('wb') as stream:
                result=subprocess.run([sys.executable,'-X','utf8',str(script),*map(str,args)],cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,timeout=3600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            entry=dict(name=name,returncode=result.returncode,elapsed_seconds=time.monotonic()-tick,receipt=str(receipt))
            if receipt.is_file():entry.update(status=read(receipt)['status'],sha256=sha(receipt))
            record['steps'].append(entry);save()
            assert result.returncode==0 and receipt.is_file(),'Reporting stage failed: '+name
            if expected is not None:assert entry['status']==expected,'Incomplete endpoint: '+name
            if name=='summary':assert read(receipt)['complete']==14
        record.update(status='ready_for_final_figure_review',acceptance=str(completion/'acceptance.json'),figure2=str(figure),visual_review='not_run')
    except Exception as exc:record.update(status='failed',error=str(exc))
    record.update(ended_utc=datetime.now(timezone.utc).isoformat());save();print(record['status'],record.get('error',''),flush=True)


if __name__=='__main__':main()
