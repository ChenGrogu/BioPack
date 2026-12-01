"""Bounded development packaging of the qualified paper's selected bulk route."""
from pathlib import Path
from datetime import datetime,timezone
import sys,os,time,subprocess,uuid
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc12'
sys.path.insert(0,str(CORE));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files


def worker(out):
    case=ROOT/'artifacts/gpb-capability-execution-20261130/historical-paper-selection-02';lock=read_json(case/'lock.json');verify_files(lock['files'])
    work=ROOT/'.runtime/historical-paper-package-20261130-02';work.mkdir(exist_ok=False)
    os.environ['BIOPACK_JOB_ROOT']=str(work/'jobs');os.environ['BIOPACK_BUNDLE_REGISTRY']=str(out/'empty-bundles.json');os.environ['BIOPACK_ENVIRONMENT_REGISTRY']=str(out/'environments.sqlite3')
    write_json(out/'empty-bundles.json',{'tools':[]})
    report=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),selection_sha256=sha256(case/'lock.json'),source_to_delivery_seconds=None,runs=[],manual_adapter_edits=[],automatic_unseen_claim=False,scope='Selected historical count-to-cluster and expression summary route only; not whole paper or exact author representation',monetary_cost=None)
    save=lambda:write_json(out/'report.json',report);save();start=time.monotonic()
    try:
        from biopack.packaging import controller
        from evaluation.budget_model import ExperimentModel
        from evaluation.gpb_historical_paper_compare import compare
        from biopack.interfaces.registry import interface_scope
        from biopack.execution import run
        controller.Model=ExperimentModel
        original=controller.run
        def timed_run(*args,**kwargs):
            tick=time.monotonic();row=dict(stage='docker_analysis',status='running')
            try:value=original(*args,**kwargs);row['status']=value['status'];return value
            except Exception as exc:row.update(status='failed',error=str(exc));raise
            finally:row['elapsed_seconds']=time.monotonic()-tick;report['runs'].append(row);save()
        controller.run=timed_run
        controller.package(case/'sources.yaml',out/'package',config_file=case/'config.yaml')
        bundles=list((out/'package/methods').glob('*/bundle.json'))
        if not bundles:
            failed_state=read_json(out/'package/state.json');failure=failed_state.get('error',{})
            require(False,failure.get('code','E_DELIVERY'),failure.get('message','One complete historical notebook route required; inspect classification and capability attempts'))
        require(len(bundles)==1,'E_DELIVERY','One complete historical notebook route required')
        bp=bundles[0];bundle=read_json(bp);require(bundle['validation']['docker']=='passed' and bundle['artifacts']['sif']['status']=='passed','E_DELIVERY','Incomplete Docker/SIF')
        state=read_json(out/'package/state.json');cap=state['capabilities'][bundle['tool']['tool_id']];attempt=next(x for x in reversed(cap['attempts']) if x.get('status')=='passed')
        request=Path(lock['request']);reference=Path(lock['independent_reference'])
        docker=out/'package'/attempt['tests'][0]['output'];comparison=compare(docker,reference,request);write_json(out/'docker.comparison.json',comparison);report['runs'].append(dict(stage='docker_fidelity',**comparison));save()
        with interface_scope(read_json(case/'interfaces.json')):
            tick=time.monotonic();result=run(bundle['tool']['tool_id'],request,out/'singularity','singularity',image=str(bp.parent/'image.sif'),tool_record=bundle['tool'],asset_root=bp.parent/'assets',runtime_helper='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1')
            report['runs'].append(dict(stage='singularity_helper',status=result['status'],elapsed_seconds=time.monotonic()-tick));save();require(result['status']=='passed','E_ANALYSIS','SIF failed')
            comparison=compare(out/'singularity',reference,request);write_json(out/'singularity.comparison.json',comparison);report['runs'].append(dict(stage='singularity_fidelity',**comparison));save()
        verify_files(lock['files']);report.update(status='passed_selected_paper_route',bundle=str(bp),bundle_sha256=sha256(bp),source_to_delivery_seconds=time.monotonic()-start)
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_EXPERIMENT'),error=str(exc))
    finally:report.update(elapsed_seconds=time.monotonic()-start,ended_utc=datetime.now(timezone.utc).isoformat());save()
    print(report['status'],report.get('error',''),flush=True)


def main():
    out=Path('D:/BioPack/gpb-capability-study-20261130/historical-paper-attempt-02')
    if '--worker' in sys.argv:worker(out);return
    out.mkdir(exist_ok=False);tag='historical-paper-'+uuid.uuid4().hex
    record=dict(status='running',worker_sha256=sha256(__file__),label=tag,max_wall_seconds=10800);write_json(out/'supervisor.json',record)
    with process.runtime_session(),(out/'stdout.log').open('wb') as log,(out/'stderr.log').open('wb') as err:
        child=subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'--worker'],cwd=ROOT,env={**os.environ,'BIOPACK_CONSOLE_JOB_ID':tag},stdout=log,stderr=err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:child.wait(timeout=10800);record.update(status='worker_finished',returncode=child.returncode)
        except (subprocess.TimeoutExpired,KeyboardInterrupt):subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True);record['status']='interrupted_or_timeout'
        finally:
            ids=process.check_output(['docker','ps','-q','--filter','label=biopack.console.job='+tag],text=True,stderr=process.DEVNULL,timeout=45).split()
            for cid in ids:process.run(['docker','rm','-f',cid],capture_output=True,timeout=45)
            record['owned_containers_cleaned']=ids;write_json(out/'supervisor.json',record)
            if not (out/'report.json').exists():write_json(out/'report.json',dict(status='failed',code='E_PREFLIGHT',scientific_execution='not_run',error='See stderr.log and supervisor.json'))
    print(record,flush=True)


if __name__=='__main__':main()
