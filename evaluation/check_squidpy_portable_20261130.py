"""One extra full-section standalone Docker run; lightweight observed concurrency is disclosed."""
from pathlib import Path
from datetime import datetime,timezone
import os,sys,time,shutil
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc9'
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.validation import validate_inputs,validate_output
from evaluation.gpb_capability_squidpy_compare import compare

def main():
    out=ROOT/'artifacts/gpb-capability-execution-20261130/squidpy-portable-launcher-01';out.mkdir(exist_ok=False)
    folder=Path('D:/BioPack/gpb-capability-study-20261129/portable-squidpy-01');bundle=folder/'bundle.json';request=folder/'examples/0/request.json'
    temporary=ROOT/'.runtime/gpb-squidpy-portable-20261130';temporary.mkdir(exist_ok=False);target=out/'result'
    report=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),bundle_sha256=sha256(bundle),request_sha256=sha256(request),new_original_fits=0,
        scope='Extra complete 2688-location standalone Docker analysis; original reference reused unchanged; MultiVI4-CPU job active, this method uses one scientific worker within4-CPU cap; not isolated performance timing')
    save=lambda:write_json(out/'report.json',report);save();tick=time.monotonic()
    try:
        distro=process.wsl_distribution();require(distro=='BioPack-Annotation-20261125','E_RUNTIME','Expected active project WSL')
        command=['wsl.exe','--distribution',distro,'--user','biopack','--exec','env','TMPDIR='+process.linux_path(str(temporary)),'python3',process.linux_path(str(folder/'run.py')),'--bundle',process.linux_path(str(bundle)),'--request',process.linux_path(str(request)),'--output',process.linux_path(str(target)),'--runtime','docker']
        report['command']=command;save()
        with process.runtime_session(),(out/'launcher.log').open('wb') as log:
            child=process.Popen(command,stdout=log,stderr=process.STDOUT)
            try:code=child.wait(timeout=1920)
            except (process.TimeoutExpired,KeyboardInterrupt):
                child.kill();child.wait()
                from evaluation.formal_portable_launcher_checks import stop_owned
                report['cleanup']=stop_owned(temporary);raise
        report.update(returncode=code,elapsed_seconds=time.monotonic()-tick);save()
        result=read_json(target/'result.json');require(code==0 and result['status']=='passed','E_ANALYSIS','Standalone analysis failed')
        req=read_json(request);_,loaded=validate_inputs(req,request.parent);validate_output(req,loaded,result['outputs']['core'],target)
        comparison=compare(target,Path('D:/BioPack/gpb-capability-study-20261129/squidpy-attempt-03/original-0'),request);write_json(out/'comparison.json',comparison)
        report.update(status='passed',comparison=comparison,result_sha256=sha256(target/'result.json'))
        shutil.copyfile(bundle,folder/'evidence/pre-standalone-bundle.json');b=read_json(bundle);b['validation']['standalone_launcher']='passed';b['standalone_evidence']=dict(report=str(out/'report.json'),comparison=str(out/'comparison.json'),comparison_sha256=sha256(out/'comparison.json'))
        write_json(bundle,b)
        from biopack.packaging.delivery import prepare_delivery
        prepare_delivery(bundle)
        workflow=folder/'WORKFLOW.md';text=workflow.read_text(encoding='utf8');text=text.replace('便携启动器的单独分析、Apptainer 和直接 HPC 仍为 not_run。','便携启动器已在独立非 root Linux 调用中完成一份完整切片分析及原方法比较；Apptainer 和直接 HPC 仍为 not_run。');workflow.write_text(text,encoding='utf8')
        write_json(folder/'checksums.json',{p.relative_to(folder).as_posix():sha256(p) for p in folder.rglob('*') if p.is_file() and p.name!='checksums.json'})
        report['final_bundle_sha256']=sha256(bundle)
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_LAUNCHER'),error=str(exc))
    report['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(report['status'],report.get('error',''),flush=True)
if __name__=='__main__':main()
