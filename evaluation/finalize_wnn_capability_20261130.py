"""Wait for the declared native qualification, then run the fixed recovery.

This coordinator does not change scientific programs or turn a failed attempt
into a passed attempt. It stops if any dependent qualification fails.
"""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, subprocess, sys, time

ROOT=Path(__file__).resolve().parents[1]
BASE=Path('D:/BioPack/gpb-capability-study-20261130')
ART=ROOT/'artifacts/gpb-capability-execution-20261130'


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    out=ART/'wnn-finalization-01';out.mkdir(exist_ok=False)
    parent=BASE/'wnn-attempt-03/report.json';previous=read(parent)
    assert previous['status']=='failed' and previous['code']=='E_REFERENCE'
    reference_log=BASE/'wnn-attempt-03/original-1.log'
    assert 'future.globals.maxSize' in reference_log.read_text(encoding='utf8',errors='replace')
    native=BASE/'wnn-resource-native-02/report.json'
    recovery=ROOT/'evaluation/recover_wnn_reference_resources_20261130.py'
    delivery=ROOT/'evaluation/deliver_remaining_capabilities_20261130_v2.py'
    frozen={str(p):sha(p) for p in (Path(__file__),parent,reference_log,recovery,delivery)}
    report=dict(status='queued',started_utc=datetime.now(timezone.utc).isoformat(),frozen=frozen,
        wait_report=str(native),steps=[],new_model_calls=0,scope='Coordinate existing explicit resource recovery and artifact assembly; no additional unrecorded scientific trial')
    save=lambda:(out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    save();started=time.monotonic()
    try:
        while not native.is_file() or read(native)['status'] in ('running','queued'):
            assert time.monotonic()-started<18000,'Native qualification queue expired'
            time.sleep(20)
        assert read(native)['status']=='passed_native_resource_execution','Native qualification failed; inspect its retained report'
        for path,expected in frozen.items():assert sha(path)==expected,'Frozen coordinator input changed: '+path
        report.update(status='running',native_report_sha256=sha(native),queue_wait_seconds=time.monotonic()-started);save()
        steps=[('resource-recovery',[sys.executable,'-X','utf8',str(recovery)],BASE/'wnn-attempt-04/report.json','passed_complete_workflow',4200),
            ('portable-delivery',[sys.executable,'-X','utf8',str(delivery),'--method','wnn','--attempt','04','--selection','03','--delivery','01'],ART/'wnn-delivery-01/report.json','passed_artifact_assembly',3600)]
        for name,command,receipt,expected,timeout in steps:
            assert not receipt.parent.exists(),'Preserve existing step output: '+str(receipt.parent)
            tick=time.monotonic()
            with (out/(name+'.log')).open('wb') as stream:
                result=subprocess.run(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            step=dict(name=name,returncode=result.returncode,elapsed_seconds=time.monotonic()-tick,report=str(receipt),status=read(receipt)['status'] if receipt.is_file() else 'missing')
            if receipt.is_file():step['report_sha256']=sha(receipt)
            report['steps'].append(step);save()
            assert result.returncode==0 and step['status']==expected,'Step did not pass: '+name
        assert sha(parent)==frozen[str(parent)],'Earlier failure changed'
        report['status']='passed_recovery_and_delivery'
    except Exception as exc:report.update(status='failed',error=str(exc))
    report.update(ended_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds=time.monotonic()-started);save()
    print(report['status'],report.get('error',''),flush=True)


if __name__=='__main__':main()
