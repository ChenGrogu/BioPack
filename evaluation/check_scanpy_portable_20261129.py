"""Actual dependency-free Linux launcher check, after the active analysis finishes."""
from pathlib import Path
from datetime import datetime,timezone
import json,os,sys,time,shutil
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc9'
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.validation import validate_inputs,validate_output
from evaluation.gpb_capability_scanpy_compare_v2 import compare


def main():
    base=ROOT/'artifacts/gpb-capability-execution-20261129'
    out=base/'scanpy-portable-launcher-01';out.mkdir(exist_ok=False)
    bundle=Path('D:/BioPack/gpb-capability-study-20261129/portable-scanpy-01/bundle.json')
    request=bundle.parent/'examples/0/request.json';target=out/'result'
    temporary=ROOT/'.runtime/gpb-scanpy-portable-01';temporary.mkdir(exist_ok=False)
    expected=sha256(bundle);original_request=sha256(request)
    report=dict(status='waiting_for_squidpy',bundle=str(bundle),bundle_sha256=expected,request_sha256=original_request,
                new_independent_native_calls=0,scope='Actual standalone Docker analysis from nonroot Linux via project WSL; direct HPC SIF not_run',
                driver_sha256=sha256(__file__),started_utc=datetime.now(timezone.utc).isoformat())
    save=lambda:write_json(out/'report.json',report);save()
    deadline=time.monotonic()+10800
    gate=Path('D:/BioPack/gpb-capability-study-20261129/squidpy-attempt-03/report.json')
    try:
        while not gate.exists() or read_json(gate)['status']=='running':
            require(time.monotonic()<deadline,'E_QUEUE_TIMEOUT','Waiting for current analysis exceeded three hours');time.sleep(5)
        require(not process.check_output(['docker','ps','-q'],text=True,timeout=45).strip(),'E_ACTIVE_JOB','Another analysis is active')
        require(sha256(bundle)==expected and sha256(request)==original_request,'E_FROZEN','Delivery changed')
        distro=process.wsl_distribution();require(distro=='BioPack-Annotation-20261125','E_RUNTIME','Expected existing project runtime')
        cmd=['wsl.exe','--distribution',distro,'--user','biopack','--exec','env',
             'TMPDIR='+process.linux_path(str(temporary)),'python3',process.linux_path(str(bundle.parent/'run.py')),
             '--bundle',process.linux_path(str(bundle)),'--request',process.linux_path(str(request)),
             '--output',process.linux_path(str(target)),'--runtime','docker']
        report.update(status='running',command=cmd,gate_sha256=sha256(gate));save();tick=time.monotonic()
        with process.runtime_session(),(out/'launcher.log').open('wb') as log:
            child=process.Popen(cmd,stdout=log,stderr=process.STDOUT)
            try:code=child.wait(timeout=1920)
            except (process.TimeoutExpired,KeyboardInterrupt):
                child.kill();child.wait()
                from evaluation.formal_portable_launcher_checks import stop_owned
                report['cleanup']=stop_owned(temporary);raise
        report.update(returncode=code,elapsed_seconds=time.monotonic()-tick);save()
        result=read_json(target/'result.json');require(code==0 and result['status']=='passed','E_EXECUTION','Standalone result failed')
        req=read_json(request);_,data=validate_inputs(req,request.parent)
        validate_output(req,data,result['outputs']['core'],target)
        comparison=compare(target,base/'scanpy-attempt-05/original-0',request)
        write_json(out/'comparison.json',comparison)
        report.update(status='passed',comparison=comparison,result_sha256=sha256(target/'result.json'))
        # Preserve the assembled metadata before adding the observed launcher verdict.
        shutil.copyfile(bundle,bundle.parent/'evidence/pre-standalone-bundle.json')
        b=read_json(bundle);b['validation']['standalone_launcher']='passed'
        b['standalone_evidence']=dict(report=str(out/'report.json'),comparison=str(out/'comparison.json'),
                                     comparison_sha256=sha256(out/'comparison.json'),new_independent_native_calls=0)
        write_json(bundle,b)
        from biopack.packaging.delivery import prepare_delivery
        prepare_delivery(bundle)
        write_json(bundle.parent/'checksums.json',{p.relative_to(bundle.parent).as_posix():sha256(p)
                   for p in bundle.parent.rglob('*') if p.is_file() and p.name!='checksums.json'})
        report['final_bundle_sha256']=sha256(bundle)
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_LAUNCHER_CHECK'),error=str(exc))
    finally:report['ended_utc']=datetime.now(timezone.utc).isoformat();save()
    print(report['status'],report.get('error',''),flush=True)


if __name__=='__main__':main()
